#!/usr/bin/env python3
"""Build filtered, colour-coded football calendar feeds from Sky Sports.

Reads competitions.yaml, downloads each competition's Sky Sports iCal feed,
applies the rules set for it, and writes one .ics file per competition into
docs/ (served by GitHub Pages).

If a download fails, the previous file for that competition is left as it
was, so a temporary outage at Sky never empties your calendars.

For testing, set SOURCE_DIR to a folder of <sky_slug>.ics files to read
those instead of downloading.
"""
import datetime as dt
import html
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
OUT_DIR = ROOT / "docs"
SKY_URL = "https://www.skysports.com/calendars/football/fixtures/competitions/{slug}"
UA = "Mozilla/5.0 (football-calendars feed builder)"


# ---------- fetching ----------

def fetch(slug):
    src = os.environ.get("SOURCE_DIR")
    if src:
        p = Path(src) / f"{slug}.ics"
        if not p.exists():
            raise FileNotFoundError(p)
        return p.read_text(encoding="utf-8")
    req = urllib.request.Request(SKY_URL.format(slug=slug), headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        text = r.read().decode("utf-8", errors="replace")
    if "BEGIN:VCALENDAR" not in text:
        raise ValueError(f"{slug}: response is not a calendar")
    return text


# ---------- parsing ----------

def split_events(text):
    """Return the raw text of each VEVENT block (line endings normalised)."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return re.findall(r"BEGIN:VEVENT\n.*?END:VEVENT", text, flags=re.S)


def unfold(block):
    return re.sub(r"\n[ \t]", "", block)


def prop(block, name):
    m = re.search(rf"^{name}(?:;[^:\n]*)?:(.*)$", unfold(block), flags=re.M)
    return m.group(1).strip() if m else ""


def clean_text(value):
    # Sky sometimes leaves HTML entities in names, e.g. "&amp\;"
    return html.unescape(value.replace("\\;", ";")).replace("\\,", ",")


def start_time(block):
    raw = prop(block, "DTSTART")
    for fmt in ("%Y%m%dT%H%M%SZ", "%Y%m%dT%H%M%S", "%Y%m%d"):
        try:
            d = dt.datetime.strptime(raw, fmt)
            return d.replace(tzinfo=dt.timezone.utc)
        except ValueError:
            continue
    return None


def teams(block):
    summary = clean_text(prop(block, "SUMMARY"))
    parts = re.split(r"\s+v(?:s)?\.?\s+", summary, maxsplit=1)
    return [p.strip() for p in parts] if len(parts) == 2 else [summary.strip()]


def tidy_event(block):
    """Fix stray HTML entities in text fields; keep everything else as Sky sent it."""
    def fix(m):
        return m.group(1) + html.unescape(m.group(2).replace("&amp\\;", "&amp;"))
    return re.sub(r"^((?:SUMMARY|LOCATION|DESCRIPTION)(?:;[^:\n]*)?:)(.*)$", fix, block, flags=re.M)


# ---------- rules ----------

def top_flight_teams(events):
    found = set()
    for e in events:
        found.update(teams(e))
    return found


def apply_rules(events, rules, top_flight, lead_days):
    rules = rules or {}
    kept = [e for e in events if start_time(e)]

    months = set(rules.get("exclude_months") or [])
    if months:
        kept = [e for e in kept if start_time(e).month not in months]

    only = set(rules.get("only_teams") or [])
    if only:
        kept = [e for e in kept if only & set(teams(e))]

    if rules.get("from_top_flight_entry"):
        pl_ties = [start_time(e) for e in kept if top_flight & set(teams(e))]
        if not pl_ties:
            return []  # Premier League clubs haven't entered yet
        cutoff = min(pl_ties) - dt.timedelta(days=lead_days)
        kept = [e for e in kept if start_time(e) >= cutoff]

    return sorted(kept, key=start_time)


# ---------- writing ----------

def build_calendar(comp, events):
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//football-calendars//filtered from Sky Sports//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{comp['name']}",
        f"X-WR-CALDESC:{comp['name']} fixtures (filtered from Sky Sports)",
        f"X-APPLE-CALENDAR-COLOR:{comp.get('colour', '#1D4ED8')}",
        "X-PUBLISHED-TTL:PT3H",
        "REFRESH-INTERVAL;VALUE=DURATION:PT3H",
    ]
    body = "\n".join(lines + [tidy_event(e) for e in events] + ["END:VCALENDAR"])
    return body.replace("\n", "\r\n") + "\r\n"


def main():
    cfg = yaml.safe_load((ROOT / "competitions.yaml").read_text(encoding="utf-8"))
    OUT_DIR.mkdir(exist_ok=True)
    lead = int(cfg.get("round_lead_days", 4))
    cache = OUT_DIR / "premier-league-clubs.json"

    raw = {}
    problems = []
    for comp in cfg["competitions"]:
        try:
            raw[comp["sky_slug"]] = split_events(fetch(comp["sky_slug"]))
        except Exception as exc:  # keep the old file for this one
            problems.append(f"{comp['name']}: {exc}")

    # Which clubs are in the Premier League right now
    src = cfg.get("top_flight_source", "premier-league")
    if src not in raw:
        try:
            raw[src] = split_events(fetch(src))
        except Exception as exc:
            problems.append(f"Premier League club list: {exc}")
    top_flight = top_flight_teams(raw.get(src, []))
    if len(top_flight) >= 18:
        cache.write_text(json.dumps(sorted(top_flight), indent=1) + "\n", encoding="utf-8")
    elif cache.exists():
        top_flight = set(json.loads(cache.read_text(encoding="utf-8")))

    status = {}
    for comp in cfg["competitions"]:
        slug = comp["sky_slug"]
        if slug not in raw:
            status[comp["id"]] = "not updated (download failed, previous version kept)"
            continue
        rules = comp.get("rules") or {}
        if rules.get("from_top_flight_entry") and not top_flight:
            status[comp["id"]] = "not updated (Premier League club list unavailable)"
            continue
        events = apply_rules(raw[slug], rules, top_flight, lead)
        (OUT_DIR / f"{comp['id']}.ics").write_text(build_calendar(comp, events), encoding="utf-8")
        status[comp["id"]] = f"{len(events)} of {len(raw[slug])} matches"

    (OUT_DIR / "status.json").write_text(json.dumps({
        "last_run": dt.date.today().isoformat(),
        "feeds": status,
        "problems": problems,
    }, indent=1) + "\n", encoding="utf-8")
    write_index(cfg)

    for k, v in status.items():
        print(f"{k}: {v}")
    for p in problems:
        print("PROBLEM:", p, file=sys.stderr)


def write_index(cfg):
    base = os.environ.get("PAGES_URL", "").rstrip("/")
    rows = []
    for c in cfg["competitions"]:
        href = f"{base}/{c['id']}.ics" if base else f"{c['id']}.ics"
        rows.append(
            f'<li><span class="dot" style="background:{c.get("colour", "#1D4ED8")}"></span>'
            f'<strong>{html.escape(c["name"])}</strong><br>'
            f'<code>{html.escape(href)}</code></li>'
        )
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Football calendars</title>
<style>
body{{font-family:-apple-system,system-ui,sans-serif;max-width:640px;margin:2rem auto;padding:0 1rem;line-height:1.5}}
ul{{list-style:none;padding:0}} li{{margin:1rem 0}}
.dot{{display:inline-block;width:.8rem;height:.8rem;border-radius:50%;margin-right:.5rem}}
code{{word-break:break-all;font-size:.85rem}}
</style></head><body>
<h1>Football calendars</h1>
<p>Copy a link, then on iPhone: Calendar app &rarr; Calendars &rarr; Add Calendar &rarr; Add Subscription Calendar.</p>
<ul>{''.join(rows)}</ul>
</body></html>
"""
    (OUT_DIR / "index.html").write_text(page, encoding="utf-8")


if __name__ == "__main__":
    main()

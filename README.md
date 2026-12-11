# Football calendars

Filtered, colour-coded football fixture calendars built from Sky Sports' feeds.
They refresh automatically every 3 hours.

| Calendar | Colour | What's filtered out |
|---|---|---|
| Premier League | Purple | Nothing |
| Champions League | Yellow | Qualifiers and play-off round (June to August) |
| FA Cup | Orange | Rounds before Premier League clubs enter (third round) |
| League Cup | Green | Rounds before Premier League clubs enter |

The list of Premier League clubs is read from Sky's Premier League feed, so
promotion and relegation are picked up each season without any changes.

## Calendar links

    https://kunalamarnani.github.io/football-calendars/premier-league.ics
    https://kunalamarnani.github.io/football-calendars/champions-league.ics
    https://kunalamarnani.github.io/football-calendars/fa-cup.ics
    https://kunalamarnani.github.io/football-calendars/league-cup.ics

## Subscribing (so they sync through iCloud)

On iPhone: **Calendar app → Calendars → Add Calendar → Add Subscription Calendar**,
paste a link, then **Subscribe**. Check the account is **iCloud**, and set the colour if it
hasn't been picked up. Repeat for each link.

## Adding a competition (e.g. Euros, World Cup)

Open `competitions.yaml`, click the pencil icon, copy one of the blocks, change
the name, the Sky link name (`sky_slug`) and the colour, and commit. The new calendar is built
within a minute. Then subscribe to its link as above.

## Checking it's working

`docs/status.json` shows the date of the last run and how many matches each calendar holds.
If Sky is down, the previous version of each calendar is kept.

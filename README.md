<p align="center"><img src="web/icons/icon-192.png" width="96" alt=""></p>

<h1 align="center">Evo System</h1>
<p align="center"><b>An open-source live organiser for competitions, college fests, hackathons, sports meets, quizzes and any other event.</b><br>
Build your own boards out of boxes and tables, pick a themed look, and run the event from every phone at once.</p>

<p align="center"><img src="docs/screenshots/live.png" alt="A competition board with a live leaderboard, round timer and scoreboard" width="860"></p>

## What it does
- **Build it your way.** Each event has pages (tabs), and each page holds boxes you add, resize (small, medium, full width), reorder, duplicate, hide or move to another page.
- **Nine kinds of box:**

  | Box | Use it for |
  |---|---|
  | **Table** | Anything with rows: teams, players, volunteers, budget, schedule, check-in. You choose the columns: text, number, drop-down choice, tick box, date, time, star rating, link, or an automatic **total** that adds number columns (round scores, judges' marks). Search, sort, paste rows straight from Excel or Google Sheets, download CSV. |
  | **Leaderboard** | Ranks any table by any score column, live, with gold/silver/bronze. Highest or lowest first (fastest time). Ties share a rank. |
  | **Stat** | One big number from a table: count of rows, number ticked (checked in, paid), total, average, lowest, highest. |
  | **Counter** | Big + and − buttons with an optional goal bar: footfall, laps, tokens, trades. |
  | **Timer** | A shared countdown, stopwatch, or countdown to a date and time. Every screen shows the same time. |
  | **Checklist, Notes, Announcement, Links** | Tasks, rules and contacts, a big banner message, buttons to forms, maps and live streams. |

- **Themes for themed events.** Twelve presets (Midnight, Paper, Neon arcade, Campus, Sports arena, Gold gala, Forest, Sunset, Ocean, Hacker, Festival, Minimal), then your own accent, background, box and text colours, light/dark, six font styles, background patterns, spacing, corner roundness, motion on/off, and your own logo. Everyone's screen changes within two seconds.
- **Templates to start fast:** Competition, College fest, Hackathon, Sports meet, Quiz night, Trade/barter fair, Conference, Cultural night, or Blank. Rename or delete anything afterwards.
- **Live for the whole team.** Volunteers open the link on their phones and enter a PIN. Every change shows on every screen within two seconds, and the **history** records who changed what.
- **Big-screen display mode** for projectors and TVs: large text, no buttons. Add `?display=1&cycle=20` to rotate through the pages every 20 seconds.
- **Public view** (optional): anyone with the link can watch the leaderboard read-only, without a PIN.
- **Your data stays yours.** Everything is saved on the computer running it (`data/event.json`) after every change, with rolling backups and an auto-updated Excel workbook (`data/event.xlsx`). Download Excel, CSV or a full event file at any time and import it elsewhere.
- **Install it like an app** on Android, iPhone, Windows and Mac (it is a Progressive Web App).
- **Works without internet** on a local Wi-Fi network. No accounts, no cloud, no tracking.

## Quick start

**Windows:** install Python from [python.org](https://www.python.org/downloads/) (tick "Add python.exe to PATH"), then double-click **`START.bat`**.
**macOS / Linux:** `./start.sh`

The window shows:

```
  On this computer:          http://localhost:8765
  Phones on the same Wi-Fi:  http://192.168.1.20:8765
  Editor PIN (volunteers):   483920
  Organiser PIN (you):       71650243
```

Open the link, and on phones enter the PIN. The computer running Evo System is always the organiser. That is it.

**Public link** (phones on mobile data, anywhere): double-click **`START-ONLINE.bat`** (or `./start.sh online`). It prints a secure `https://….trycloudflare.com` link to share. See [docs/HOSTING.md](docs/HOSTING.md) for this and for hosting on a server or making a phone app.

**Running an event?** Read the one-page **[event-day guide](docs/EVENT-DAY.md)**: start it, share the link, change the PIN, and what to do if anything crashes.

## Who can do what
| | Watch | Edit tables, scores, timers, layout, theme | Templates, import, PINs, devices, public view |
|---|:-:|:-:|:-:|
| Anyone with the link, if **public view** is on | ✓ | | |
| **Editor PIN** (volunteers, judges) | ✓ | ✓ | |
| **Organiser PIN**, or the host computer itself | ✓ | ✓ | ✓ |

Change PINs in **Menu → Devices and PINs** (this also signs out every other device), or set them with the `EVO_PIN` and `EVO_ADMIN_PIN` environment variables.

## Screenshots
| Themes | Phone | Big screen |
|---|---|---|
| <img src="docs/screenshots/theme.png" width="300" alt="Theme panel"> | <img src="docs/screenshots/phone.png" width="160" alt="Phone view"> | <img src="docs/screenshots/display.png" width="300" alt="Display mode"> |
| <img src="docs/screenshots/fest.png" width="300" alt="College fest template"> | <img src="docs/screenshots/edit.png" width="300" alt="Editing the layout"> | <img src="docs/screenshots/hackathon.png" width="300" alt="Hackathon template"> |

## How it is built
- **`server.py`**: a small web server using only the Python standard library (3.10+). PIN sign-in with rate limiting, HttpOnly SameSite cookies, a strict Content Security Policy, safe atomic saves, backups, Excel auto-save.
- **`evo_core.py`**: the event document and every change ("op") that can be made to it. Browsers never upload the whole event; they send small ops such as "set this cell", and every op is checked and size-limited. A failed op changes nothing, and a retried op (bad Wi-Fi) is never applied twice.
- **`evo_templates.py`**: the starting templates. **`evo_excel.py`**: Excel and CSV export, with protection against spreadsheet formula injection.
- **`web/`**: the app. Plain HTML, CSS and JavaScript with no frameworks and nothing loaded from the internet. All text is inserted as text, never as HTML.
- **`tests/`**: `py -m unittest discover tests` (runs on Windows and Linux in GitHub Actions).

## Settings
| Variable | Default | Meaning |
|---|---|---|
| `PORT` or `EVO_PORT` | `8765` | Port to listen on |
| `EVO_HOST` | `0.0.0.0` | Address to listen on (`127.0.0.1` = this computer only) |
| `EVO_DATA` | `./data` | Where the event, backups and Excel file are saved |
| `EVO_PIN`, `EVO_ADMIN_PIN` | random | Editor and organiser PINs |
| `EVO_TRUST_LOCAL` | `1` | `0` = the host computer must enter a PIN too (always use `0` on a cloud server) |

## Keyboard shortcuts
`E` edit layout · `T` theme · `1`–`9` jump to a page · `Enter` in a table moves down a row · `Esc` cancels a cell edit.

## Contributing
Ideas, bug reports and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Licence
[MIT](LICENSE). Free to use, change and share, including for paid events.

*Evo System grew out of a small ledger built for one college card-trading event, and was rebuilt so that any organiser can use it for any event.*

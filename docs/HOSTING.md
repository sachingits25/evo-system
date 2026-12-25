# Hosting Evo System and using it as a phone app

Pick the option that fits your event. All of them use the same app and the same data file.

| Option | Internet needed? | Cost | Best for |
|---|---|---|---|
| 1. One laptop + venue Wi-Fi | No | Free | Most college events |
| 2. Laptop + public link (Cloudflare) | Yes | Free | Volunteers on mobile data, judges elsewhere |
| 3. A server (Render, Railway, a VPS, Docker) | Yes | Free to a few dollars a month | Multi-day events, no laptop to keep on |

---

## 1. One laptop + Wi-Fi (no internet)
1. Install Python 3.10 or newer ([python.org](https://www.python.org/downloads/); on Windows tick **Add python.exe to PATH**).
2. Double-click `START.bat` (Windows) or run `./start.sh` (macOS/Linux).
3. Connect every phone to the **same Wi-Fi** as the laptop and open the `http://192.168.x.x:8765` address the window shows.
4. If phones cannot connect: allow Python through the firewall when Windows asks (choose **Private networks**), and make sure the Wi-Fi is not a "guest" network that isolates devices. A phone hotspot from the organiser's phone works well too.

Keep the laptop plugged in and set it to never sleep while the event runs.

## 2. Public link with Cloudflare Tunnel (free, no account)
This gives a secure `https://` address that works on mobile data, and lets phones install Evo as an app.

**Windows**
1. Install cloudflared once: `winget install --id Cloudflare.cloudflared`
   (or download `cloudflared-windows-amd64.exe` from [the releases page](https://github.com/cloudflare/cloudflared/releases/latest), rename it to `cloudflared.exe` and put it in the `tools` folder).
2. Double-click `START-ONLINE.bat`. After a few seconds it prints a line such as `https://quiet-river-1234.trycloudflare.com`. Share that link.

**macOS / Linux**
1. `brew install cloudflared` (macOS) or see [Cloudflare's downloads](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/).
2. `./start.sh online`

Notes:
- The link is random and **changes every restart**. For a permanent address use a free Cloudflare account and a named tunnel, or option 3.
- Through the link nobody is trusted automatically: everyone needs a PIN. Only the laptop itself (opened at `http://localhost:8765`) is the organiser without a PIN.

## 3. Host it on a server
Always set **`EVO_TRUST_LOCAL=0`**, **`EVO_PIN`** and **`EVO_ADMIN_PIN`** on a server, and keep the data folder on a **persistent disk**, or the event is lost when the server restarts.

### Docker (any VPS or home server)
```
docker build -t evo-system .
docker run -d --name evo -p 8765:8765 -v evo-data:/data \
  -e EVO_PIN=246810 -e EVO_ADMIN_PIN=97531086 evo-system
```
Put it behind HTTPS (for example [Caddy](https://caddyserver.com/): `caddy reverse-proxy --from events.example.org --to localhost:8765`).

### Render
1. Fork this repository on GitHub.
2. On [render.com](https://render.com): **New → Blueprint**, pick your fork. `render.yaml` sets up the service, health check and a 1 GB disk at `/data`.
3. Enter `EVO_PIN` and `EVO_ADMIN_PIN` when asked. Render gives you an `https://….onrender.com` address.
(A persistent disk needs a paid instance. On the free tier the event resets whenever the service sleeps, so download the event file from the menu regularly.)

### Railway, Fly.io and others
Any host that runs a Dockerfile works. Set the environment variables above, mount a volume at `/data`, and the app listens on the `PORT` the host provides.

### Plain Python on a Linux server
```
git clone https://github.com/sachingits25/evo-system && cd evo-system
python3 -m pip install --user openpyxl
EVO_TRUST_LOCAL=0 EVO_PIN=246810 EVO_ADMIN_PIN=97531086 python3 server.py
```
Use systemd or `tmux` to keep it running, and a reverse proxy for HTTPS.

---

## Install it on phones as an app
Evo System is a **Progressive Web App**: once installed it opens full screen from the home screen, with its own icon, like a normal app. Installing needs an `https://` address (option 2 or 3) or `localhost`.

- **Android (Chrome, Edge, Samsung Internet):** open the link → menu **⋮** → **Install app** / **Add to Home screen**. Or use **Menu → Install as an app** inside Evo.
- **iPhone / iPad (Safari):** open the link → **Share** → **Add to Home Screen**.
- **Windows / macOS (Chrome or Edge):** click the install icon at the right of the address bar.

On a plain Wi-Fi address (`http://192.168…`) phones can still add a home-screen shortcut; it just opens in the browser.

### Want it in the Play Store or App Store?
Because it is a standards-based web app, you can wrap your hosted copy (option 3, with a fixed `https://` address) into store packages without writing native code:
1. Go to [PWABuilder](https://www.pwabuilder.com/) and enter your address.
2. Download the **Android** package (a Trusted Web Activity, ready for the Google Play Console) and/or the **iOS** project (open in Xcode on a Mac).
3. Follow PWABuilder's instructions to sign and upload. Store developer accounts are paid by Google and Apple.

The installed app always shows the live event from your server, so updates you make appear instantly with no app update.

## Backups and moving an event
- Data lives in `data/` (or `EVO_DATA`): `event.json` (the event), `backups/` (a copy at most every 20 seconds, the newest 300 kept), `event.xlsx` (auto-updated Excel), `pins.json`, `sessions.json`.
- To move an event: **Menu → Event file (.json)** on the old copy, then **Menu → Import an event file** on the new one (organiser only).
- To restore a backup: stop the server, copy a file from `data/backups/` over `data/event.json`, start again.

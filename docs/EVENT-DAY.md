# Event-day guide (one page)

Print this or keep it open on the organiser's phone.

## The day before
- [ ] Laptop charged, charger packed, **sleep turned off** (Windows: Settings → System → Power → Screen and sleep → Never while plugged in).
- [ ] Start Evo System (`START.bat`) and check every page, column and timer you need.
- [ ] Do a test with two volunteers' phones: open the link, enter the PIN, change a score, see it change on the other phone.
- [ ] **Menu → Devices and PINs**: set the PINs you will use tomorrow. Write the **editor PIN** for volunteers. Keep the **organiser PIN** to yourself.
- [ ] **Menu → Event file (.json)**: download a copy to your phone or a pen drive.

## Starting on the day
1. Plug in the laptop and connect it to the venue Wi-Fi (or your phone's hotspot).
2. Double-click **`START.bat`**. Keep the black window open (minimise it, do not close it).
   - Need a link that works on mobile data? Use **`START-ONLINE.bat`** instead and copy the `https://….trycloudflare.com` line.
3. Share the link and the **editor PIN** with volunteers (a WhatsApp message is fine).
4. For a projector or TV: open the link on that screen and click **Display** (or add `?display=1&cycle=20` to rotate pages).

## Changing the PIN
- In the app: **Menu → Devices and PINs → Change PINs**. Every other device is signed out and must use the new PIN.
- If you are locked out: on the laptop open `http://localhost:8765` (no PIN needed there), or stop the server and edit `data/pins.json`.
- Lost or stolen phone: **Menu → Devices and PINs → Sign out** next to that device, then change the editor PIN.

## If something goes wrong
| Problem | Fix |
|---|---|
| A phone says "Cannot reach the event" | Same Wi-Fi as the laptop? Laptop awake? Is the black window still open? Try the link again. |
| Red dot in the top bar | That phone lost connection. Changes made while red were **not** saved; redo them once the dot is green. |
| The black window was closed / laptop restarted | Double-click `START.bat` again. Nothing is lost: everything is saved after every change. If you used the public link, it is a **new link**: share it again. |
| Public link stopped working | Close both windows, start `START-ONLINE.bat` again, share the new link. Volunteers on Wi-Fi can keep using the Wi-Fi address meanwhile. |
| "Too many wrong PINs" | Wait 5 minutes, or use the laptop directly. |
| Someone deleted the wrong thing | Check **Menu → History** for who and what. To roll back: stop the server, copy the newest good file from `data/backups/` over `data/event.json`, start again. |
| Excel file will not update | It is open in Excel. Close it; Evo writes `event_COPY.xlsx` meanwhile. |
| Laptop died completely | On any other computer: install Python, copy the Evo folder (including `data/`) from your pen drive, run `START.bat`. Or start fresh and **Import** the event file you downloaded. |

## After the event
- **Menu → Excel workbook** for results and accounts, **Menu → Archive a copy** for your records.
- Turn off **public view** if you used it, and close the black window to stop the server.

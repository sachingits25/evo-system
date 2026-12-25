# Contributing to Evo System

Thanks for helping. Evo System aims to stay **simple to run** (one Python file to start, no required packages, works offline), so please keep that in mind.

## Set up
```
git clone https://github.com/sachingits25/evo-system
cd evo-system
python server.py              # or py server.py on Windows
python -m unittest discover tests
```

## Guidelines
- **New kind of box?** Add it to `BLOCK_TYPES`, `make_block`, `BLOCK_ALLOWED` and `_import_block` in `evo_core.py`, a renderer in `RENDER` in `web/app.js`, and a test.
- **New theme preset?** Add a line to the preset list at the top of `web/style.css`, to `PRESETS` in `evo_core.py` and to `PRESET_INFO` in `web/app.js`.
- **New template?** Add a function to `evo_templates.py` and list it in `TEMPLATES`. The round-trip test checks it automatically.
- Every change from the browser must be a validated op in `evo_core.py`. Never trust what the browser sends.
- In `web/app.js`, build elements with `h()`; do not use `innerHTML` with user text.
- No external CDNs or trackers: the app must work on a venue's Wi-Fi with no internet.
- Run the tests before opening a pull request.

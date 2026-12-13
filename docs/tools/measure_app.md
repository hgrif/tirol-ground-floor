# Measurement web app (phone over Wi-Fi)

```bash
uv run tirol measure-app              # starts on http://<laptop-ip>:8771 (Ctrl+C stops it)
uv run tirol measure-app --status     # print a summary of today's session in the terminal
```

A mobile-first local web app served by your laptop so you can walk through Tirol 104 with your phone (on the same Wi-Fi), view the interactive floor plan and Dutch on-site instructions, type measurements, attach camera photos, and get live sanity checks — without touching `model/measurements.csv`.

## Connecting from your phone

1. Make sure your laptop and phone are on the same Wi-Fi network.
2. Run `uv run tirol measure-app` in the repo root on your laptop.
3. The terminal prints the Wi-Fi URL, e.g. `http://192.168.1.42:8771/`. Open that URL in Safari or Chrome on your phone (it is also displayed in the top bar on the laptop).
4. If macOS Firewall asks whether to allow incoming network connections for Python, click **Allow**.

## What it shows and saves

- **Default list**: automatically opens to the latest `docs/measurement_sessions/*/remeasure.json` shortlist (with its Dutch hints), with filter chips for **Aandacht** (needs attention), **Alles**, zones **Z1–Z6**, and **Notities** (`N01`–`N05` plus new free notes).
- **Interactive SVG floor plan**: auto-zooms to the selected reading, shows rooms, walls, openings and kitchen anchors (`A`, `P0`–`P5`), supports pan/pinch-zoom, and lets you tap any marker to jump to that reading.
- **Blind mode (`Blind`)**: hides model values and earlier readings until toggled off, so you can measure without anchoring.
- **Photos**: tap **Foto maken / kiezen** on any reading or free note to take a photo directly with the phone camera; images are stored in `docs/measurement_sessions/<date>/photos/`.
- **Live sanity checks**: flags large differences from the model (> 150 mm), warns when a laser reading looks ~120 mm short (laser body length offset), checks cupboard consistency (`M69 + M112 ≈ M72`), roof step (`M113 − M114`), and kitchen triangle inequalities (including `M83`).
- **Safe storage**: everything is written atomically to `docs/measurement_sessions/<YYYY-MM-DD>/session.json` (plus `photos/`). `model/measurements.csv` stays read-only until you review the session (or download CSV from **Overzicht**) and merge the approved readings.

## Options

| Flag | Default | Meaning |
|---|---|---|
| `--host` | `0.0.0.0` | Bind address (`127.0.0.1` for laptop-only) |
| `--port` | `8771` | TCP port |
| `--session PATH` | `docs/measurement_sessions/<today>/session.json` | Where session data and `photos/` are saved |
| `--remeasure PATH` | Latest `docs/measurement_sessions/*/remeasure.json` | Shortlist file |
| `--no-open` | off | Do not automatically open the laptop browser |
| `--status` | off | Print the session summary in the terminal and exit |

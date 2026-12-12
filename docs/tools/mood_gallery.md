# Mood gallery (claude.ai artifact)

Two artifacts:

- **Current, private:** "Tirol 104 mood renders, 12 December" <https://claude.ai/artifact/FVaCndNTkmhshrVj4ZUpep>
  (slug `755d3aa0-6b0c-4e4d-badd-0a90ce04ccc5`), updated 2026-12-12.
- **Public link:** <https://claude.ai/artifact/RjEKHmASipfqpXwXXAkSq5> (slug `c840c5a4-8843-4510-a553-b13151516cf0`),
  still the 2026-12-11 moods.

A contact sheet of the Layer-2 AI mood renders (`derived/optie_N/views/tirol_main/mood/<cam>_mood.png`): one row per
option (optie_1–5), one column per view (living → kitchen, living front, back room → street, dining wide,
dining → living — the rows of `derived/_compare/tirol_main_mood.png`), then the views only that option has
(`EXTRA_VIEWS`, e.g. optie_3 window seat). Each cell toggles to its Blender base render
(`views/tirol_main/eye/<cam>.png`); a lightbox steps through views (← →) and options (↑ ↓). Badges come from the
`<cam>_mood.check.json` sidecars (strict structure check); moods without a sidecar show "not checked", missing moods
"not rendered".

## Update after new moods

```bash
# private, dated page
uv run python scripts/build_mood_gallery.py --title "Tirol 104 mood renders, 12 December" --out site_mood/2026-12-12
# public page -> site_mood/index.html
uv run python scripts/build_mood_gallery.py
```

Output is gitignored (JPEG data: URIs, ~6 MB). Republish the `index.html` with `publish_files` to the matching slug above
(public page: also `shared_live: "public"`, `artifact_title: "Tirol 104 mood renders"`). A view all options share goes in
`VIEWS`, one option's own camera in `EXTRA_VIEWS`.

# Mood gallery (claude.ai artifact)

Published (public link): <https://claude.ai/artifact/RjEKHmASipfqpXwXXAkSq5> (slug `c840c5a4-8843-4510-a553-b13151516cf0`),
updated 2026-12-12. This is the only gallery; update it in place.

A contact sheet of the Layer-2 AI mood renders (`derived/optie_N/views/tirol_main/mood/<cam>_mood.png`): one row per
option (optie_1–5), one column per view (living → kitchen, living front, back room → street, dining wide,
dining → living — the rows of `derived/_compare/tirol_main_mood.png`), then the views only that option has
(`EXTRA_VIEWS`, e.g. optie_3 window seat). Each cell toggles to its Blender base render
(`views/tirol_main/eye/<cam>.png`); a lightbox steps through views (← →) and options (↑ ↓). Badges come from the
`<cam>_mood.check.json` sidecars (strict structure check); moods without a sidecar show "not checked", missing moods
"not rendered".

## Update after new moods

```bash
uv run python scripts/build_mood_gallery.py   # -> site_mood/index.html (gitignored; JPEG data: URIs, ~7 MB)
```

Then republish `site_mood/index.html` to the artifact with `publish_files` (slug above, `shared_live: "public"`,
`artifact_title: "Tirol 104 mood renders"`). A view all options share goes in `VIEWS`, one option's own camera in
`EXTRA_VIEWS`. Then record the publish (commit the moods first):
`uv run tirol dashboard --mark-published mood_gallery <new artifact version>` and commit `docs/tools/published.json`.
`--title` and `--out` build a separate page, only when asked for one.

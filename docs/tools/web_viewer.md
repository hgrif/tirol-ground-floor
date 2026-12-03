# Shareable Web Viewer (`tirol build-web`)

`tirol build-web` packages the design variants (`model/variants/*.json`), exact-mm geometry (`geometry.json`), check
reports (`report.md`), 2D plans, styled Blender renders, and AI mood renders into a **100% static client-side web app**
(plain HTML, CSS, JavaScript, and WebP images — no server or Node build step required).

## Build & preview locally

```bash
# Build into site/ (gitignored)
uv run tirol build-web

# Build and start a local preview server at http://127.0.0.1:8000/
uv run tirol build-web --serve --port 8000

# Customize WebP compression or output directory
uv run tirol build-web --out dist --quality 86 --max-width 1920
```

You can also open `site/index.html` directly in a browser via `file://` (the builder writes both `data/manifest.json`
and `data/manifest.js` so local double-click works without CORS issues).

## Features

- **Explore mode**: exact-mm interactive SVG floor plan with clickable camera pins + FOV cones linked to each styled
  eye-level render, hover dimensions for rooms and furniture, and a **Blender Styled ↔ AI Mood** wipe slider.
- **Compare Options mode**: compare Option I–IV from the same camera angle via wipe slider, side-by-side view, or
  2×2 grid.
- **Plan & Notes mode**: 2D dimensioned plan, existing-vs-proposed comparison, structural engineer notes, design check
  findings, room areas, and walkway widths.
- **Direct share links**: URL hash stores active mode, option, style, and camera (`Copy Link` button).

## Deploying to static hosting

### GitHub Pages
1. Run `uv run tirol build-web` (the output includes `.nojekyll`).
2. Publish `site/` to a `gh-pages` branch, or use `actions/upload-pages-artifact` + `actions/deploy-pages`.
3. **Privacy note:** GitHub Pages on a private repo requires GitHub Pro/Team, and Pages sites on standard plans are
   publicly accessible to anyone with the URL.

### Cloudflare Pages or Netlify (good for private/unlisted sharing)
- **Cloudflare Pages**: `wrangler pages deploy site --project-name tirol-104` (optionally gated behind Cloudflare Access).
- **Netlify**: drag-and-drop the `site/` folder onto Netlify Drop, or run `netlify deploy --dir=site --prod`.

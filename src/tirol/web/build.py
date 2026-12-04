"""Build a self-contained static HTML/CSS/JS showcase for Tirol 104 variants and styled renders.

Run via:
    uv run tirol build-web [--out site] [--variant optie_1 ...] [--quality 86] [--max-width 1920] [--serve]

Outputs a zero-backend static bundle (suitable for GitHub Pages, Cloudflare Pages, Netlify, or opening
directly via file://) containing WebP-compressed renders, an exact-mm geometry manifest, parsed check
reports, and an interactive floor-plan + render comparator frontend.
"""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import re
import shutil
import socketserver
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from PIL import Image
from shapely.geometry import Polygon

from tirol.design.apply import VARIANTS_DIR, list_variants
from tirol.paths import DERIVED, NEUTRAL_STYLE, outputs
from tirol.plan import ROOT
from tirol.style import STYLES_DIR, list_styles

STATIC_DIR = Path(__file__).resolve().parent / "static"
DEFAULT_OUT = ROOT / "site"

EYE_ORDER = [
    "living_to_kitchen", "kitchen_to_dining", "dining_wide", "dining_to_living", "living_front",
    "backroom_to_street", "front_to_garden", "entrance_to_stairs", "stairs_side", "eye_level",
]  # fmt: skip
ORBIT_ORDER = ["front_left", "front_right", "rear_right", "rear_left"]

CAMERA_LABELS: dict[str, str] = {
    "living_to_kitchen": "Living → Kitchen",
    "kitchen_to_dining": "Kitchen → Dining",
    "dining_wide": "Dining (wide)",
    "dining_to_living": "Dining → Living",
    "living_front": "Living Front",
    "backroom_to_street": "Back Room → Street",
    "front_to_garden": "Front → Garden",
    "entrance_to_stairs": "Entrance → Stairs",
    "stairs_side": "Stairs (side)",
    "eye_level": "Eye Level",
    "birdseye": "Bird's-eye",
    "top_ortho": "Top Ortho",
    "overview": "Overview Sheet",
    "front_left": "Cut-away Front Left",
    "front_right": "Cut-away Front Right",
    "rear_right": "Cut-away Rear Right",
    "rear_left": "Cut-away Rear Left",
}

ROMAN_MAP = {"1": "I", "2": "II", "3": "III", "4": "IV", "5": "V", "6": "VI", "7": "VII", "8": "VIII"}


def human_label(key: str) -> str:
    if key in CAMERA_LABELS:
        return CAMERA_LABELS[key]
    return key.replace("_", " ").strip().title()


def short_variant_label(name: str) -> str:
    m = re.fullmatch(r"optie_(\d+)", name)
    if m:
        num = m.group(1)
        return f"Option {ROMAN_MAP.get(num, num)}"
    return name.replace("_", " ").title()


def _round_pts(pts: list[list[float]] | list[tuple[float, float]]) -> list[list[float]]:
    return [[round(float(p[0]), 1), round(float(p[1]), 1)] for p in pts]


def parse_report_md(text: str) -> dict[str, Any]:
    """Parse a check-variant report.md into structured counts, sections, and metrics."""
    lines = text.splitlines()
    ok = bool(lines and ": OK" in lines[0])
    counts = {"errors": 0, "warnings": 0, "info": 0}
    for line in lines[:6]:
        m = re.search(r"(\d+)\s+errors?,\s+(\d+)\s+warnings?,\s+(\d+)\s+info", line)
        if m:
            counts = {"errors": int(m.group(1)), "warnings": int(m.group(2)), "info": int(m.group(3))}
            break

    sections: list[dict[str, Any]] = []
    current_section: dict[str, Any] | None = None
    total_area_m2: float | None = None
    zone_areas: dict[str, float] = {}
    counter_length_mm: int | None = None
    work_triangle: dict[str, int] | None = None
    walkways: list[dict[str, Any]] = []
    clear_heights: list[dict[str, Any]] = []

    in_walkway_table = False
    for raw in lines[1:]:
        line = raw.strip()
        if line.startswith("## "):
            title = line[3:].strip()
            in_walkway_table = False
            if title == "Metrics":
                current_section = None
            else:
                current_section = {"title": title, "items": []}
                sections.append(current_section)
            continue

        if current_section is not None:
            m_item = re.match(r"^-\s+\*\*(error|warning|info)\*\*:\s+(.*)$", line)
            if m_item:
                level, body = m_item.group(1), m_item.group(2).strip()
                refs = ""
                m_ref = re.search(r"\s+`([^`]+)`$", body)
                if m_ref:
                    refs = m_ref.group(1)
                    body = body[: m_ref.start()].strip()
                current_section["items"].append({"level": level, "text": body, "refs": refs})
            continue

        # Metrics section parsing
        if line.startswith("- Room area:"):
            m_tot = re.search(r"Room area:\s+([\d.]+)\s*m2", line)
            if m_tot:
                total_area_m2 = float(m_tot.group(1))
            m_zones = re.search(r"\(([^)]+)\)", line)
            if m_zones:
                for chunk in m_zones.group(1).split(","):
                    parts = chunk.strip().rsplit(" ", 1)
                    if len(parts) == 2:
                        try:
                            zone_areas[parts[0].strip()] = float(parts[1])
                        except ValueError:
                            pass
        elif line.startswith("- Counter length:"):
            m_cl = re.search(r"(\d+)\s*mm", line)
            if m_cl:
                counter_length_mm = int(m_cl.group(1))
        elif line.startswith("- Work triangle:"):
            wt: dict[str, int] = {}
            for k, pat in (
                ("sink_hob", r"sink-hob\s+(\d+)"),
                ("hob_fridge", r"hob-fridge\s+(\d+)"),
                ("fridge_sink", r"fridge-sink\s+(\d+)"),
                ("sum", r"sum\s+(\d+)"),
            ):
                m_wt = re.search(pat, line)
                if m_wt:
                    wt[k] = int(m_wt.group(1))
            if wt:
                work_triangle = wt
        elif line.startswith("| Route from front door"):
            in_walkway_table = True
        elif in_walkway_table:
            if not line.startswith("|"):
                in_walkway_table = False
            elif not line.startswith("|---"):
                cells = [c.strip() for c in line.strip("|").split("|")]
                if len(cells) >= 2 and cells[1].isdigit():
                    walkways.append({"route": cells[0], "width_mm": int(cells[1])})
        elif line.startswith("- Clear height after floor build-up:"):
            rest = line.split(":", 1)[1].strip()
            for chunk in rest.split(","):
                parts = chunk.strip().rsplit(" ", 1)
                if len(parts) == 2 and parts[1].isdigit():
                    clear_heights.append({"room": parts[0].strip(), "height_mm": int(parts[1])})

    return {
        "ok": ok,
        **counts,
        "total_area_m2": total_area_m2,
        "zone_areas": zone_areas,
        "counter_length_mm": counter_length_mm,
        "work_triangle": work_triangle,
        "walkways": walkways,
        "clear_heights": clear_heights,
        "sections": [s for s in sections if s["items"]],
    }


def _convert_image(src: Path, dst: Path, *, quality: int, max_width: int) -> dict[str, Any]:
    """Convert PNG/JPG/WEBP to an optimized WebP at `dst` and return {src, w, h} metadata."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        if im.mode not in ("RGB", "RGBA"):
            im = im.convert("RGB")
        w, h = im.size
        if max_width > 0 and w > max_width:
            scale = max_width / w
            w, h = max_width, max(1, round(h * scale))
            im = im.resize((w, h), Image.Resampling.LANCZOS)
        im.save(dst, format="WEBP", quality=quality, method=4)
    return {"w": w, "h": h}


def _compact_geometry(geo: dict[str, Any]) -> dict[str, Any]:
    """Extract a lightweight, exact-mm geometry bundle for interactive client-side SVG rendering."""
    all_x: list[float] = []
    all_y: list[float] = []

    def _collect(pts: list[list[float]]) -> None:
        for p in pts:
            all_x.append(float(p[0]))
            all_y.append(float(p[1]))

    footprint = _round_pts(geo.get("footprint", []))
    _collect(footprint)

    walls = []
    for w in geo.get("walls", []):
        poly = _round_pts(w["polygon"])
        _collect(poly)
        walls.append(
            {
                "id": w["id"],
                "type": w.get("type", "partition"),
                "status": w.get("status", "existing"),
                "polygon": poly,
            }
        )

    removed_walls = []
    for w in geo.get("removed_walls", []):
        poly = _round_pts(w["polygon"])
        _collect(poly)
        removed_walls.append({"id": w["id"], "polygon": poly})

    rooms = []
    for r in geo.get("rooms", []):
        poly = _round_pts(r["polygon"])
        _collect(poly)
        sp = Polygon(poly)
        area_m2 = round(sp.area / 1e6, 1) if sp.is_valid and not sp.is_empty else 0.0
        pt = sp.representative_point() if not sp.is_empty else None
        label_xy = [round(pt.x, 1), round(pt.y, 1)] if pt is not None else [0.0, 0.0]
        rooms.append(
            {
                "id": r["id"],
                "name": r.get("name", r["id"]),
                "zone": r.get("zone", "other"),
                "ceiling_height": r.get("ceiling_height", 2450),
                "area_m2": area_m2,
                "label_xy": label_xy,
                "polygon": poly,
            }
        )

    openings = []
    for o in geo.get("openings", []):
        openings.append(
            {
                "id": o["id"],
                "kind": o.get("kind", "opening"),
                "center": [round(float(o["center"][0]), 1), round(float(o["center"][1]), 1)],
                "length": round(float(o["length"]), 1),
                "depth": round(float(o.get("depth", 200)), 1),
                "angle_rad": round(float(o.get("angle_rad", 0.0)), 4),
            }
        )

    fixtures = []
    for f in geo.get("fixtures", []):
        poly = _round_pts(f["polygon"])
        _collect(poly)
        fixtures.append({"id": f["id"], "kind": f.get("kind", "fixture"), "polygon": poly})

    items = []
    for it in geo.get("items", []):
        poly = _round_pts(it["polygon"])
        _collect(poly)
        items.append(
            {
                "id": it["id"],
                "type": it.get("type", ""),
                "name": it.get("name", it["id"]),
                "category": it.get("category", "other"),
                "w": round(float(it.get("w", 0))),
                "d": round(float(it.get("d", 0))),
                "h": round(float(it.get("h", 0))),
                "center": [round(float(it["center"][0]), 1), round(float(it["center"][1]), 1)],
                "polygon": poly,
            }
        )

    cameras: dict[str, dict[str, Any]] = {}
    vmeta = geo.get("variant") if isinstance(geo.get("variant"), dict) else {}
    raw_cams = vmeta.get("cameras") if isinstance(vmeta.get("cameras"), dict) else {}
    for cid, c in raw_cams.items():
        if isinstance(c, dict) and "location" in c and "target" in c:
            cameras[cid] = {
                "id": cid,
                "label": human_label(cid),
                "location": [round(float(v), 1) for v in c["location"]],
                "target": [round(float(v), 1) for v in c["target"]],
                "lens": round(float(c.get("lens", 20.0)), 1),
            }
    single_cam = vmeta.get("camera")
    if not cameras and isinstance(single_cam, dict) and "location" in single_cam and "target" in single_cam:
        cameras["eye_level"] = {
            "id": "eye_level",
            "label": human_label("eye_level"),
            "location": [round(float(v), 1) for v in single_cam["location"]],
            "target": [round(float(v), 1) for v in single_cam["target"]],
            "lens": round(float(single_cam.get("lens", 18.0)), 1),
        }

    bounds = (
        [round(min(all_x), 1), round(min(all_y), 1), round(max(all_x), 1), round(max(all_y), 1)]
        if all_x and all_y
        else [0.0, 0.0, 5200.0, 8400.0]
    )
    return {
        "bounds": bounds,
        "footprint": footprint,
        "rooms": rooms,
        "walls": walls,
        "removed_walls": removed_walls,
        "openings": openings,
        "fixtures": fixtures,
        "items": items,
        "cameras": cameras,
    }


def _collect_styled_views(
    styled_dir: Path,
    *,
    rel_prefix: str,
    img_out_dir: Path,
    cameras: dict[str, dict[str, Any]],
    quality: int,
    max_width: int,
) -> list[dict[str, Any]]:
    """Collect and convert all styled renders inside `views/<style>/`, pairing any AI mood renders."""
    views: list[dict[str, Any]] = []
    mood_dir = styled_dir / "mood"
    mood_by_cam: dict[str, Path] = {}
    if mood_dir.is_dir():
        for mp in sorted(mood_dir.glob("*_mood.png")):
            cam_key = mp.stem[: -len("_mood")]
            mood_by_cam[cam_key] = mp

    def _add(view_id: str, kind: str, src_path: Path, cam_id: str | None = None) -> None:
        if not src_path.is_file():
            return
        fname = f"{kind}_{view_id}.webp" if kind == "eye" else f"{view_id}.webp"
        meta = _convert_image(src_path, img_out_dir / fname, quality=quality, max_width=max_width)
        entry: dict[str, Any] = {
            "id": view_id,
            "label": human_label(view_id),
            "kind": kind,
            "camera_id": cam_id if (cam_id and cam_id in cameras) else None,
            "src": f"{rel_prefix}/{fname}",
            **meta,
        }
        if view_id in mood_by_cam:
            mfname = f"mood_{view_id}.webp"
            mmeta = _convert_image(mood_by_cam[view_id], img_out_dir / mfname, quality=quality, max_width=max_width)
            entry["mood"] = {"src": f"{rel_prefix}/{mfname}", **mmeta}
        views.append(entry)

    # 1. Named eye-level renders (preferred primary order)
    eye_dir = styled_dir / "eye"
    if eye_dir.is_dir():
        eye_files = sorted(
            eye_dir.glob("*.png"),
            key=lambda p: (EYE_ORDER.index(p.stem) if p.stem in EYE_ORDER else len(EYE_ORDER), p.stem),
        )
        for p in eye_files:
            _add(p.stem, "eye", p, cam_id=p.stem)
    elif (styled_dir / "eye_level.png").is_file():
        _add("eye_level", "eye", styled_dir / "eye_level.png", cam_id="eye_level")

    # 2. Bird's-eye, top ortho, overview
    _add("birdseye", "birdseye", styled_dir / "birdseye.png")
    _add("top_ortho", "top_ortho", styled_dir / "top_ortho.png")
    _add("overview", "overview", styled_dir / "overview.png")

    return views


def _collect_diagnostic_views(
    renders_dir: Path,
    *,
    rel_prefix: str,
    img_out_dir: Path,
    quality: int,
    max_width: int,
) -> list[dict[str, Any]]:
    views: list[dict[str, Any]] = []
    for name, kind in (("birdseye", "birdseye"), ("eye_level", "eye"), ("top_ortho", "top_ortho")):
        p = renders_dir / f"{name}.png"
        if p.is_file():
            fname = f"diag_{name}.webp"
            meta = _convert_image(p, img_out_dir / fname, quality=quality, max_width=max_width)
            views.append({"id": name, "label": human_label(name), "kind": kind, "src": f"{rel_prefix}/{fname}", **meta})
    angles_dir = renders_dir / "angles"
    if angles_dir.is_dir():
        angle_files = sorted(
            angles_dir.glob("*.png"),
            key=lambda p: (ORBIT_ORDER.index(p.stem) if p.stem in ORBIT_ORDER else len(ORBIT_ORDER), p.stem),
        )
        for p in angle_files:
            fname = f"diag_angle_{p.stem}.webp"
            meta = _convert_image(p, img_out_dir / fname, quality=quality, max_width=max_width)
            views.append(
                {
                    "id": f"angle_{p.stem}",
                    "label": human_label(p.stem),
                    "kind": "angle",
                    "src": f"{rel_prefix}/{fname}",
                    **meta,
                }
            )
    return views


def _load_style_metadata(style_names: set[str]) -> dict[str, dict[str, Any]]:
    styles: dict[str, dict[str, Any]] = {}
    known = set(list_styles())
    for name in sorted(style_names | known):
        p = STYLES_DIR / f"{name}.json"
        if not p.is_file():
            if name in style_names:
                styles[name] = {
                    "name": name,
                    "title": human_label(name),
                    "status": "custom",
                    "description": "",
                    "palette": [],
                }
            continue
        raw = json.loads(p.read_text(encoding="utf-8"))
        styles[name] = {
            "name": raw.get("name", name),
            "title": raw.get("title", human_label(name)),
            "status": raw.get("status", "starter"),
            "description": raw.get("description", ""),
            "palette": [
                {
                    "hex": sw.get("hex", "#CCCCCC"),
                    "name": sw.get("name", ""),
                    "role": sw.get("role", ""),
                    "pixel_share": sw.get("pixel_share"),
                    "note": sw.get("note", ""),
                }
                for sw in raw.get("palette", [])
            ],
        }
    return styles


def build_web(
    out_dir: Path = DEFAULT_OUT,
    *,
    variants: list[str] | None = None,
    quality: int = 86,
    max_width: int = 1920,
    clean: bool = True,
    variants_dir: Path = VARIANTS_DIR,
    derived_dir: Path = DERIVED,
) -> dict[str, Any]:
    """Generate the complete static web viewer in `out_dir` and return its manifest dict."""
    out_dir = Path(out_dir).resolve()
    if clean and out_dir.exists():
        shutil.rmtree(out_dir)
    (out_dir / "assets").mkdir(parents=True, exist_ok=True)
    (out_dir / "data").mkdir(parents=True, exist_ok=True)
    (out_dir / "images").mkdir(parents=True, exist_ok=True)

    # Copy static frontend files
    shutil.copy2(STATIC_DIR / "index.html", out_dir / "index.html")
    shutil.copy2(STATIC_DIR / "styles.css", out_dir / "assets" / "styles.css")
    shutil.copy2(STATIC_DIR / "app.js", out_dir / "assets" / "app.js")
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")

    variant_names = variants if variants else list_variants()
    discovered_styles: set[str] = set()
    variant_entries: list[dict[str, Any]] = []
    image_count = 0

    for name in variant_names:
        v_json = variants_dir / f"{name}.json"
        v_out = outputs(name, derived=derived_dir)
        geo_path = v_out.geometry
        if not v_json.is_file() or not geo_path.is_file():
            continue

        raw_variant = json.loads(v_json.read_text(encoding="utf-8"))
        raw_geo = json.loads(geo_path.read_text(encoding="utf-8"))
        compact_geo = _compact_geometry(raw_geo)

        report_path = v_out.report
        report_data = (
            parse_report_md(report_path.read_text(encoding="utf-8"))
            if report_path.is_file()
            else {
                "ok": True,
                "errors": 0,
                "warnings": 0,
                "info": 0,
                "total_area_m2": None,
                "zone_areas": {},
                "counter_length_mm": None,
                "work_triangle": None,
                "walkways": [],
                "clear_heights": [],
                "sections": [],
            }
        )

        # 2D plan PNGs
        v_img_dir = out_dir / "images" / name
        plan_images: dict[str, dict[str, Any]] = {}
        for key, src in (("plan", v_out.plan_png), ("compare", v_out.compare_png)):
            if src.is_file():
                fname = f"{key}.webp"
                meta = _convert_image(src, v_img_dir / fname, quality=quality, max_width=max_width)
                plan_images[key] = {"src": f"images/{name}/{fname}", **meta}
                image_count += 1

        # Styled renders per style
        views_dir = v_out.views_dir
        styled_map: dict[str, dict[str, Any]] = {}
        if views_dir.is_dir():
            for sdir in sorted(d for d in views_dir.iterdir() if d.is_dir() and d.name != NEUTRAL_STYLE):
                style_name = sdir.name
                s_views = _collect_styled_views(
                    sdir,
                    rel_prefix=f"images/{name}/{style_name}",
                    img_out_dir=v_img_dir / style_name,
                    cameras=compact_geo["cameras"],
                    quality=quality,
                    max_width=max_width,
                )
                if s_views:
                    discovered_styles.add(style_name)
                    styled_map[style_name] = {"views": s_views}
                    image_count += sum(1 + (1 if "mood" in v else 0) for v in s_views)

        # Diagnostic (unstyled, "neutral") renders (fallback + cut-away angles)
        neutral_dir = v_out.view_dir()
        diag_views = (
            _collect_diagnostic_views(
                neutral_dir,
                rel_prefix=f"images/{name}/diagnostic",
                img_out_dir=v_img_dir / "diagnostic",
                quality=quality,
                max_width=max_width,
            )
            if neutral_dir.is_dir()
            else []
        )
        image_count += len(diag_views)

        variant_entries.append(
            {
                "name": name,
                "short_label": short_variant_label(name),
                "title": raw_variant.get("title", name),
                "status": raw_variant.get("status", "draft"),
                "description": raw_variant.get("description", ""),
                "structural_notes": raw_variant.get("structural_notes", []),
                "assumptions_count": len(raw_variant.get("assumptions", [])),
                "report": report_data,
                "plan_images": plan_images,
                "geometry": compact_geo,
                "styles": styled_map,
                "diagnostic_views": diag_views,
            }
        )

    # Filter styles metadata to styles actually rendered (keep all known only if none rendered)
    all_style_meta = _load_style_metadata(discovered_styles)
    active_styles = (
        {k: all_style_meta[k] for k in sorted(discovered_styles) if k in all_style_meta}
        if discovered_styles
        else all_style_meta
    )
    default_style = next(iter(active_styles), None)
    default_variant = variant_entries[0]["name"] if variant_entries else None

    manifest: dict[str, Any] = {
        "schema_version": 1,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "project": {
            "title": "Tirol 104 · Ground-Floor Redesign",
            "subtitle": "Interactive layout, camera pins & styled render explorer",
            "note": (
                "Floor plans and camera positions are generated directly from model/plan.json (mm). "
                "AI mood renders illustrate material atmosphere only — never scale dimensions from mood images."
            ),
        },
        "styles": active_styles,
        "default_style": default_style,
        "default_variant": default_variant,
        "variants": variant_entries,
        "stats": {
            "variant_count": len(variant_entries),
            "style_count": len(active_styles),
            "image_count": image_count,
        },
    }

    manifest_json = json.dumps(manifest, indent=1, ensure_ascii=False)
    (out_dir / "data" / "manifest.json").write_text(manifest_json + "\n", encoding="utf-8")
    # Also emit a JS script assignment so opening index.html directly via file:// works with zero CORS issues.
    (out_dir / "data" / "manifest.js").write_text(
        f"window.__TIROL_MANIFEST__ = {manifest_json};\n",
        encoding="utf-8",
    )
    return manifest


def serve_dir(directory: Path, port: int = 8000) -> None:
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("127.0.0.1", port), handler) as httpd:
        print(f"Serving {directory} at http://127.0.0.1:{port}/  (Ctrl+C to stop)")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="tirol build-web",
        description="Build a shareable static HTML/CSS/JS web app from styled renders and variant plans.",
    )
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="Output directory (default: site/)")
    parser.add_argument("--variant", action="append", dest="variants", help="Limit to specific variant(s)")
    parser.add_argument("--quality", type=int, default=86, help="WebP quality 1-100 (default: 86)")
    parser.add_argument("--max-width", type=int, default=1920, help="Max image width in px (0 = no resize)")
    parser.add_argument("--no-clean", action="store_true", help="Do not wipe output directory before writing")
    parser.add_argument("--serve", action="store_true", help="Start a local HTTP preview server after building")
    parser.add_argument("--port", type=int, default=8000, help="Port for --serve (default: 8000)")
    args = parser.parse_args(argv)

    manifest = build_web(
        args.out,
        variants=args.variants,
        quality=args.quality,
        max_width=args.max_width,
        clean=not args.no_clean,
    )
    stats = manifest["stats"]
    total_bytes = sum(p.stat().st_size for p in args.out.resolve().rglob("*") if p.is_file())
    print(
        f"build-web: {args.out} "
        f"({stats['variant_count']} variants, {stats['style_count']} styles, "
        f"{stats['image_count']} WebP images, {total_bytes / (1024 * 1024):.1f} MB total)"
    )
    if args.serve:
        serve_dir(args.out.resolve(), port=args.port)
    return 0

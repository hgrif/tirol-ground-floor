"""Build the "Tirol 104 mood renders" gallery page (claude.ai artifact) from derived/ mood renders.

One section per option (optie_1–5): the shared views first, then the option's own views (EXTRA_VIEWS); each image can be swapped for its Blender base render
(views/tirol_main/eye/<cam>.png). Images are inlined as JPEG data: URIs, so the page is a single index.html.

    uv run python scripts/build_mood_gallery.py        # -> site_mood/index.html

Republish the index.html to the artifact (slug in docs/tools/mood_gallery.md, patch mode, keep the slug).
"""

from __future__ import annotations

import argparse
import base64
import html
import io
import json
from datetime import date
from pathlib import Path

from PIL import Image

from tirol import render_store

ROOT = Path(__file__).resolve().parents[1]
DERIVED = ROOT / "derived"
OUT = ROOT / "site_mood"
TITLE = "Tirol 104 mood renders"
STYLE = "tirol_main"
OPTS = [1, 2, 3, 4, 5]
VIEWS = [
    ("living_to_kitchen", "Living → kitchen"),
    ("living_front", "Living (front)"),
    ("backroom_to_street", "Back room → street"),
    ("dining_wide", "Dining (wide)"),
    ("dining_to_living", "Dining → living"),
]
# Views only one option has (its own `cameras` in model/variants/), shown after the shared ones.
EXTRA_VIEWS = {
    2: [("dining_print", "Dining print")],
    3: [("garden_side", "Garden side"), ("window_seat", "Window seat")],
    4: [("round_table", "Round table"), ("sofa_garden", "Sofa → garden")],
    5: [("living_lanterns", "Living, lanterns"), ("living_through_glass", "Living → dining, through the glass")],
}
WIDTH = 1200
QUALITY = 80

# Checks recorded before the .check.json sidecars existed (from the 2026-12-10 gallery); a sidecar wins.
LEGACY_CHECKS = {
    "1_living_to_kitchen": {
        "score": 7,
        "diff": "Full-height built-in storage cabinets added against the back-right wall",
    },
    "1_dining_to_living": {"score": 7, "diff": ""},
    "2_backroom_to_street": {
        "score": 7,
        "diff": "Subtle change to window mullion layout; Fitted closet or panel added to the structural recess on "
        "the far left wall",
    },
    "2_dining_to_living": {
        "score": 8,
        "diff": "Right wall is detailed with full-height integrated cabinetry panels rather than a plain wall surface",
    },
    "3_living_to_kitchen": {
        "score": 7,
        "diff": "Skylight recesses above the openings appear more pronounced; Island front panels divided into "
        "distinct cabinet doors",
    },
    "3_dining_to_living": {"score": 7, "diff": ""},
    "4_backroom_to_street": {
        "score": 7,
        "diff": "Slight variation in window frame and mullion profile at the far wall",
    },
    "4_living_to_kitchen": {
        "score": 7,
        "diff": "Lower counter/island edge is visibly extended forward in the kitchen opening behind the TV partition",
    },
    "5_backroom_to_street": {"score": 7, "diff": ""},
    "5_dining_to_living": {"score": 7, "diff": ""},
}


def option_views(o: int) -> list[tuple[str, str]]:
    return VIEWS + EXTRA_VIEWS.get(o, [])


def views_dir(o: int) -> Path:
    return DERIVED / f"optie_{o}" / "views" / STYLE


def data_uri(path: Path) -> str:
    im = Image.open(path).convert("RGB")
    if im.width > WIDTH:
        im = im.resize((WIDTH, round(im.height * WIDTH / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=QUALITY, optimize=True, progressive=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def check_entry(sidecar: Path) -> dict:
    c = json.loads(sidecar.read_text())
    parts = [d if isinstance(d, str) else d.get("what", "") for d in c.get("differences", [])]
    parts += [f"{a['what']} ({a['where']})" if a.get("where") else a["what"] for a in c.get("added", [])]
    out = {"score": c.get("score"), "diff": "; ".join(p for p in parts if p), "strict": True}
    if c.get("verdict"):
        out["verdict"] = c["verdict"]
    return out


def collect() -> tuple[dict, dict]:
    img, checks = {}, {}
    for o in OPTS:
        for v, _ in option_views(o):
            mood = views_dir(o) / "mood" / f"{v}_mood.png"
            base = views_dir(o) / "eye" / f"{v}.png"
            if not mood.exists():
                continue  # cell shows "not rendered"
            img[f"o{o}_{v}_mood"] = data_uri(mood)
            if base.exists():
                img[f"o{o}_{v}_base"] = data_uri(base)
            sidecar = mood.with_suffix(".check.json")
            key = f"{o}_{v}"
            if sidecar.exists():
                checks[key] = check_entry(sidecar)
            elif (
                key in LEGACY_CHECKS and mood.stat().st_mtime < 1796933410
            ):  # unchanged since the 2026-12-10 gallery publish
                checks[key] = LEGACY_CHECKS[key]
    return img, checks


HEAD = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<meta name="claude:search" content="Side-by-side comparison of AI photoreal mood renders for five ground-floor renovation options of a Utrecht terraced house. Five shared eye-level views per option plus extra views of its own, a toggle to swap each image for its Blender base render, and a lightbox with arrow-key navigation. Looks like a design review contact sheet.">
<style>
/* Layout idea: one section per option, five columns of shared views, its own views below; each row scrolls sideways on small screens. */
:root{
  --bg:#f3f4f2; --panel:#ffffff; --ink:#1d2421; --muted:#5d6a64; --line:#d9ded9; --accent:#1f6f5c; --accent-ink:#ffffff;
  --font-display:"Fraunces", Georgia, serif; --font-body:"IBM Plex Sans", system-ui, sans-serif;
}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){
  --bg:#141a18; --panel:#1d2522; --ink:#e8eeea; --muted:#9aa9a1; --line:#2f3b36; --accent:#5fc3a6; --accent-ink:#0e1815; color-scheme:dark;}}
:root[data-theme="dark"]{
  --bg:#141a18; --panel:#1d2522; --ink:#e8eeea; --muted:#9aa9a1; --line:#2f3b36; --accent:#5fc3a6; --accent-ink:#0e1815; color-scheme:dark;}
*{box-sizing:border-box}
html,body{margin:0}
body{background:var(--bg);color:var(--ink);font:15px/1.5 var(--font-body)}
header{display:flex;flex-wrap:wrap;gap:12px 24px;align-items:end;justify-content:space-between;padding:24px 20px 12px;max-width:1900px;margin:0 auto}
h1{font:600 28px/1.15 var(--font-display);margin:0;text-wrap:balance}
header p{margin:4px 0 0;color:var(--muted)}
header p.updated{font-size:13px}
.seg{display:inline-flex;border:1px solid var(--line);border-radius:8px;overflow:hidden;background:var(--panel)}
.seg button{font:inherit;border:0;background:transparent;color:var(--ink);padding:8px 14px;cursor:pointer}
.seg button[aria-pressed="true"]{background:var(--accent);color:var(--accent-ink)}
button:focus-visible,.cell:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
main{max-width:1900px;margin:0 auto;padding:0 20px 40px;display:flex;flex-direction:column;gap:28px}
h2{font:600 19px/1.2 var(--font-display);margin:0 0 8px}
.row{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:10px}
.cell{margin:0;background:var(--panel);border:1px solid var(--line);border-radius:8px;overflow:hidden;cursor:zoom-in;padding:0;text-align:left;font:inherit;color:inherit;display:block}
.cell img{display:block;width:100%;aspect-ratio:3/2;object-fit:cover;background:var(--line)}
.cell.empty{cursor:default}
.cell.empty .ph{aspect-ratio:3/2;display:flex;align-items:center;justify-content:center;color:var(--muted);font-size:13px;background:repeating-linear-gradient(45deg,transparent 0 10px,var(--line) 10px 11px)}
.cap{display:flex;flex-wrap:wrap;gap:4px 8px;justify-content:space-between;align-items:center;padding:6px 10px;font-size:13px}
.cap b{font-weight:600}
.badge{font-size:11px;padding:1px 7px;border-radius:99px;border:1px solid var(--accent);color:var(--accent);white-space:nowrap}
.badge.warn{border-color:#b7791f;color:#b7791f}
.badge.new{border-color:var(--muted);color:var(--muted)}
@media (max-width:1300px){
  .scroller{overflow-x:auto;padding-bottom:8px}
  .row{grid-auto-flow:column;grid-template-columns:none;grid-auto-columns:min(70vw,320px)}
}
#lb{position:fixed;inset:0;background:rgba(8,12,10,.94);display:none;flex-direction:column;z-index:10;color:#eef3f0}
#lb.open{display:flex}
.lbtop{display:flex;flex-wrap:wrap;gap:8px 16px;align-items:center;justify-content:space-between;padding:10px 16px}
.lbtop .t{font-weight:600}
.lbtop small{color:#a9b7b0;display:block;font-weight:400;max-width:70ch}
.lbtop .seg{background:#1d2522;border-color:#3a4842}
.lbtop .seg button{color:#eef3f0}
.lbtop .seg button[aria-pressed="true"]{background:#5fc3a6;color:#0e1815}
.lbtools{display:flex;gap:8px;align-items:center}
.lbtools>button{font:inherit;border:1px solid #3a4842;background:#1d2522;color:#eef3f0;border-radius:8px;padding:7px 12px;cursor:pointer}
.lbbody{flex:1;min-height:0;display:flex;align-items:center;justify-content:center;gap:8px;padding:0 8px 12px}
.lbbody img{max-width:100%;max-height:100%;object-fit:contain;min-width:0;flex:1 1 auto;min-height:0;height:100%}
.nav{flex:none;font-size:28px;line-height:1;width:44px;height:64px;border:1px solid #3a4842;background:#1d2522;color:#eef3f0;border-radius:8px;cursor:pointer}
@media (max-width:600px){.nav{width:34px}}
</style>
</head>
<body>
<header>
  <div>
    <h1>__TITLE__</h1>
    <p>Five ground-floor options, five shared eye-level views each, followed by views only that option has. Click an image to enlarge it; ← → step through the option's views, ↑ ↓ switch option.</p>
    <p class="updated">__UPDATED__</p>
  </div>
  <div class="seg" role="group" aria-label="Image source">
    <button id="t-mood" type="button" aria-pressed="true">Mood</button>
    <button id="t-base" type="button" aria-pressed="false">Blender render</button>
  </div>
</header>
<main id="grid"></main>

<div id="lb" role="dialog" aria-modal="true" aria-label="Enlarged image">
  <div class="lbtop">
    <div class="t" id="lbtitle"></div>
    <div class="lbtools">
      <div class="seg" role="group" aria-label="Image source">
        <button id="l-mood" type="button" aria-pressed="true">Mood</button>
        <button id="l-base" type="button" aria-pressed="false">Blender render</button>
      </div>
      <button id="lbclose" type="button">Close</button>
    </div>
  </div>
  <div class="lbbody">
    <button class="nav" id="prev" type="button" aria-label="Previous view">&#8249;</button>
    <img id="lbimg" alt="">
    <button class="nav" id="next" type="button" aria-label="Next view">&#8250;</button>
  </div>
</div>

<script>
"""

SCRIPT = r"""
let mode="mood", lb=null; // lb={v,o}
const esc=s=>String(s).replace(/[&<>"']/g,m=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[m]));
const badge=c=>c.verdict==="fail"?`strict check: minor additions`:c.strict?`strict check: pass ${c.score}/10`:`structure checked: pass ${c.score}/10`;
const has=(o,v)=>!!IMG[`o${o}_${v}_mood`];
const src=(o,v,m)=>IMG[`o${o}_${v}_${m}`]||IMG[`o${o}_${v}_mood`];
const grid=document.getElementById("grid");
OPTS.forEach(o=>{
  const sec=document.createElement("section");
  let h=`<h2>optie_${esc(o)}</h2><div class="scroller"><div class="row">`;
  VIEWS[o].forEach(([v,name],vi)=>{
    const safeName=esc(name);
    if(!has(o,v)){h+=`<div class="cell empty"><div class="ph">not rendered</div><div class="cap"><b>${safeName}</b></div></div>`;return;}
    const c=CHECKS[o+"_"+v];
    const b=c?`<span class="badge${c.verdict==="fail"?" warn":""}">${esc(badge(c))}</span>`:`<span class="badge new">not checked</span>`;
    h+=`<button class="cell" type="button" data-v="${esc(vi)}" data-o="${esc(o)}"><img loading="lazy" alt="optie_${esc(o)}, ${safeName}" src="${esc(src(o,v,mode))}"><div class="cap"><b>${safeName}</b>${b}</div></button>`;
  });
  sec.innerHTML=h+"</div></div>";grid.appendChild(sec);
});
function press(ids,on){ids.forEach(([id,m])=>document.getElementById(id).setAttribute("aria-pressed",String(m===on)))}
function setMode(m){
  mode=m;
  press([["t-mood","mood"],["t-base","base"],["l-mood","mood"],["l-base","base"]],m);
  document.querySelectorAll("button.cell").forEach(c=>{c.querySelector("img").src=src(c.dataset.o,VIEWS[c.dataset.o][c.dataset.v][0],m)});
  if(lb)showLb();
}
function showLb(){
  const [v,name]=VIEWS[lb.o][lb.v];
  const c=CHECKS[lb.o+"_"+v];
  const t=document.getElementById("lbtitle");
  t.textContent=`optie_${lb.o} · ${name} · ${mode==="mood"?"Mood":"Blender render"}`;
  if(c&&mode==="mood"){const s=document.createElement("small");s.textContent=badge(c)+(c.diff?`. ${c.verdict==="fail"?"Added":"Noted difference"}: ${c.diff}.`:"");t.appendChild(s);}
  const im=document.getElementById("lbimg");im.src=src(lb.o,v,mode);im.alt=`${name}, optie_${lb.o}`;
}
function open_(vi,o){lb={v:+vi,o:+o};document.getElementById("lb").classList.add("open");showLb();document.getElementById("lbclose").focus();}
function close_(){lb=null;document.getElementById("lb").classList.remove("open");}
// step to the next/previous view (or option) that has a render
function step(d){if(!lb)return;const V=VIEWS[lb.o],n=V.length;for(let i=0;i<n;i++){lb.v=(lb.v+d+n)%n;if(has(lb.o,V[lb.v][0]))break;}showLb();}
// same view in the next option; for a view only this option has, the next option's first render
function stepOpt(d){
  if(!lb)return;
  const n=OPTS.length,id=VIEWS[lb.o][lb.v][0];
  const shared=OPTS.some(o=>o!==lb.o&&VIEWS[o].some(([v])=>v===id));
  for(let i=0;i<n;i++){
    lb.o=((lb.o-1+d+n)%n)+1;
    const k=VIEWS[lb.o].findIndex(([v])=>(!shared||v===id)&&has(lb.o,v));
    if(k>=0){lb.v=k;break;}
  }
  showLb();
}
grid.addEventListener("click",e=>{const c=e.target.closest("button.cell");if(c)open_(c.dataset.v,c.dataset.o)});
document.getElementById("t-mood").onclick=()=>setMode("mood");
document.getElementById("t-base").onclick=()=>setMode("base");
document.getElementById("l-mood").onclick=()=>setMode("mood");
document.getElementById("l-base").onclick=()=>setMode("base");
document.getElementById("prev").onclick=()=>step(-1);
document.getElementById("next").onclick=()=>step(1);
document.getElementById("lbclose").onclick=close_;
document.addEventListener("keydown",e=>{
  if(!lb)return;
  if(e.key==="Escape")close_();
  else if(e.key==="ArrowLeft")step(-1);
  else if(e.key==="ArrowRight")step(1);
  else if(e.key==="ArrowUp"){e.preventDefault();stepOpt(-1);}
  else if(e.key==="ArrowDown"){e.preventDefault();stepOpt(1);}
  else if(e.key==="m"||e.key==="b"||e.key===" "){e.preventDefault();setMode(mode==="mood"?"base":"mood");}
});
</script>
</body>
</html>
"""


def _js_json(obj: object, *, ensure_ascii: bool = True) -> str:
    """Serialize JSON safely for inline embedding inside an HTML <script> block."""
    return (
        json.dumps(obj, ensure_ascii=ensure_ascii)
        .replace("</", "<\\/")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def render_page(title: str, img: dict, checks: dict) -> str:
    js = (
        f"const OPTS={_js_json(OPTS)};\n"
        f"const VIEWS={_js_json({o: option_views(o) for o in OPTS}, ensure_ascii=False)};\n"
        f"const CHECKS={_js_json(checks, ensure_ascii=False)};\n"
        f"const IMG={_js_json(img)};"
    )
    updated = f"Updated {date.today():%-d %B %Y}"  # build date (local)
    return HEAD.replace("__TITLE__", html.escape(title)).replace("__UPDATED__", updated) + js + SCRIPT


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--title", default=TITLE, help="page title and heading")
    ap.add_argument("--out", type=Path, default=OUT, help="output folder (default: site_mood/)")
    args = ap.parse_args()
    out = args.out.resolve() / "index.html"
    render_store.sync_quietly([f"optie_{o}" for o in OPTS])  # newest base renders from the shared store
    img, checks = collect()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_page(args.title, img, checks), encoding="utf-8")
    n_mood = sum(k.endswith("_mood") for k in img)
    print(f"{out}: {n_mood} mood images, {out.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()

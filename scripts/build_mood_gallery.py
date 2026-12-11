"""Build the "Tirol 104 mood renders" gallery page (claude.ai artifact) from derived/ mood renders.

One row per option (optie_1–5), one column per view; each image can be swapped for its Blender base render
(views/tirol_main/eye/<cam>.png). Images are inlined as JPEG data: URIs, so the page is a single index.html.

    uv run python scripts/build_mood_gallery.py        # -> site_mood/index.html

Republish site_mood/index.html to the artifact (slug in docs/tools/mood_gallery.md, patch mode, keep the slug).
"""

from __future__ import annotations

import base64
import io
import json
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DERIVED = ROOT / "derived"
OUT = ROOT / "site_mood" / "index.html"
STYLE = "tirol_main"
OPTS = [1, 2, 3, 4, 5]
VIEWS = [
    ("living_to_kitchen", "Living → kitchen"),
    ("living_front", "Living (front)"),
    ("backroom_to_street", "Back room → street"),
    ("dining_wide", "Dining (wide)"),
    ("dining_to_living", "Dining → living"),
]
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
        for v, _ in VIEWS:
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
<title>Tirol 104 mood renders</title>
<meta name="claude:search" content="Side-by-side comparison of AI photoreal mood renders for five ground-floor renovation options of a Utrecht terraced house. Five eye-level views per option, a toggle to swap each image for its Blender base render, and a lightbox with arrow-key navigation. Looks like a design review contact sheet.">
<style>
/* Layout idea: one row per option, one column per view; each row scrolls sideways on small screens. */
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
  .row{grid-template-columns:repeat(5,min(70vw,320px))}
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
    <h1>Tirol 104 mood renders</h1>
    <p>Five ground-floor options, five eye-level views each (blank where not rendered yet). Click an image to enlarge it; ← → step through the option's views, ↑ ↓ switch option.</p>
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
const badge=c=>c.verdict==="fail"?`strict check: minor additions`:c.strict?`strict check: pass ${c.score}/10`:`structure checked: pass ${c.score}/10`;
const has=(o,v)=>!!IMG[`o${o}_${v}_mood`];
const src=(o,v,m)=>IMG[`o${o}_${v}_${m}`]||IMG[`o${o}_${v}_mood`];
const grid=document.getElementById("grid");
OPTS.forEach(o=>{
  const sec=document.createElement("section");
  let h=`<h2>optie_${o}</h2><div class="scroller"><div class="row">`;
  VIEWS.forEach(([v,name],vi)=>{
    if(!has(o,v)){h+=`<div class="cell empty"><div class="ph">not rendered</div><div class="cap"><b>${name}</b></div></div>`;return;}
    const c=CHECKS[o+"_"+v];
    const b=c?`<span class="badge${c.verdict==="fail"?" warn":""}">${badge(c)}</span>`:`<span class="badge new">not checked</span>`;
    h+=`<button class="cell" type="button" data-v="${vi}" data-o="${o}"><img loading="lazy" alt="optie_${o}, ${name}" src="${src(o,v,mode)}"><div class="cap"><b>${name}</b>${b}</div></button>`;
  });
  sec.innerHTML=h+"</div></div>";grid.appendChild(sec);
});
function press(ids,on){ids.forEach(([id,m])=>document.getElementById(id).setAttribute("aria-pressed",String(m===on)))}
function setMode(m){
  mode=m;
  press([["t-mood","mood"],["t-base","base"],["l-mood","mood"],["l-base","base"]],m);
  document.querySelectorAll("button.cell").forEach(c=>{c.querySelector("img").src=src(c.dataset.o,VIEWS[c.dataset.v][0],m)});
  if(lb)showLb();
}
function showLb(){
  const [v,name]=[VIEWS[lb.v][0],VIEWS[lb.v][1]];
  const c=CHECKS[lb.o+"_"+v];
  const t=document.getElementById("lbtitle");
  t.textContent=`optie_${lb.o} · ${name} · ${mode==="mood"?"Mood":"Blender render"}`;
  if(c&&mode==="mood"){const s=document.createElement("small");s.textContent=badge(c)+(c.diff?`. ${c.verdict==="fail"?"Added":"Noted difference"}: ${c.diff}.`:"");t.appendChild(s);}
  const im=document.getElementById("lbimg");im.src=src(lb.o,v,mode);im.alt=`${name}, optie_${lb.o}`;
}
function open_(vi,o){lb={v:+vi,o:+o};document.getElementById("lb").classList.add("open");showLb();document.getElementById("lbclose").focus();}
function close_(){lb=null;document.getElementById("lb").classList.remove("open");}
// step to the next/previous view (or option) that has a render
function step(d){if(!lb)return;for(let i=0;i<VIEWS.length;i++){lb.v=(lb.v+d+VIEWS.length)%VIEWS.length;if(has(lb.o,VIEWS[lb.v][0]))break;}showLb();}
function stepOpt(d){if(!lb)return;const n=OPTS.length;for(let i=0;i<n;i++){lb.o=((lb.o-1+d+n)%n)+1;if(has(lb.o,VIEWS[lb.v][0]))break;}showLb();}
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


def main() -> None:
    img, checks = collect()
    js = (
        f"const OPTS={json.dumps(OPTS)};\n"
        f"const VIEWS={json.dumps([list(v) for v in VIEWS], ensure_ascii=False)};\n"
        f"const CHECKS={json.dumps(checks, ensure_ascii=False)};\n"
        f"const IMG={json.dumps(img)};"
    )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(HEAD + js + SCRIPT)
    n_mood = sum(k.endswith("_mood") for k in img)
    print(f"{OUT.relative_to(ROOT)}: {n_mood} mood images, {OUT.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()

// Paste into the devtools / javascript tool of a LOCAL Pascal editor tab (http://pascal.localhost:<port>/scene/tirol-optie-2),
// with `python3 receiver.py <outdir>` running (saves POSTed canvas PNGs on 127.0.0.1:8765).
// Viewport 1440x960 (aspect 1.5 = the Blender eye renders). Turn "Follow Pascal" OFF first, or another MCP session can
// switch the tab to its own project mid-run.
// Camera: plan mm (x, y, z-up) -> Pascal m [x, z, -y]; Blender lens (36 mm sensor, horizontal fit) -> vertical fov.

const pv = document.querySelector('button[aria-label="Preview"]');
if (pv) { pv.click(); await new Promise((r) => setTimeout(r, 3000)); }

// Find the react-three-fiber state (camera + camera-controls) by walking the React DOM fiber tree.
const anyEl = document.querySelector('button');
const fk = Object.keys(anyEl).find((k) => k.startsWith('__reactFiber'));
let f = anyEl[fk]; while (f.return) f = f.return;
let found = null; const stack = [f]; const seen = new WeakSet();
while (stack.length && !found) {
  const n = stack.pop(); let s = n.memoizedState, i = 0;
  while (s && typeof s === 'object' && i < 60) {
    const v = s.memoizedState;
    if (v && typeof v === 'object' && !seen.has(v)) {
      seen.add(v);
      if (v.current && v.current.camera && v.current.get && v.current.controls !== undefined) { found = v.current; break; }
    }
    s = s.next; i++;
  }
  if (n.sibling) stack.push(n.sibling); if (n.child) stack.push(n.child);
}
window.__r3f = found;

window.__setCam = (pos, tgt, vfov) => {
  const s = window.__r3f.get(); s.camera.fov = vfov; s.camera.updateProjectionMatrix();
  s.controls.setLookAt(pos[0], pos[1], pos[2], tgt[0], tgt[1], tgt[2], false); s.invalidate && s.invalidate();
};
window.__hideUI = (on) => {
  let st = document.getElementById('__cap_style');
  if (!st) { st = document.createElement('style'); st.id = '__cap_style'; document.head.appendChild(st); }
  st.textContent = on ? 'body *{visibility:hidden !important} body *:not(canvas){background:transparent !important;backdrop-filter:none !important;box-shadow:none !important;border-color:transparent !important} canvas{visibility:visible !important}' : '';
};
window.__shot = (loc, tgt, lens) => {
  const c = document.querySelector('canvas'); const asp = c.clientWidth / c.clientHeight;
  const hf = 2 * Math.atan(18 / lens); const vf = (asp >= 1 ? 2 * Math.atan(Math.tan(hf / 2) / asp) : hf) * 180 / Math.PI;
  const P = (v) => [v[0] / 1000, v[2] / 1000, -v[1] / 1000];
  window.__setCam(P(loc), P(tgt), vf);
};
window.__capture = async (name, waitMs = 2000) => {
  await new Promise((r) => setTimeout(r, waitMs));
  if (!location.pathname.includes('tirol-optie-2')) return 'WRONG PROJECT ' + location.pathname;
  const c = document.querySelector('canvas');
  const url = await new Promise((res) => requestAnimationFrame(() => requestAnimationFrame(() => res(c.toDataURL('image/png')))));
  return (await fetch('http://127.0.0.1:8765/' + name, { method: 'POST', body: url })).text();
};
// optie_2.json "cameras" + build_model.py DEFAULT_NAMED_CAMERAS (dining_to_shed) + variant "camera" (eye_level)
window.__CAMS = {
  kitchen_to_dining: [[1400, 9800, 1550], [-2100, 12100, 1000], 21],
  living_to_kitchen: [[800, 4600, 1550], [2800, 9600, 1100], 20],
  dining_to_shed: [[-200, 10150, 1550], [6160, 9700, 1050], 34],
  eye_level: [[1300, 2600, 1600], [4300, 9800, 1150], 18],
};
// Blender bird's-eye: (cx-8, miny-8, 14) m -> (cx, cy-0.3, 0), lens 38, from the optie_2 footprint bounds
window.__CAMS_BIRD = [[-6955, -8250, 14000], [1045, 6926, 0], 38];
window.__shootAll = async (suffix) => {
  const out = [];
  for (const [n, [l, t, lens]] of Object.entries(window.__CAMS)) { window.__shot(l, t, lens); out.push(n + ':' + await window.__capture(n + '_' + suffix)); }
  return out;
};
// usage: __hideUI(true); await __shootAll('midday_clear'); __shot(...__CAMS_BIRD); await __capture('birdseye_midday_fair', 2500)

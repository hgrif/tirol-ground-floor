// Camera capture helpers for the LOCAL Pascal editor (tirol pascal <v> --shots; src/tirol/pascal_shots.py).
// Evaluated by Playwright in the editor page as one expression; it installs window.__tirolShots and returns its
// method names. Reaches into Pascal internals (React fiber tree -> react-three-fiber state -> camera +
// camera-controls), so it is pinned to the CLI version in pascal_live.CLI_VERSION.
// Origin: docs/research/pascal_vs_blender/scripts/capture_helpers.js (the manual capture of 2026-12-07).
(() => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  // Walk the React fiber tree from any DOM node up to the root, then depth-first through every hook state, looking for
  // the r3f store ref: {current: {camera, get, controls, ...}}.
  const findR3F = () => {
    const anyEl = document.querySelector('button') || document.querySelector('canvas');
    if (!anyEl) return null;
    const fk = Object.keys(anyEl).find((k) => k.startsWith('__reactFiber'));
    if (!fk) return null;
    let f = anyEl[fk];
    while (f.return) f = f.return;
    const stack = [f];
    const seen = new WeakSet();
    while (stack.length) {
      const n = stack.pop();
      let s = n.memoizedState;
      let i = 0;
      while (s && typeof s === 'object' && i < 60) {
        const v = s.memoizedState;
        if (v && typeof v === 'object' && !seen.has(v)) {
          seen.add(v);
          if (v.current && v.current.camera && v.current.get && v.current.controls !== undefined) return v.current;
        }
        s = s.next;
        i++;
      }
      if (n.sibling) stack.push(n.sibling);
      if (n.child) stack.push(n.child);
    }
    return null;
  };

  const canvas = () => document.querySelector('canvas');

  window.__tirolShots = {
    // Preview mode (no panels), "Follow Pascal" off (another MCP session could switch this tab to its own project),
    // then find the r3f state. Returns a status object; Python turns a failure into a clear error.
    async init() {
      const follow = document.querySelector('button[aria-label="Follow Pascal: On"]');
      if (follow) {
        follow.click();
        await sleep(300);
      }
      const pv = document.querySelector('button[aria-label="Preview"]');
      if (pv) {
        pv.click();
        await sleep(2500);
      }
      // Preview remounts the canvas: poll until the r3f state with camera-controls is there (up to ~15 s).
      let ok = false;
      let tries = 0;
      for (; tries < 30 && !ok; tries++) {
        if (tries) await sleep(500);
        window.__tirolR3F = findR3F();
        const st = window.__tirolR3F && window.__tirolR3F.get ? window.__tirolR3F.get() : null;
        ok = !!(st && st.camera && st.controls && typeof st.controls.setLookAt === 'function');
      }
      return { ok, tries, preview: !!pv, followWasOn: !!follow, hasCanvas: !!canvas(), path: location.pathname };
    },
    canvasSize() {
      const c = canvas();
      return c ? [c.clientWidth, c.clientHeight] : null;
    },
    // Hide every overlay but the canvas (CSS only; reversible).
    hideUI(on) {
      let st = document.getElementById('__tirol_cap_style');
      if (!st) {
        st = document.createElement('style');
        st.id = '__tirol_cap_style';
        document.head.appendChild(st);
      }
      st.textContent = on
        ? 'body *{visibility:hidden !important} body *:not(canvas){background:transparent !important;' +
          'backdrop-filter:none !important;box-shadow:none !important;border-color:transparent !important} ' +
          'canvas{visibility:visible !important}'
        : '';
    },
    // pos / tgt in Pascal metres [x, up, -y]; vfov in degrees (vertical).
    setCam(pos, tgt, vfov) {
      const s = window.__tirolR3F.get();
      s.camera.fov = vfov;
      s.camera.updateProjectionMatrix();
      s.controls.setLookAt(pos[0], pos[1], pos[2], tgt[0], tgt[1], tgt[2], false);
      if (s.invalidate) s.invalidate();
      return true;
    },
    // Pascal's cut-away wall mode lowers a wall (wall mesh `userData.wallHidden`, re-evaluated as the camera moves)
    // but leaves the items hung on it (pictures, a wall TV: item groups below the wall mesh) at full height, so
    // they float, usually seen from behind. Hide those (on) / show them again (off). Returns how many are hidden.
    // Catalogue models (the pictures) are also drawn through shared `item-batch` meshes (three.js BatchedMesh), so
    // hiding the item group is not enough: the batch instances whose world matrix equals one of the hidden item's
    // meshes are hidden too (setVisibleAt), and shown again on the next call.
    hideCutWallItems(on) {
      const sc = window.__tirolR3F.get().scene;
      for (const o of window.__tirolHiddenItems || []) o.visible = true;
      for (const [b, i] of window.__tirolHiddenInstances || []) b.setVisibleAt(i, true);
      window.__tirolHiddenItems = [];
      window.__tirolHiddenInstances = [];
      if (!on) return 0;
      const meshes = [];
      sc.traverse((w) => {
        if (!(w.userData && w.userData.wallHidden === true)) return;
        w.traverse((c) => {
          if (c !== w && c.visible && c.userData && c.userData.itemModelSettled !== undefined) {
            c.updateWorldMatrix(true, true);
            c.traverse((m) => m.isMesh && meshes.push(m.matrixWorld.elements));
            c.visible = false;
            window.__tirolHiddenItems.push(c);
          }
        });
      });
      if (meshes.length) {
        sc.traverse((b) => {
          if (!b.isBatchedMesh) return;
          const mat = b.matrixWorld.clone();
          const tmp = mat.clone();
          for (let i = 0; i < b.maxInstanceCount; i++) {
            try {
              if (!b.getVisibleAt(i)) continue;
              b.getMatrixAt(i, tmp);
            } catch (e) {
              continue; // deleted / unused instance id
            }
            const e = tmp.premultiply(mat).elements;
            if (meshes.some((m) => m.every((v, k) => Math.abs(v - e[k]) < 1e-3))) {
              b.setVisibleAt(i, false);
              window.__tirolHiddenInstances.push([b, i]);
            }
          }
        });
      }
      return window.__tirolHiddenItems.length;
    },
    // Wait for the frame to settle, then read the canvas as a PNG data URL (two rAFs so the latest frame is drawn).
    // hideCut: hide the items on cut-away walls first (after the wait, once Pascal has decided which walls it cuts).
    async capture(waitMs, hideCut = false) {
      await sleep(waitMs);
      window.__tirolShots.lastHidden = window.__tirolShots.hideCutWallItems(hideCut);
      window.__tirolShots.lastHiddenInstances = (window.__tirolHiddenInstances || []).length;
      const st = window.__tirolR3F.get();
      if (st.invalidate) st.invalidate(); // the editor renders on demand: draw a frame without the hidden items
      await sleep(150);
      const c = canvas();
      return await new Promise((res) =>
        requestAnimationFrame(() => requestAnimationFrame(() => res(c.toDataURL('image/png')))),
      );
    },
  };
  return Object.keys(window.__tirolShots);
})()

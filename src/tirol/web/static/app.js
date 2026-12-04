/* Tirol 104 Ground-Floor Redesign — Static Client-Side Viewer */
(function () {
  "use strict";

  const ZONE_FILLS = {
    living: "#f4efe4",
    kitchen: "#e6ece1",
    kitchen_dining: "#e9eee5",
    dining: "#f3ecd8",
    hall: "#eceae6",
    storage: "#e7e4de",
    wc: "#e4ebf0",
    stair: "#e8e3da",
    study: "#eee8f0",
    technical: "#e2e2e0",
    other: "#f0ede7",
  };

  const state = {
    manifest: null,
    mode: "explore", // explore | compare | notes
    variantName: null,
    styleName: null,
    viewSource: "styled", // styled | diag
    viewId: null,
    moodMode: "slider", // slider | styled | mood | side
    planMode: "svg", // svg | plan | compare
    showFurniture: true,
    showRemoved: true,
    showCameras: true,
    compareLayout: "slider", // slider | side | grid
    compareViewKey: "birdseye",
    compareLeft: null,
    compareRight: null,
    findingsFilter: "warnings", // warnings | all
  };

  const $ = (id) => document.getElementById(id);

  async function loadManifest() {
    if (window.__TIROL_MANIFEST__) return window.__TIROL_MANIFEST__;
    const res = await fetch("data/manifest.json");
    if (!res.ok) throw new Error(`Failed to load manifest.json (${res.status})`);
    return res.json();
  }

  function getVariant(name) {
    return state.manifest.variants.find((v) => v.name === name) || state.manifest.variants[0] || null;
  }

  function getActiveStyleViews(variant) {
    if (!variant) return [];
    const s = state.styleName && variant.styles[state.styleName];
    if (s && s.views && s.views.length) return s.views;
    const firstKey = Object.keys(variant.styles || {})[0];
    if (firstKey && variant.styles[firstKey].views) return variant.styles[firstKey].views;
    return variant.diagnostic_views || [];
  }

  function getActiveView(variant) {
    if (!variant) return null;
    if (state.viewSource === "diag") {
      const d = (variant.diagnostic_views || []).find((v) => v.id === state.viewId);
      if (d) return d;
    }
    const views = getActiveStyleViews(variant);
    return views.find((v) => v.id === state.viewId) || views[0] || null;
  }

  function parseHash() {
    const raw = (location.hash || "").replace(/^#/, "");
    const params = new URLSearchParams(raw);
    const mode = params.get("mode");
    if (mode && ["explore", "compare", "notes"].includes(mode)) state.mode = mode;
    if (params.get("v")) state.variantName = params.get("v");
    if (params.get("style")) state.styleName = params.get("style");
    if (params.get("view")) state.viewId = params.get("view");
    if (params.get("mood") && ["slider", "styled", "mood", "side"].includes(params.get("mood"))) {
      state.moodMode = params.get("mood");
    }
    if (params.get("cl")) state.compareLeft = params.get("cl");
    if (params.get("cr")) state.compareRight = params.get("cr");
    if (params.get("cv")) state.compareViewKey = params.get("cv");
  }

  function syncHash() {
    const params = new URLSearchParams();
    params.set("mode", state.mode);
    if (state.variantName) params.set("v", state.variantName);
    if (state.styleName) params.set("style", state.styleName);
    if (state.mode === "explore" && state.viewId) params.set("view", state.viewId);
    if (state.mode === "compare") {
      if (state.compareViewKey) params.set("cv", state.compareViewKey);
      if (state.compareLeft) params.set("cl", state.compareLeft);
      if (state.compareRight) params.set("cr", state.compareRight);
    }
    const next = "#" + params.toString();
    if (location.hash !== next) history.replaceState(null, "", next);
  }

  function showToast(msg) {
    const el = $("toast");
    el.textContent = msg;
    el.hidden = false;
    clearTimeout(el._t);
    el._t = setTimeout(() => {
      el.hidden = true;
    }, 2200);
  }

  function openLightbox(src, caption) {
    $("lightbox-img").src = src;
    $("lightbox-img").alt = caption || "";
    $("lightbox-caption").textContent = caption || "";
    $("lightbox").hidden = false;
  }

  function closeLightbox() {
    $("lightbox").hidden = true;
    $("lightbox-img").src = "";
  }

  function el(tag, attrs, children) {
    const node = document.createElement(tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (k === "class") node.className = v;
        else if (k === "text") node.textContent = v;
        else if (k.startsWith("on") && typeof v === "function") node.addEventListener(k.slice(2), v);
        else if (v !== undefined && v !== null && v !== false) node.setAttribute(k, String(v));
      }
    }
    if (children) {
      for (const ch of Array.isArray(children) ? children : [children]) {
        if (ch !== null && ch !== undefined && ch !== false) {
          node.append(typeof ch === "string" ? document.createTextNode(ch) : ch);
        }
      }
    }
    return node;
  }

  function svgEl(tag, attrs) {
    const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v !== undefined && v !== null) node.setAttribute(k, String(v));
      }
    }
    return node;
  }

  /* -------- Reusable Wipe Slider Component -------- */
  function buildWipeSlider(leftImg, rightImg, leftLabel, rightLabel, aspectRatio) {
    const wrap = el("div", { class: "wipe-wrap" });
    if (aspectRatio) wrap.style.aspectRatio = String(aspectRatio);

    const baseImg = el("img", { class: "wipe-img", src: rightImg, alt: rightLabel, draggable: "false" });
    const topImg = el("img", { class: "wipe-img", src: leftImg, alt: leftLabel, draggable: "false" });
    const topClip = el("div", { class: "wipe-top-clip" }, topImg);
    const divider = el("div", { class: "wipe-divider" });
    const handle = el("div", { class: "wipe-handle", text: "↔" });
    const badgeL = el("span", { class: "stage-badge", text: leftLabel });
    const badgeR = el("span", { class: "stage-badge stage-badge-right", text: rightLabel });
    const range = el("input", {
      class: "wipe-range",
      type: "range",
      min: "0",
      max: "100",
      value: "50",
      "aria-label": `Compare ${leftLabel} and ${rightLabel}`,
    });

    const update = (pct) => {
      const clamped = Math.max(0, Math.min(100, pct));
      topClip.style.clipPath = `inset(0 ${100 - clamped}% 0 0)`;
      divider.style.left = `${clamped}%`;
      handle.style.left = `${clamped}%`;
      range.value = String(Math.round(clamped));
    };

    range.addEventListener("input", () => update(Number(range.value)));

    const setFromClientX = (clientX) => {
      const rect = wrap.getBoundingClientRect();
      if (rect.width <= 0) return;
      update(((clientX - rect.left) / rect.width) * 100);
    };
    wrap.addEventListener("pointerdown", (e) => {
      wrap.setPointerCapture(e.pointerId);
      setFromClientX(e.clientX);
    });
    wrap.addEventListener("pointermove", (e) => {
      if (wrap.hasPointerCapture(e.pointerId)) setFromClientX(e.clientX);
    });
    wrap.addEventListener("pointerup", (e) => {
      if (wrap.hasPointerCapture(e.pointerId)) wrap.releasePointerCapture(e.pointerId);
    });

    wrap.append(baseImg, topClip, divider, handle, badgeL, badgeR, range);
    return wrap;
  }

  /* -------- Header, Palette, Variant Bar -------- */
  function renderHeader() {
    const { project, styles } = state.manifest;
    $("project-title").textContent = project.title;
    $("project-subtitle").textContent = project.subtitle;
    $("project-note").textContent = project.note;
    $("build-meta").textContent = `${state.manifest.stats.variant_count} options · ${state.manifest.stats.image_count} WebP renders`;

    document.querySelectorAll(".mode-btn").forEach((btn) => {
      btn.classList.toggle("is-active", btn.dataset.mode === state.mode);
    });

    const styleKeys = Object.keys(styles || {});
    const pickerWrap = $("style-picker-wrap");
    const select = $("style-select");
    if (styleKeys.length > 1) {
      pickerWrap.hidden = false;
      select.replaceChildren(
        ...styleKeys.map((k) => el("option", { value: k, text: styles[k].title || k }))
      );
      select.value = state.styleName || styleKeys[0];
    } else {
      pickerWrap.hidden = true;
    }

    const activeStyle = styles[state.styleName] || styles[styleKeys[0]];
    const dots = $("palette-dots");
    dots.replaceChildren();
    if (activeStyle && activeStyle.palette) {
      activeStyle.palette.slice(0, 5).forEach((sw) => {
        const dot = document.createElement("span");
        dot.style.background = sw.hex;
        dots.append(dot);
      });
      $("palette-title").textContent = activeStyle.title || activeStyle.name;
      $("palette-desc").textContent = activeStyle.description || "";
      $("palette-swatches").replaceChildren(
        ...activeStyle.palette.map((sw) => {
          const chip = el("div", { class: "swatch-chip" }, el("span", { class: "swatch-hex", text: sw.hex }));
          chip.style.background = sw.hex;
          const share = sw.pixel_share ? ` · ${Math.round(sw.pixel_share * 100)}%` : "";
          return el("div", { class: "swatch-card" }, [
            chip,
            el("div", { class: "swatch-meta" }, [
              el("p", { class: "swatch-name", text: `${sw.name}${share}` }),
              el("p", { class: "swatch-note", text: sw.note || sw.role || "" }),
            ]),
          ]);
        })
      );
    }
  }

  function renderVariantBar() {
    const bar = $("variant-bar");
    bar.hidden = state.mode === "compare";
    bar.replaceChildren(
      ...state.manifest.variants.map((v, idx) => {
        const area = v.report && v.report.total_area_m2 ? `${v.report.total_area_m2.toFixed(1)} m²` : "";
        const btn = el(
          "button",
          {
            type: "button",
            class: `variant-tab${v.name === state.variantName ? " is-active" : ""}`,
            role: "tab",
            "aria-selected": v.name === state.variantName ? "true" : "false",
            onclick: () => selectVariant(v.name),
          },
          [
            el("span", { class: "vt-name", text: `${idx + 1}. ${v.short_label}` }),
            area && el("span", { class: "vt-meta", text: area }),
          ]
        );
        return btn;
      })
    );
  }

  /* -------- Interactive Exact-mm SVG Floor Plan -------- */
  function renderSvgPlan(variant, activeView) {
    const wrap = $("svg-plan-wrap");
    const inspector = $("plan-inspector");
    const geo = variant.geometry;
    if (!geo) {
      wrap.textContent = "No geometry available.";
      return;
    }

    const [minX, minY, maxX, maxY] = geo.bounds;
    const pad = 750;
    const vbX = minX - pad;
    const vbY = -pad;
    const vbW = maxX - minX + pad * 2;
    const vbH = maxY - minY + pad * 2;
    const fy = (y) => maxY - y;
    const ptsAttr = (pts) => pts.map(([x, y]) => `${x},${fy(y).toFixed(1)}`).join(" ");

    const svg = svgEl("svg", {
      viewBox: `${vbX.toFixed(1)} ${vbY.toFixed(1)} ${vbW.toFixed(1)} ${vbH.toFixed(1)}`,
      role: "img",
      "aria-label": `${variant.short_label} interactive floor plan`,
    });

    // Subtle compass / garden & street labels
    const midX = (minX + maxX) / 2;
    const gardenLbl = svgEl("text", {
      x: midX,
      y: -260,
      fill: "#8b8478",
      "font-size": "210",
      "font-weight": "600",
      "text-anchor": "middle",
      "letter-spacing": "25",
    });
    gardenLbl.textContent = "↑ GARDEN (REAR)";
    svg.append(gardenLbl);

    const streetLbl = svgEl("text", {
      x: midX,
      y: maxY - minY + 460,
      fill: "#8b8478",
      "font-size": "210",
      "font-weight": "600",
      "text-anchor": "middle",
      "letter-spacing": "25",
    });
    streetLbl.textContent = "↓ STREET (FRONT)";
    svg.append(streetLbl);

    // 1. Rooms
    const roomLayer = svgEl("g");
    (geo.rooms || []).forEach((r) => {
      const poly = svgEl("polygon", {
        points: ptsAttr(r.polygon),
        fill: ZONE_FILLS[r.zone] || ZONE_FILLS.other,
        class: "svg-room",
      });
      const ceilM = (r.ceiling_height / 1000).toFixed(2);
      poly.addEventListener("mouseenter", () => {
        inspector.textContent = `${r.name} · ${r.area_m2.toFixed(1)} m² · ceiling ${ceilM} m (${r.zone})`;
      });
      roomLayer.append(poly);
    });
    svg.append(roomLayer);

    // 2. Fixtures (stair)
    const fixLayer = svgEl("g");
    (geo.fixtures || []).forEach((f) => {
      fixLayer.append(svgEl("polygon", { points: ptsAttr(f.polygon), class: "svg-fixture" }));
      if (f.kind === "stair" && f.polygon.length >= 4) {
        const xs = f.polygon.map((p) => p[0]);
        const ys = f.polygon.map((p) => p[1]);
        const x0 = Math.min(...xs);
        const x1 = Math.max(...xs);
        const y0 = Math.min(...ys);
        const y1 = Math.max(...ys);
        const steps = 10;
        for (let i = 1; i < steps; i++) {
          const sy = fy(y0 + ((y1 - y0) * i) / steps);
          fixLayer.append(
            svgEl("line", { x1: x0, y1: sy, x2: x1, y2: sy, stroke: "#8f8577", "stroke-width": "18" })
          );
        }
      }
    });
    svg.append(fixLayer);

    // 3. Removed walls (optional)
    if (state.showRemoved && geo.removed_walls && geo.removed_walls.length) {
      const remLayer = svgEl("g");
      geo.removed_walls.forEach((w) => {
        const poly = svgEl("polygon", { points: ptsAttr(w.polygon), class: "svg-wall-removed" });
        poly.addEventListener("mouseenter", () => {
          inspector.textContent = `Removed wall: ${w.id}`;
        });
        remLayer.append(poly);
      });
      svg.append(remLayer);
    }

    // 4. Walls
    const wallLayer = svgEl("g");
    (geo.walls || []).forEach((w) => {
      const cls = w.status === "added" ? "svg-wall-added" : "svg-wall-existing";
      wallLayer.append(svgEl("polygon", { points: ptsAttr(w.polygon), class: cls }));
    });
    svg.append(wallLayer);

    // 5. Openings
    const openLayer = svgEl("g");
    (geo.openings || []).forEach((o) => {
      const [cx, cy] = o.center;
      const deg = (-o.angle_rad * 180) / Math.PI;
      const cls =
        o.kind === "window" || o.kind === "fixed_glass"
          ? "svg-opening-glass"
          : o.kind === "opening"
            ? "svg-opening-open"
            : "svg-opening-door";
      const rect = svgEl("rect", {
        x: (-o.length / 2).toFixed(1),
        y: (-o.depth / 2).toFixed(1),
        width: o.length.toFixed(1),
        height: o.depth.toFixed(1),
        class: cls,
        transform: `translate(${cx},${fy(cy).toFixed(1)}) rotate(${deg.toFixed(2)})`,
      });
      openLayer.append(rect);
    });
    svg.append(openLayer);

    // 6. Furniture items (optional)
    if (state.showFurniture && geo.items && geo.items.length) {
      const itemLayer = svgEl("g");
      geo.items.forEach((it) => {
        if (it.type && it.type.startsWith("person_")) return;
        const catCls =
          it.category === "kitchen"
            ? " svg-item-kitchen"
            : it.category === "living"
              ? " svg-item-living"
              : it.category === "dining"
                ? " svg-item-dining"
                : "";
        const poly = svgEl("polygon", {
          points: ptsAttr(it.polygon),
          class: "svg-item" + catCls,
        });
        poly.addEventListener("mouseenter", () => {
          inspector.textContent = `${it.name} (${it.id}) · ${it.w} × ${it.d} × ${it.h} mm`;
        });
        itemLayer.append(poly);
      });
      svg.append(itemLayer);
    }

    // 7. Room labels
    const labelLayer = svgEl("g");
    (geo.rooms || []).forEach((r) => {
      if (r.area_m2 < 1.5) return;
      const [lx, ly] = r.label_xy;
      let cleanName = r.name.replace(/\s*\([^)]*\)/g, "").trim();
      if (cleanName.includes(":")) cleanName = cleanName.split(":")[0].trim();
      if (cleanName.length > 18 && cleanName.includes(" + ")) cleanName = cleanName.split(" + ")[0].trim();
      if (cleanName.length > 20) cleanName = cleanName.slice(0, 18).trimEnd() + "…";
      const t1 = svgEl("text", { x: lx, y: fy(ly) - 65, class: "svg-room-label" });
      t1.textContent = cleanName;
      const t2 = svgEl("text", { x: lx, y: fy(ly) + 140, class: "svg-room-area" });
      t2.textContent = `${r.area_m2.toFixed(1)} m²`;
      labelLayer.append(t1, t2);
    });
    svg.append(labelLayer);

    // 8. Clickable camera pins + FOV cones
    const styleViews = getActiveStyleViews(variant);
    const camOrder = Object.keys(geo.cameras || {});
    if (state.showCameras && camOrder.length) {
      const camLayer = svgEl("g");
      camOrder.forEach((cid, idx) => {
        const cam = geo.cameras[cid];
        const linkedView = styleViews.find((v) => v.camera_id === cid || v.id === cid);
        const isActive = activeView && (activeView.camera_id === cid || activeView.id === cid);

        const [cx, cy] = cam.location;
        const [tx, ty] = cam.target;
        const sx = cx;
        const sy = fy(cy);
        const stx = tx;
        const sty = fy(ty);

        const angle = Math.atan2(sty - sy, stx - sx);
        // Horizontal FOV from full-frame 36mm sensor & lens
        const halfFov = Math.atan(18 / (cam.lens || 20));
        const coneLen = 1950;
        const p1x = sx + Math.cos(angle - halfFov) * coneLen;
        const p1y = sy + Math.sin(angle - halfFov) * coneLen;
        const p2x = sx + Math.cos(angle + halfFov) * coneLen;
        const p2y = sy + Math.sin(angle + halfFov) * coneLen;

        const g = svgEl("g", {
          class: `svg-cam-group${isActive ? " is-active" : ""}`,
          tabindex: "0",
          role: "button",
          "aria-label": `Camera ${idx + 1}: ${cam.label}`,
        });
        g.append(
          svgEl("path", {
            d: `M ${sx.toFixed(1)} ${sy.toFixed(1)} L ${p1x.toFixed(1)} ${p1y.toFixed(1)} A ${coneLen} ${coneLen} 0 0 1 ${p2x.toFixed(1)} ${p2y.toFixed(1)} Z`,
            class: "svg-cam-cone",
          }),
          svgEl("circle", { cx: sx.toFixed(1), cy: sy.toFixed(1), r: "255", class: "svg-cam-dot" })
        );
        const num = svgEl("text", { x: sx.toFixed(1), y: sy.toFixed(1), class: "svg-cam-num" });
        num.textContent = String(idx + 1);
        g.append(num);

        const activate = () => {
          if (linkedView) {
            state.viewSource = "styled";
            state.viewId = linkedView.id;
            renderAll();
          } else {
            showToast(`No styled eye render for ${cam.label}`);
          }
        };

        g.addEventListener("click", activate);
        g.addEventListener("keydown", (e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            activate();
          }
        });
        g.addEventListener("mouseenter", () => {
          inspector.textContent = `Camera ${idx + 1}: ${cam.label} (${cam.lens} mm lens) — click to view`;
        });
        camLayer.append(g);
      });
      svg.append(camLayer);
    }

    // 9. 1 m scale bar at bottom-left
    const sbX = minX;
    const sbY = maxY - minY + 180;
    svg.append(
      svgEl("line", { x1: sbX, y1: sbY, x2: sbX + 1000, y2: sbY, stroke: "#666159", "stroke-width": "35" }),
      svgEl("line", { x1: sbX, y1: sbY - 60, x2: sbX, y2: sbY + 60, stroke: "#666159", "stroke-width": "28" }),
      svgEl("line", {
        x1: sbX + 1000,
        y1: sbY - 60,
        x2: sbX + 1000,
        y2: sbY + 60,
        stroke: "#666159",
        "stroke-width": "28",
      })
    );
    const sbTxt = svgEl("text", {
      x: sbX + 500,
      y: sbY + 210,
      fill: "#666159",
      "font-size": "180",
      "text-anchor": "middle",
    });
    sbTxt.textContent = "1.0 m";
    svg.append(sbTxt);

    wrap.replaceChildren(svg);
  }

  /* -------- Explore View -------- */
  function renderExplore() {
    const variant = getVariant(state.variantName);
    if (!variant) return;
    const activeView = getActiveView(variant);
    if (activeView) state.viewId = activeView.id;

    // Banner
    $("explore-variant-badge").textContent = variant.short_label;
    const rep = variant.report || {};
    const checkBadge = $("explore-check-badge");
    checkBadge.textContent = `${rep.errors || 0} errors · ${rep.warnings || 0} warnings`;
    checkBadge.className = `pill ${rep.errors ? "pill-err" : rep.warnings ? "pill-warn" : "pill-ok"}`;
    $("explore-area-badge").textContent = rep.total_area_m2 ? `${rep.total_area_m2.toFixed(1)} m² net` : "";
    $("explore-variant-title").textContent = variant.title;

    // Floor Plan Panel
    document.querySelectorAll("#plan-mode-tabs .seg-btn").forEach((b) => {
      b.classList.toggle("is-active", b.dataset.planMode === state.planMode);
    });
    const svgWrap = $("svg-plan-wrap");
    const rasterWrap = $("raster-plan-wrap");
    const togglesWrap = $("svg-layer-toggles");
    if (state.planMode === "svg") {
      svgWrap.hidden = false;
      rasterWrap.hidden = true;
      togglesWrap.hidden = false;
      renderSvgPlan(variant, activeView);
    } else {
      svgWrap.hidden = true;
      rasterWrap.hidden = false;
      togglesWrap.hidden = true;
      const pImg = variant.plan_images && variant.plan_images[state.planMode];
      const imgEl = $("raster-plan-img");
      if (pImg) {
        imgEl.src = pImg.src;
        imgEl.alt = `${variant.short_label} ${state.planMode}`;
        imgEl.onclick = () => openLightbox(pImg.src, `${variant.short_label} — ${state.planMode === "plan" ? "2D Plan" : "Existing vs Proposed"}`);
        $("plan-zoom-btn").onclick = imgEl.onclick;
      }
      $("plan-inspector").textContent =
        state.planMode === "plan"
          ? "Dimensioned 2D floor plan (click image to expand)"
          : "Side-by-side existing layout vs proposed option (click image to expand)";
    }

    // Render Stage
    const stage = $("stage-canvas");
    const moodTabs = $("mood-mode-tabs");
    if (!activeView) {
      stage.replaceChildren(el("div", { class: "compare-empty", text: "No renders found for this option yet." }));
      moodTabs.hidden = true;
    } else {
      $("stage-view-title").textContent = activeView.label;
      const camObj = activeView.camera_id && variant.geometry && variant.geometry.cameras[activeView.camera_id];
      $("stage-view-meta").textContent = camObj
        ? `Eye-level · ${camObj.lens} mm lens`
        : state.viewSource === "diag"
          ? "Diagnostic render"
          : "Styled Blender render";

      const hasMood = Boolean(activeView.mood && activeView.mood.src);
      moodTabs.hidden = !hasMood;
      document.querySelectorAll("#mood-mode-tabs .seg-btn").forEach((b) => {
        b.classList.toggle("is-active", b.dataset.moodMode === state.moodMode);
      });

      const zoomTarget = hasMood && state.moodMode === "mood" ? activeView.mood.src : activeView.src;
      const zoomCaption = `${variant.short_label} · ${activeView.label}${hasMood && state.moodMode === "mood" ? " (AI Mood)" : ""}`;
      $("stage-zoom-btn").onclick = () => openLightbox(zoomTarget, zoomCaption);

      if (hasMood && state.moodMode === "slider") {
        const ar = activeView.w && activeView.h ? `${activeView.w} / ${activeView.h}` : "3 / 2";
        stage.replaceChildren(
          buildWipeSlider(
            activeView.src,
            activeView.mood.src,
            "Blender Styled (exact mm)",
            "AI Mood (atmosphere)",
            ar
          )
        );
      } else if (hasMood && state.moodMode === "side") {
        stage.replaceChildren(
          el("div", { class: "stage-side-by-side" }, [
            el("div", { class: "stage-side-pane" }, [
              el("span", { class: "stage-badge", text: "Blender Styled" }),
              el("img", {
                src: activeView.src,
                alt: `${activeView.label} styled`,
                onclick: () => openLightbox(activeView.src, `${variant.short_label} · ${activeView.label} (Styled)`),
              }),
            ]),
            el("div", { class: "stage-side-pane" }, [
              el("span", { class: "stage-badge", text: "AI Mood" }),
              el("img", {
                src: activeView.mood.src,
                alt: `${activeView.label} AI mood`,
                onclick: () => openLightbox(activeView.mood.src, `${variant.short_label} · ${activeView.label} (AI Mood)`),
              }),
            ]),
          ])
        );
      } else {
        const src = hasMood && state.moodMode === "mood" ? activeView.mood.src : activeView.src;
        const badgeText =
          hasMood && state.moodMode === "mood"
            ? "AI Mood · atmosphere only"
            : state.viewSource === "diag"
              ? "Diagnostic render"
              : "Blender Styled · exact mm";
        stage.replaceChildren(
          el("span", { class: "stage-badge", text: badgeText }),
          el("img", {
            class: "stage-single-img",
            src,
            alt: zoomCaption,
            onclick: () => openLightbox(src, zoomCaption),
          })
        );
      }
    }

    // Thumbnail strip (styled views)
    const camOrder = Object.keys((variant.geometry && variant.geometry.cameras) || {});
    const styleViews = getActiveStyleViews(variant);
    $("thumb-strip").replaceChildren(
      ...styleViews.map((v) => {
        const camIdx = v.camera_id ? camOrder.indexOf(v.camera_id) : -1;
        return el(
          "button",
          {
            type: "button",
            class: `thumb-btn${state.viewSource === "styled" && activeView && v.id === activeView.id ? " is-active" : ""}`,
            onclick: () => {
              state.viewSource = "styled";
              state.viewId = v.id;
              renderAll();
            },
          },
          [
            el("div", { class: "thumb-img-box" }, [
              el("img", { src: v.src, alt: v.label, loading: "lazy" }),
              camIdx >= 0 && el("span", { class: "thumb-cam-num", text: String(camIdx + 1) }),
              v.mood && el("span", { class: "thumb-mood-pill", text: "Mood" }),
            ]),
            el("span", { class: "thumb-label", text: v.label }),
          ]
        );
      })
    );

    // Diagnostic views strip
    const diagDetails = $("diag-details");
    const diagViews = variant.diagnostic_views || [];
    if (diagViews.length) {
      diagDetails.hidden = false;
      $("diag-strip").replaceChildren(
        ...diagViews.map((v) =>
          el(
            "button",
            {
              type: "button",
              class: `thumb-btn${state.viewSource === "diag" && activeView && v.id === activeView.id ? " is-active" : ""}`,
              onclick: () => {
                state.viewSource = "diag";
                state.viewId = v.id;
                renderAll();
              },
            },
            [
              el("div", { class: "thumb-img-box" }, el("img", { src: v.src, alt: v.label, loading: "lazy" })),
              el("span", { class: "thumb-label", text: v.label }),
            ]
          )
        )
      );
    } else {
      diagDetails.hidden = true;
    }

    // Quick summary strip
    const minWalk =
      rep.walkways && rep.walkways.length ? Math.min(...rep.walkways.map((w) => w.width_mm)) : null;
    const structCount = (variant.structural_notes || []).length;
    const wt = rep.work_triangle;
    $("quick-summary-row").replaceChildren(
      el("div", { class: "stat-card" }, [
        el("span", { class: "stat-label", text: "Net Ground Floor" }),
        el("span", { class: "stat-value", text: rep.total_area_m2 ? `${rep.total_area_m2.toFixed(1)} m²` : "—" }),
        el("span", {
          class: "stat-sub",
          text: Object.entries(rep.zone_areas || {})
            .slice(0, 3)
            .map(([k, v]) => `${k} ${v}`)
            .join(" · "),
        }),
      ]),
      el("div", { class: "stat-card" }, [
        el("span", { class: "stat-label", text: "Kitchen Counter & Triangle" }),
        el("span", {
          class: "stat-value",
          text: rep.counter_length_mm ? `${(rep.counter_length_mm / 1000).toFixed(2)} m counter` : "—",
        }),
        el("span", {
          class: "stat-sub",
          text: wt && wt.sum ? `Work triangle sum ${(wt.sum / 1000).toFixed(2)} m` : "See Plan & Notes",
        }),
      ]),
      el("div", { class: "stat-card" }, [
        el("span", { class: "stat-label", text: "Narrowest Main Walkway" }),
        el("span", { class: "stat-value", text: minWalk ? `${minWalk} mm` : "—" }),
        el("span", { class: "stat-sub", text: "Guidance ≥ 900 mm (min 800 mm)" }),
      ]),
      el(
        "button",
        {
          type: "button",
          class: "stat-card",
          style: "text-align:left;cursor:pointer;",
          onclick: () => {
            state.mode = "notes";
            renderAll();
          },
        },
        [
          el("span", { class: "stat-label", text: "Structural & Check Notes" }),
          el("span", { class: "stat-value", text: `${structCount} structural · ${rep.warnings || 0} warnings` }),
          el("span", { class: "stat-sub", text: "Open full report & notes →" }),
        ]
      )
    );
  }

  /* -------- Compare Variants Mode -------- */
  function collectCompareViewOptions() {
    const map = new Map();
    const add = (key, label) => {
      if (!map.has(key)) map.set(key, label);
    };
    add("styled:birdseye", "Bird's-eye (Styled)");
    add("styled:living_to_kitchen", "Eye: Living → Kitchen");
    add("styled:kitchen_to_dining", "Eye: Kitchen → Dining");
    add("styled:dining_wide", "Eye: Dining (wide)");
    add("styled:dining_to_living", "Eye: Dining → Living");
    add("styled:living_front", "Eye: Living Front");
    add("styled:backroom_to_street", "Eye: Back Room → Street");
    add("styled:front_to_garden", "Eye: Front → Garden");
    add("styled:entrance_to_stairs", "Eye: Entrance → Stairs");
    add("styled:stairs_side", "Eye: Stairs (side)");
    add("mood:living_to_kitchen", "AI Mood: Living → Kitchen");
    add("mood:dining_wide", "AI Mood: Dining (wide)");
    add("plan:plan", "2D Floor Plan");
    add("plan:compare", "2D Plan vs Existing");
    add("styled:overview", "Overview Contact Sheet");

    // Include any extra views found dynamically
    state.manifest.variants.forEach((v) => {
      getActiveStyleViews(v).forEach((sv) => {
        add(`styled:${sv.id}`, `${sv.kind === "eye" ? "Eye: " : ""}${sv.label}`);
        if (sv.mood) add(`mood:${sv.id}`, `AI Mood: ${sv.label}`);
      });
    });
    return Array.from(map.entries()).map(([key, label]) => ({ key, label }));
  }

  function resolveVariantImage(variant, viewKey) {
    if (!variant) return null;
    const [ns, id] = viewKey.split(":");
    if (ns === "plan") {
      return (variant.plan_images && variant.plan_images[id]) || null;
    }
    const views = getActiveStyleViews(variant);
    const match = views.find((v) => v.id === id);
    if (ns === "styled") {
      if (match) return { src: match.src, w: match.w, h: match.h, label: match.label };
      // Graceful fallback for single-camera variants (e.g. optie_4) when comparing eye views
      if (id === "living_to_kitchen") {
        const fallback = views.find((v) => v.id === "eye_level");
        if (fallback) return { src: fallback.src, w: fallback.w, h: fallback.h, label: `${fallback.label} (fallback)` };
      }
      return null;
    }
    if (ns === "mood") {
      if (match && match.mood) return { src: match.mood.src, w: match.mood.w, h: match.mood.h, label: `${match.label} (AI Mood)` };
      return null;
    }
    return null;
  }

  function renderCompare() {
    const variants = state.manifest.variants;
    if (variants.length < 1) return;
    if (!state.compareLeft || !variants.some((v) => v.name === state.compareLeft)) {
      state.compareLeft = variants[0].name;
    }
    if (!state.compareRight || !variants.some((v) => v.name === state.compareRight)) {
      state.compareRight = (variants[1] || variants[0]).name;
    }

    const opts = collectCompareViewOptions();
    if (!opts.some((o) => o.key === state.compareViewKey)) {
      state.compareViewKey = opts[0].key;
    }

    const viewSel = $("compare-view-select");
    viewSel.replaceChildren(...opts.map((o) => el("option", { value: o.key, text: o.label })));
    viewSel.value = state.compareViewKey;

    const leftSel = $("compare-left-select");
    const rightSel = $("compare-right-select");
    leftSel.replaceChildren(...variants.map((v) => el("option", { value: v.name, text: v.short_label })));
    rightSel.replaceChildren(...variants.map((v) => el("option", { value: v.name, text: v.short_label })));
    leftSel.value = state.compareLeft;
    rightSel.value = state.compareRight;

    document.querySelectorAll("#compare-layout-tabs .seg-btn").forEach((b) => {
      b.classList.toggle("is-active", b.dataset.compareLayout === state.compareLayout);
    });
    $("compare-pair-pickers").hidden = state.compareLayout === "grid";

    const stage = $("compare-stage");
    const viewLabel = (opts.find((o) => o.key === state.compareViewKey) || {}).label || "";

    if (state.compareLayout === "grid") {
      stage.replaceChildren(
        el(
          "div",
          { class: "compare-grid-2x2" },
          variants.map((v) => {
            const img = resolveVariantImage(v, state.compareViewKey);
            const rep = v.report || {};
            return el("article", { class: "card" }, [
              el("div", { class: "card-header" }, [
                el("div", { class: "card-header-title" }, [
                  el("h3", { text: v.short_label }),
                  el("span", {
                    class: "muted small",
                    text: rep.total_area_m2 ? `${rep.total_area_m2.toFixed(1)} m²` : "",
                  }),
                ]),
                el("button", {
                  type: "button",
                  class: "ghost-btn small-btn",
                  text: "Explore →",
                  onclick: () => {
                    state.variantName = v.name;
                    state.mode = "explore";
                    renderAll();
                  },
                }),
              ]),
              img
                ? el("img", {
                    class: "compare-card-img",
                    src: img.src,
                    alt: `${v.short_label} ${viewLabel}`,
                    loading: "lazy",
                    onclick: () => openLightbox(img.src, `${v.short_label} — ${viewLabel}`),
                  })
                : el("div", {
                    class: "compare-empty",
                    text: `No "${viewLabel}" render available for ${v.short_label} yet.`,
                  }),
            ]);
          })
        )
      );
      return;
    }

    const vL = getVariant(state.compareLeft);
    const vR = getVariant(state.compareRight);
    const imgL = resolveVariantImage(vL, state.compareViewKey);
    const imgR = resolveVariantImage(vR, state.compareViewKey);

    if (state.compareLayout === "slider") {
      if (imgL && imgR) {
        const ar = imgL.w && imgL.h ? `${imgL.w} / ${imgL.h}` : "3 / 2";
        stage.replaceChildren(
          el("article", { class: "card" }, [
            el("div", { class: "card-header" }, [
              el("h3", { text: `${vL.short_label} vs ${vR.short_label} — ${viewLabel}` }),
              el("span", { class: "muted small", text: "Drag divider to compare" }),
            ]),
            buildWipeSlider(imgL.src, imgR.src, vL.short_label, vR.short_label, ar),
          ])
        );
      } else {
        stage.replaceChildren(
          el("div", { class: "card compare-empty" }, [
            el("p", {
              text: `Wipe slider needs both options to have a "${viewLabel}" render. Try Side by Side or another view.`,
            }),
          ])
        );
      }
      return;
    }

    // Side by side
    stage.replaceChildren(
      el("div", { class: "compare-grid-2x2" }, [
        ...[
          [vL, imgL],
          [vR, imgR],
        ].map(([v, img]) =>
          el("article", { class: "card" }, [
            el("div", { class: "card-header" }, [
              el("h3", { text: `${v.short_label} — ${viewLabel}` }),
              el("span", { class: "muted small", text: v.title }),
            ]),
            img
              ? el("img", {
                  class: "compare-card-img",
                  src: img.src,
                  alt: `${v.short_label} ${viewLabel}`,
                  onclick: () => openLightbox(img.src, `${v.short_label} — ${viewLabel}`),
                })
              : el("div", { class: "compare-empty", text: `Not rendered for ${v.short_label} yet.` }),
          ])
        ),
      ])
    );
  }

  /* -------- Plan & Notes Mode -------- */
  function renderNotes() {
    const v = getVariant(state.variantName);
    if (!v) return;
    const rep = v.report || {};

    $("notes-variant-title").textContent = `${v.short_label} — ${v.title}`;
    const pill = $("notes-status-pill");
    pill.textContent = `${rep.errors || 0} errors · ${rep.warnings || 0} warnings · ${rep.info || 0} info`;
    pill.className = `pill ${rep.errors ? "pill-err" : rep.warnings ? "pill-warn" : "pill-ok"}`;

    $("notes-description").textContent = v.description || "No description provided.";

    const sBox = $("notes-structural-box");
    const sList = $("notes-structural-list");
    if (v.structural_notes && v.structural_notes.length) {
      sBox.hidden = false;
      sList.replaceChildren(...v.structural_notes.map((n) => el("li", { text: n })));
    } else {
      sBox.hidden = true;
    }

    // Findings
    document.querySelectorAll("#findings-filter-tabs .seg-btn").forEach((b) => {
      b.classList.toggle("is-active", b.dataset.findingsFilter === state.findingsFilter);
    });
    const findingsWrap = $("notes-findings");
    const groups = [];
    (rep.sections || []).forEach((sec) => {
      const items = sec.items.filter(
        (it) => state.findingsFilter === "all" || it.level === "warning" || it.level === "error"
      );
      if (!items.length) return;
      groups.push(
        el("div", { class: "finding-group" }, [
          el("h4", { text: sec.title }),
          ...items.map((it) =>
            el("div", { class: "finding-item" }, [
              el("span", {
                class: `pill ${it.level === "error" ? "pill-err" : it.level === "warning" ? "pill-warn" : ""}`,
                text: it.level,
              }),
              el("div", null, [
                el("span", { text: it.text }),
                it.refs && el("div", { class: "muted small mono", text: it.refs }),
              ]),
            ])
          ),
        ])
      );
    });
    findingsWrap.replaceChildren(
      ...(groups.length ? groups : [el("p", { class: "muted small", text: "No findings matching this filter." })])
    );

    // 2D Plans gallery
    const plansGrid = $("notes-plans-grid");
    const figures = [];
    if (v.plan_images && v.plan_images.plan) {
      figures.push(
        el("figure", null, [
          el("img", {
            src: v.plan_images.plan.src,
            alt: `${v.short_label} 2D plan`,
            onclick: () => openLightbox(v.plan_images.plan.src, `${v.short_label} — 2D Dimensioned Plan`),
          }),
          el("figcaption", { text: "2D Dimensioned Floor Plan" }),
        ])
      );
    }
    if (v.plan_images && v.plan_images.compare) {
      figures.push(
        el("figure", null, [
          el("img", {
            src: v.plan_images.compare.src,
            alt: `${v.short_label} vs existing`,
            onclick: () => openLightbox(v.plan_images.compare.src, `${v.short_label} — Existing vs Proposed`),
          }),
          el("figcaption", { text: "Existing vs Proposed Comparison" }),
        ])
      );
    }
    plansGrid.replaceChildren(...figures);

    // Sidebar metrics
    const mRows = [];
    if (rep.total_area_m2) mRows.push(["Total net area", `${rep.total_area_m2.toFixed(1)} m²`]);
    if (rep.counter_length_mm) mRows.push(["Kitchen counter", `${rep.counter_length_mm} mm`]);
    if (rep.work_triangle) {
      if (rep.work_triangle.sink_hob) mRows.push(["Sink ↔ Hob", `${rep.work_triangle.sink_hob} mm`]);
      if (rep.work_triangle.hob_fridge) mRows.push(["Hob ↔ Fridge", `${rep.work_triangle.hob_fridge} mm`]);
      if (rep.work_triangle.fridge_sink) mRows.push(["Fridge ↔ Sink", `${rep.work_triangle.fridge_sink} mm`]);
      if (rep.work_triangle.sum) mRows.push(["Triangle sum", `${rep.work_triangle.sum} mm`]);
    }
    $("notes-metrics").replaceChildren(
      el(
        "table",
        { class: "kv-table" },
        el(
          "tbody",
          null,
          mRows.map(([k, val]) => el("tr", null, [el("td", { text: k }), el("td", { text: val })]))
        )
      )
    );

    // Rooms table
    const rooms = (v.geometry && v.geometry.rooms) || [];
    $("notes-rooms").replaceChildren(
      el("table", { class: "kv-table" }, [
        el("thead", null, el("tr", null, [el("th", { text: "Room" }), el("th", { text: "Area / Ceil" })])),
        el(
          "tbody",
          null,
          rooms.map((r) =>
            el("tr", null, [
              el("td", { text: r.name }),
              el("td", { text: `${r.area_m2.toFixed(1)} m² · ${(r.ceiling_height / 1000).toFixed(2)}m` }),
            ])
          )
        ),
      ])
    );

    // Walkways table
    const walks = rep.walkways || [];
    $("notes-walkways").replaceChildren(
      walks.length
        ? el("table", { class: "kv-table" }, [
            el("thead", null, el("tr", null, [el("th", { text: "From front door" }), el("th", { text: "Min width" })])),
            el(
              "tbody",
              null,
              walks.map((w) => el("tr", null, [el("td", { text: w.route }), el("td", { text: `${w.width_mm} mm` })]))
            ),
          ])
        : el("p", { class: "muted small", text: "No walkway table in report." })
    );
  }

  /* -------- Actions & Wiring -------- */
  function selectVariant(name) {
    const prevViewId = state.viewId;
    state.variantName = name;
    state.viewSource = "styled";
    const v = getVariant(name);
    const views = getActiveStyleViews(v);
    state.viewId = views.some((x) => x.id === prevViewId) ? prevViewId : (views[0] && views[0].id) || null;
    renderAll();
  }

  function stepView(delta) {
    const v = getVariant(state.variantName);
    const list = state.viewSource === "diag" ? v.diagnostic_views || [] : getActiveStyleViews(v);
    if (!list.length) return;
    const idx = Math.max(0, list.findIndex((x) => x.id === state.viewId));
    const next = list[(idx + delta + list.length) % list.length];
    state.viewId = next.id;
    renderAll();
  }

  function renderAll() {
    renderHeader();
    renderVariantBar();
    $("view-explore").hidden = state.mode !== "explore";
    $("view-compare").hidden = state.mode !== "compare";
    $("view-notes").hidden = state.mode !== "notes";
    if (state.mode === "explore") renderExplore();
    else if (state.mode === "compare") renderCompare();
    else if (state.mode === "notes") renderNotes();
    syncHash();
  }

  function bindEvents() {
    document.querySelectorAll(".mode-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.mode = btn.dataset.mode;
        renderAll();
      });
    });

    $("style-select").addEventListener("change", (e) => {
      state.styleName = e.target.value;
      renderAll();
    });

    $("palette-btn").addEventListener("click", () => {
      $("palette-drawer").hidden = !$("palette-drawer").hidden;
    });
    $("palette-close").addEventListener("click", () => {
      $("palette-drawer").hidden = true;
    });

    $("share-btn").addEventListener("click", async () => {
      syncHash();
      try {
        await navigator.clipboard.writeText(location.href);
        showToast("Direct link copied to clipboard");
      } catch {
        showToast("Link updated in address bar");
      }
    });

    document.querySelectorAll("#plan-mode-tabs .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.planMode = btn.dataset.planMode;
        renderExplore();
      });
    });

    $("toggle-furniture").addEventListener("change", (e) => {
      state.showFurniture = e.target.checked;
      renderExplore();
    });
    $("toggle-removed").addEventListener("change", (e) => {
      state.showRemoved = e.target.checked;
      renderExplore();
    });
    $("toggle-cameras").addEventListener("change", (e) => {
      state.showCameras = e.target.checked;
      renderExplore();
    });

    document.querySelectorAll("#mood-mode-tabs .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.moodMode = btn.dataset.moodMode;
        renderExplore();
      });
    });

    $("prev-view-btn").addEventListener("click", () => stepView(-1));
    $("next-view-btn").addEventListener("click", () => stepView(1));

    // Compare controls
    $("compare-view-select").addEventListener("change", (e) => {
      state.compareViewKey = e.target.value;
      renderAll();
    });
    $("compare-left-select").addEventListener("change", (e) => {
      state.compareLeft = e.target.value;
      renderAll();
    });
    $("compare-right-select").addEventListener("change", (e) => {
      state.compareRight = e.target.value;
      renderAll();
    });
    $("compare-swap-btn").addEventListener("click", () => {
      [state.compareLeft, state.compareRight] = [state.compareRight, state.compareLeft];
      renderAll();
    });
    document.querySelectorAll("#compare-layout-tabs .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.compareLayout = btn.dataset.compareLayout;
        renderCompare();
      });
    });

    // Findings filter
    document.querySelectorAll("#findings-filter-tabs .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.findingsFilter = btn.dataset.findingsFilter;
        renderNotes();
      });
    });

    // Lightbox
    $("lightbox-close").addEventListener("click", closeLightbox);
    $("lightbox-backdrop").addEventListener("click", closeLightbox);

    // Keyboard shortcuts
    window.addEventListener("keydown", (e) => {
      if (e.target && ["INPUT", "SELECT", "TEXTAREA"].includes(e.target.tagName)) return;
      if (e.key === "Escape") {
        closeLightbox();
        $("palette-drawer").hidden = true;
        return;
      }
      if (!$("lightbox").hidden) return;
      if (state.mode === "explore") {
        if (e.key === "ArrowLeft") stepView(-1);
        else if (e.key === "ArrowRight") stepView(1);
      }
      const num = Number(e.key);
      if (num >= 1 && num <= state.manifest.variants.length) {
        selectVariant(state.manifest.variants[num - 1].name);
      }
    });
  }

  async function init() {
    try {
      state.manifest = await loadManifest();
      state.variantName = state.manifest.default_variant;
      state.styleName = state.manifest.default_style;
      parseHash();
      const v = getVariant(state.variantName);
      if (v) state.variantName = v.name;
      bindEvents();
      renderAll();
    } catch (err) {
      document.body.innerHTML = `<main style="padding:32px;font-family:sans-serif"><h2>Unable to load Tirol 104 viewer</h2><p>${err.message}</p></main>`;
    }
  }

  init();
})();

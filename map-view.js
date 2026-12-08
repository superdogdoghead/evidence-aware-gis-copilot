"use strict";

window.createMapView = function ({ select, onRegion, onAnchor }, snapshotCanvas = null) {
  const el = (id) => document.getElementById(id);
  const canvas = snapshotCanvas ?? el("map");
  const ctx = canvas.getContext("2d");
  // Print snapshots retain the existing light palette and legend.
  const ink = {
    ground: snapshotCanvas ? "#e8eee8" : "#0d1828",
    grid: snapshotCanvas ? "#748f802b" : "#273a505c",
    gridLabel: snapshotCanvas ? "#526e6675" : "#738ba5",
    invalid: snapshotCanvas ? "#ab412e" : "#f08083",
    edge: snapshotCanvas ? "#3e595572" : "#a8c6db42",
    mask: snapshotCanvas ? "#e8eee8c5" : "#0d1828cf",
    reference: snapshotCanvas ? "#4557a4" : "#9aa5ff",
    refFill: snapshotCanvas ? "#4255a52b" : "#666ce333",
    buffer: snapshotCanvas ? "#9c5b12" : "#f5b544",
    bufferFill: snapshotCanvas ? "#e5aa3933" : "#f5b54420",
    groupA: snapshotCanvas ? "#a04b26" : "#f5b544",
    groupB: snapshotCanvas ? "#237a69" : "#59c9c4",
    haloA: snapshotCanvas ? "#fff8e6" : "#23202a",
    haloB: snapshotCanvas ? "#e7f8f3" : "#0b232c",
    ranked: snapshotCanvas ? "#0a7770" : "#7bd2ff",
    rankHalo: snapshotCanvas ? "#fffdf3" : "#091723",
    selected: snapshotCanvas ? "#075a55" : "#f6fbff",
    selection: snapshotCanvas ? "#1b7469" : "#64d4ff",
    selectionFill: snapshotCanvas ? "#13857a20" : "#38bdf823",
    anchor: snapshotCanvas ? "#203e55" : "#146a95",
  };
  const ringPath = (path, rings) => {
    for (const ring of rings) {
      if (ring.length < 6) continue;
      path.moveTo(ring[0], ring[1]);
      for (let i = 2; i < ring.length; i += 2) path.lineTo(ring[i], ring[i + 1]);
      path.closePath();
    }
  };
  let width = snapshotCanvas?.width ?? 0, height = snapshotCanvas?.height ?? 0;
  let ratio = 1, cx = 0, cy = 0, scale = 1, baseScale = 1;
  let extent = null, rectangle = null, drag = null, queued = false, autoFit = true, mode = "pan";
  let records = [], styled = [], mask = null, rankingPath = null, selectedPath = null;
  let analysisPoint = null, distanceRing = null, spatialMatches = null, complementPath = null, comparisonKeys = null;
  let primaryVisible = true, referenceVisible = true, referencePath = null, referenceExtent = null;
  let contextPaths = null, hoverPosition = null, referenceStyle = "";
  const overlayLegend = snapshotCanvas ? null : el("map-analysis-legend");
  let previousLegend = "";
  const point = (e, n) => [width / 2 + (e - cx) * scale, height / 2 - (n - cy) * scale];
  const world = (x, y) => [cx + (x - width / 2) / scale, cy - (y - height / 2) / scale];
  const projected = new Intl.NumberFormat("en", { maximumFractionDigits: 1 });
  const hatchCanvas = document.createElement("canvas");
  hatchCanvas.width = hatchCanvas.height = 6;
  const hatchInk = hatchCanvas.getContext("2d");
  hatchInk.fillStyle = "#d1c9da";
  hatchInk.fillRect(0, 0, 6, 6);
  hatchInk.strokeStyle = "#776a86";
  hatchInk.beginPath();
  hatchInk.moveTo(0, 6); hatchInk.lineTo(6, 0); hatchInk.stroke();
  const hatch = ctx.createPattern(hatchCanvas, "repeat");

  function repaint() {
    if (snapshotCanvas || queued) return;
    queued = true;
    requestAnimationFrame(paint);
  }

  function drawGrid() {
    const [left, bottom] = world(0, height), [right, top] = world(width, 0);
    const nominal = 95 / scale;
    const base = 10 ** Math.floor(Math.log10(nominal));
    const spacing = [1, 2, 5, 10].find((factor) => base * factor >= nominal) * base;
    ctx.strokeStyle = ink.grid;
    ctx.fillStyle = ink.gridLabel;
    ctx.font = "10px Consolas";
    ctx.lineWidth = 1;
    ctx.beginPath();
    for (let n = Math.ceil(bottom / spacing) * spacing; n < top; n += spacing) {
      const [, y] = point(0, n);
      ctx.moveTo(0, y); ctx.lineTo(width, y);
      if (y > 55) ctx.fillText(projected.format(n) + " N", 9, y - 4);
    }
    for (let e = Math.ceil(left / spacing) * spacing; e < right; e += spacing) {
      const [x] = point(e, 0);
      ctx.moveTo(x, 0); ctx.lineTo(x, height);
      ctx.fillText(projected.format(e) + " E", x + 5, height - 19);
    }
    ctx.stroke();
  }

  function paint() {
    queued = false;
    if (!width || !height) return;
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.fillStyle = ink.ground;
    ctx.fillRect(0, 0, width, height);
    if (!extent && !referenceExtent) return;
    drawGrid();
    const [x, y] = point(0, 0);
    ctx.save();
    ctx.transform(scale, 0, 0, -scale, x, y);
    if (contextPaths) drawContext();
    ctx.lineWidth = (snapshotCanvas ? .85 : .68) / scale;
    const [left, bottom] = world(0, height), [right, top] = world(width, 0);
    if (styled.some(({ style }) => style === "missing")) hatch.setTransform(new DOMMatrix().scale(1 / scale, -1 / scale));
    for (const { feature, style, path } of primaryVisible ? styled : []) {
      const bounds = feature.bounds;
      if (bounds[2] < left || bounds[0] > right || bounds[3] < bottom || bounds[1] > top) continue;
      if (style === "invalid") {
        ctx.strokeStyle = ink.invalid;
        ctx.setLineDash([4 / scale, 2 / scale]);
        ctx.stroke(path);
        ctx.setLineDash([]);
        continue;
      }
      ctx.fillStyle = style === "missing" ? hatch : style;
      ctx.fill(path, "evenodd");
      ctx.strokeStyle = ink.edge;
      ctx.stroke(path);
      if ((comparisonKeys ?? mask) && !(comparisonKeys ?? mask).has(feature.key)) {
        ctx.fillStyle = ink.mask;
        ctx.fill(path, "evenodd");
      }
    }
    if (referencePath && referenceVisible) {
      const floodplain = referenceStyle === "floodplain";
      ctx.fillStyle = floodplain ? "rgba(90, 155, 242, 0.26)" : ink.refFill;
      ctx.fill(referencePath, "evenodd");
      if (!floodplain) ctx.setLineDash([5 / scale, 2 / scale]);
      ctx.strokeStyle = floodplain ? "#7cb4fc" : ink.reference;
      ctx.lineWidth = 1.6 / scale; ctx.stroke(referencePath);
      ctx.setLineDash([]);
    }
    if (distanceRing && primaryVisible) {
      ctx.fillStyle = ink.bufferFill; ctx.fill(distanceRing);
      ctx.strokeStyle = ink.buffer; ctx.lineWidth = 2 / scale; ctx.stroke(distanceRing);
    }
    if (complementPath && primaryVisible) {
      ctx.strokeStyle = ink.haloB; ctx.lineWidth = 2.8 / scale; ctx.stroke(complementPath);
      ctx.strokeStyle = ink.groupB; ctx.lineWidth = (snapshotCanvas ? 1.6 : 1.22) / scale; ctx.stroke(complementPath);
    }
    if (spatialMatches && primaryVisible) {
      ctx.strokeStyle = ink.haloA; ctx.lineWidth = 3.5 / scale; ctx.stroke(spatialMatches);
      ctx.strokeStyle = ink.groupA; ctx.lineWidth = (snapshotCanvas ? 1.8 : 2) / scale; ctx.stroke(spatialMatches);
    }
    if (rankingPath && primaryVisible) {
      if (spatialMatches || !snapshotCanvas) {
        ctx.lineWidth = 5 / scale; ctx.strokeStyle = ink.rankHalo; ctx.stroke(rankingPath);
        ctx.lineWidth = 3 / scale;
      } else ctx.lineWidth = 2 / scale;
      ctx.strokeStyle = ink.ranked; ctx.stroke(rankingPath);
    }
    drawHover();
    if (selectedPath && primaryVisible) {
      ctx.lineWidth = 5 / scale; ctx.strokeStyle = ink.rankHalo; ctx.stroke(selectedPath);
      ctx.lineWidth = 2.8 / scale; ctx.strokeStyle = ink.selected; ctx.stroke(selectedPath);
    }
    ctx.restore();
    if (snapshotCanvas) {
      const {label, pixels} = scaleBar();
      const x = 26, y = height - 33;
      ctx.fillStyle = "#fcfcf6";
      ctx.fillRect(x - 9, y - 27, pixels + 24, 38);
      ctx.fillStyle = ctx.strokeStyle = "#183c3c";
      ctx.font = "bold 15px system-ui";
      ctx.fillText(label, x, y - 9);
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(x, y - 5); ctx.lineTo(x, y); ctx.lineTo(x + pixels, y); ctx.lineTo(x + pixels, y - 5);
      ctx.stroke();
      return;
    }
    const box = drag?.draft ?? rectangle;
    if (box) {
      const [l, t] = point(box.minE, box.maxN), [r, b] = point(box.maxE, box.minN);
      ctx.fillStyle = ink.selectionFill; ctx.fillRect(l, t, r - l, b - t);
      ctx.strokeStyle = ink.selection; ctx.lineWidth = 1.5;
      ctx.setLineDash([6, 4]); ctx.strokeRect(l, t, r - l, b - t); ctx.setLineDash([]);
    }
    if (analysisPoint) {
      const [x, y] = point(...analysisPoint);
      ctx.beginPath(); ctx.arc(x, y, 7, 0, Math.PI * 2);
      ctx.fillStyle = ink.anchor; ctx.fill();
      ctx.strokeStyle = "#fffdf3"; ctx.lineWidth = 2; ctx.stroke();
      ctx.beginPath(); ctx.moveTo(x - 3, y); ctx.lineTo(x + 3, y); ctx.moveTo(x, y - 3); ctx.lineTo(x, y + 3);
      ctx.stroke();
    }
    updateLegend();
    const {label, pixels} = scaleBar();
    el("scale-caption").textContent = label;
    el("scale-bar").style.width = pixels + "px";
  }

  function drawContext() {
    ctx.lineJoin = ctx.lineCap = "round";
    for (const [kind, colour, weight] of [["street","#263e50",.9],["arterial","#385269",1.4],["waterway","#276481",2.5]]) {
      const path = contextPaths[kind];
      if (!path) continue;
      ctx.strokeStyle = colour;
      ctx.lineWidth = weight / scale;
      ctx.stroke(path);
    }
  }

  function featureAt(e, n, allowInvalid = false) {
    let invalid = null;
    if (!primaryVisible) return null;
    for (let index = records.length - 1; index >= 0; index--) {
      const row = records[index], bounds = row.bounds;
      if (!bounds || e < bounds[0] || e > bounds[2] || n < bounds[1] || n > bounds[3]) continue;
      if (row.geometry_status === "valid" && HeatDemandAnalysis.contains_point(row.rings, e, n)) return row;
      if (!invalid && allowInvalid && row.geometry_status === "invalid") invalid = row;
    }
    return invalid;
  }

  function drawHover() {
    if (snapshotCanvas) return;
    const feature = hoverPosition && mode === "pan" && !drag ? featureAt(...world(...hoverPosition)) : null;
    canvas.classList.toggle("hover-feature", Boolean(feature));
    if (!feature) return;
    const outline = new Path2D();
    ringPath(outline, feature.rings);
    ctx.strokeStyle = ink.ranked;
    ctx.lineWidth = 2 / scale;
    ctx.stroke(outline);
  }

  function updateLegend() {
    const labels = [
      ...(primaryVisible && spatialMatches ? [[comparisonKeys ? "Group A" : "Matched", "match"]] : []),
      ...(primaryVisible && complementPath ? [["Group B", "complement"]] : []),
      ...(referenceVisible && referencePath ? [referenceStyle === "floodplain" ? ["Future floodplain", "flood"] : ["Reference", "reference"]] : []),
      ...(primaryVisible && distanceRing ? [["Distance buffer", "buffer"]] : []),
      ...(primaryVisible && rankingPath ? [["Ranked", "rank"]] : []),
      ...(contextPaths?.arterial || contextPaths?.street ? [["Roads", "roads"]] : []),
      ...(contextPaths?.waterway ? [["Waterways", "water"]] : []),
    ];
    const next = labels.map(([label])=>label).join("|");
    if (next === previousLegend) return;
    previousLegend = next;
    overlayLegend.hidden = !labels.length;
    overlayLegend.replaceChildren(...labels.map(([label, kind]) => {
      const row = document.createElement("li");
      row.className = "key-" + kind;
      row.textContent = label;
      return row;
    }));
  }

  function scaleBar() {
    const power = 10 ** Math.floor(Math.log10(95 / scale));
    const metres = [1, 2, 5, 10].map((x) => x * power).find((x) => x * scale >= 55);
    return {label: metres < 1000 ? projected.format(metres) + " m" : projected.format(metres / 1000) + " km",
      pixels: metres * scale};
  }

  function fit() {
    autoFit = true;
    const parts = [extent, referenceExtent].filter(Boolean);
    if (!parts.length || !width || !height) return;
    const [left, bottom, right, top] = [Math.min, Math.min, Math.max, Math.max].map((fn, i) => fn(...parts.map(p => p[i])));
    cx = (left + right) / 2; cy = (bottom + top) / 2;
    scale = baseScale = Math.min(Math.max(40, width - 95) / Math.max(1, right - left), Math.max(40, height - 105) / Math.max(1, top - bottom));
    repaint();
  }

  function resize() {
    width = canvas.clientWidth; height = canvas.clientHeight;
    ratio = Math.min(devicePixelRatio, 2);
    canvas.width = width * ratio; canvas.height = height * ratio;
    if (autoFit) fit();
    repaint();
  }

  function zoom(x, y, factor) {
    if (!extent || drag?.mode === "select") return;
    const [e, n] = world(x, y);
    scale = Math.max(baseScale / 4, Math.min(baseScale * 180, scale * factor));
    const [afterE, afterN] = world(x, y);
    cx += e - afterE; cy += n - afterN;
    autoFit = false;
    repaint();
  }

  function setMode(next) {
    mode = next;
    el("pan-mode").setAttribute("aria-pressed", mode === "pan");
    el("select-mode").setAttribute("aria-pressed", mode === "select");
    el("anchor-mode").setAttribute("aria-pressed", mode === "anchor");
    canvas.classList.toggle("selecting", mode !== "pan");
    el("map-help").textContent = mode === "pan" ? "Drag to pan · Click a feature to inspect" :
      mode === "anchor" ? "Click to place or replace the analysis point" : "Drag a region · Switch to Pan to inspect";
  }

  function boxFrom(x, y) {
    const [e1, n1] = world(drag.x, drag.y);
    const [e2, n2] = world(Math.min(width, Math.max(0, x)), Math.min(height, Math.max(0, y)));
    return { minE: Math.min(e1, e2), minN: Math.min(n1, n2), maxE: Math.max(e1, e2), maxN: Math.max(n1, n2) };
  }

  function connectControls() {
    canvas.addEventListener("pointerdown", (event) => {
      if (!extent || drag || event.button !== 0) return;
      canvas.setPointerCapture(event.pointerId);
      canvas.classList.toggle("dragging", mode === "pan");
      hoverPosition = null;
      drag = { id: event.pointerId, x: event.offsetX, y: event.offsetY, cx, cy, mode, moved: false };
    });
    canvas.addEventListener("pointermove", (event) => {
      const { offsetX: x, offsetY: y } = event;
      if (drag?.id === event.pointerId) {
        const dx = x - drag.x, dy = y - drag.y;
        drag.moved ||= Math.hypot(dx, dy) > 4;
        if (drag.moved && drag.mode === "select") drag.draft = boxFrom(x, y);
        if (drag.moved && drag.mode === "pan") {
          cx = drag.cx - dx / scale; cy = drag.cy + dy / scale;
          autoFit = false;
        }
        repaint();
      }
      if (extent) {
        if (!drag && mode === "pan") { hoverPosition = [x, y]; repaint(); }
        const [e, n] = world(x, y);
        el("coordinates").textContent = "E " + projected.format(e) + " m · N " + projected.format(n) + " m";
      }
    });
    canvas.addEventListener("pointerup", (event) => {
      if (drag?.id !== event.pointerId) return;
      if (drag.mode === "select" && Math.abs(event.offsetX - drag.x) > 4 && Math.abs(event.offsetY - drag.y) > 4) {
        rectangle = boxFrom(event.offsetX, event.offsetY);
        onRegion(rectangle);
      } else if (drag.mode === "anchor" && !drag.moved) {
        onAnchor(world(event.offsetX, event.offsetY));
      } else if (drag.mode === "pan" && !drag.moved) {
        const [e, n] = world(event.offsetX, event.offsetY);
        select(featureAt(e, n, true));
      }
      drag = null;
      repaint();
    });
    canvas.addEventListener("pointerleave", () => { hoverPosition = null; repaint(); });
    canvas.addEventListener("lostpointercapture", () => {
      drag = null;
      canvas.classList.remove("dragging");
      repaint();
    });
    canvas.addEventListener("wheel", (event) => { if (!extent) return; event.preventDefault(); zoom(event.offsetX, event.offsetY, Math.exp(-Math.max(-200, Math.min(200, event.deltaY)) * .002)); }, { passive: false });
    canvas.addEventListener("keydown", (event) => {
      if (!extent || drag) return;
      const offsets = { ArrowLeft: [-70, 0], ArrowRight: [70, 0], ArrowUp: [0, 70], ArrowDown: [0, -70] };
      if (event.key === "+" || event.key === "=" || event.key === "-") zoom(width / 2, height / 2, event.key === "-" ? 1 / 1.4 : 1.4);
      else if (offsets[event.key]) { cx += offsets[event.key][0] / scale; cy += offsets[event.key][1] / scale; autoFit = false; repaint(); }
      else return;
      event.preventDefault();
    });
    el("pan-mode").onclick = () => setMode("pan");
    el("select-mode").onclick = () => setMode("select");
    el("anchor-mode").onclick = () => setMode("anchor");
    el("clear-anchor").onclick = () => onAnchor(null);
    el("fit-map").onclick = fit;
    el("zoom-in").onclick = () => zoom(width / 2, height / 2, 1.4);
    el("zoom-out").onclick = () => zoom(width / 2, height / 2, 1 / 1.4);
    el("clear-region").onclick = () => { rectangle = null; onRegion(null); repaint(); };
    new ResizeObserver(resize).observe(canvas);
  }
  if (!snapshotCanvas) connectControls();

  return {
    capture() {
      if (!snapshotCanvas || !extent) return null;
      paint();
      return snapshotCanvas.toDataURL("image/png");
    },
    load(dataset) {
      records = dataset?.features ?? [];
      contextPaths = hoverPosition = null;
      canvas.classList.remove("hover-feature");
      if (overlayLegend) overlayLegend.hidden = true;
      previousLegend = "";
      extent = dataset?.provenance.display_extent ?? null;
      rectangle = drag = mask = rankingPath = selectedPath = analysisPoint = distanceRing = spatialMatches = complementPath = comparisonKeys = referencePath = referenceExtent = null;
      styled = records.filter((feature) => feature.rings.length).map((feature) => {
        const path = new Path2D();
        ringPath(path, feature.rings);
        return { feature, path, style: "invalid" };
      });
      if (snapshotCanvas) {
        fit();
        return;
      }
      el("map-start").hidden = Boolean(extent);
      el("map-start").querySelector("h2").textContent = dataset ? "No displayable geometry" : "Open a polygon dataset";
      el("map-start").querySelector("p").textContent = dataset ? "You can still inspect the layer’s attributes and data quality." : "Import a file or choose a bundled demonstration.";
      el("map-help").hidden = el("scale").hidden = !extent;
      el("coordinates").textContent = "—";
      setMode("pan");
      fit();
      repaint();
    },
    context(groups, label, provenance = null) {
      contextPaths = groups && Object.fromEntries(Object.entries(groups).map(([kind, lines]) => {
        const path = new Path2D();
        for (const line of lines) {
          path.moveTo(line[0], line[1]);
          for (let index = 2; index < line.length; index += 2) path.lineTo(line[index], line[index + 1]);
        }
        return [kind,path];
      }));
      const credit = el("map-credit");
      if (provenance?.kind === "osm_verified" || provenance?.kind === "osm_declared") {
        const link = document.createElement("a");
        link.href = "https://www.openstreetmap.org/copyright";
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.textContent = "© OpenStreetMap contributors";
        const detail = provenance.kind === "osm_verified" ? "verified source" : "user-declared source";
        credit.replaceChildren(link, " · ODbL 1.0 · " + detail + (label ? " · " + label : ""));
      } else {
        credit.textContent = label;
      }
      repaint();
    },
    style(getStyle) {
      for (const entry of styled) entry.style = entry.feature.geometry_status === "invalid" ? "invalid" : getStyle(entry.feature);
      repaint();
    },
    anchor(point) {
      analysisPoint = point;
      el("clear-anchor").disabled = point === null;
      repaint();
    },
    primaryVisibility(visible) {
      primaryVisible = visible;
      repaint();
    },
    referenceVisibility(visible) {
      referenceVisible = visible;
      repaint();
    },
    reference(drawing, visible = true, style = "") {
      referenceStyle = style;
      referenceExtent = drawing?.extent ?? null;
      referencePath = drawing?.paths.length ? new Path2D() : null;
      referenceVisible = visible;
      if (referencePath) {
        for (const rings of drawing.paths) ringPath(referencePath, rings);
      }
      if (autoFit) fit();
      repaint();
    },
    spatialResult(result) {
      distanceRing = result?.ring ? new Path2D() : null;
      spatialMatches = result?.matches.length ? new Path2D() : null;
      complementPath = result?.complement?.length ? new Path2D() : null;
      comparisonKeys = result?.comparison ? new Set([...result.matches, ...result.complement].map(feature => feature.key)) : null;
      if (complementPath) {
        for (const feature of result.complement) ringPath(complementPath, feature.rings);
      }
      if (distanceRing) ringPath(distanceRing, [result.ring.flat()]);
      if (spatialMatches) {
        for (const feature of result.matches) ringPath(spatialMatches, feature.rings);
      }
      repaint();
    },
    results(matches, ranked) {
      mask = matches;
      rankingPath = ranked.length ? new Path2D() : null;
      for (const f of ranked) if (f.geometry_status === "valid") ringPath(rankingPath, f.rings);
      repaint();
    },
    selected(feature, focus) {
      selectedPath = feature?.rings.length ? new Path2D() : null;
      if (selectedPath) ringPath(selectedPath, feature.rings);
      if (focus && feature?.bounds) {
        const [l, b, r, t] = feature.bounds;
        cx = (l + r) / 2; cy = (b + t) / 2;
        scale = Math.max(scale, Math.min(baseScale * 4, Math.min(width, height) / Math.max(1, r - l, t - b) / 3));
        autoFit = false;
      }
      repaint();
    },
  };
};

"use strict";

function geometryBounds(geometry) {
  const box = [Infinity, Infinity, -Infinity, -Infinity];
  for (const polygon of geometry) for (const ring of polygon) for (const [x, y] of ring) {
    box[0] = Math.min(box[0], x);
    box[1] = Math.min(box[1], y);
    box[2] = Math.max(box[2], x);
    box[3] = Math.max(box[3], y);
  }
  return box;
}

class FootprintMap {
  constructor({data, stage, canvas, renderScale, active, enabled, inspected, onHits, onMove, colors, baseStyles, drawReference, keyboard=false}) {
    this.data = data;
    this.stage = stage;
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.hitContext = document.createElement("canvas").getContext("2d");
    this.renderScale = renderScale;
    this.active = active;
    this.enabled = enabled;
    this.inspected = inspected;
    this.onHits = onHits;
    this.onMove = onMove;
    this.colors = colors;
    this.baseStyles = baseStyles;
    this.drawReference = drawReference;
    this.keyboard = keyboard;
    this.setData(data);
    this.drag = null;
    this.pending = null;
    this.boxCallback = null;
    this.boxRect = null;
    this.bindInput();
    new ResizeObserver(() => this.drawSoon()).observe(stage);
  }

  setData(data) {
    this.data = data;
    this.sources = Object.keys(data.features);
    this.shapes = Object.fromEntries(this.sources.map(source => [source, new Map(
      Object.entries(data.features[source]).map(([id, feature]) => [id, {
        bounds: geometryBounds(feature.shape), path: this.polygonPath(feature.shape),
      }]),
    )]));
    this.window = this.polygonPath(data.window);
    this.roads = new Path2D();
    for (const line of data.context) this.trace(this.roads, line, false);
    this.camera = null;
  }

  trace(path, points, closed) {
    points.forEach(([x, y], i) => i ? path.lineTo(x, y) : path.moveTo(x, y));
    if (closed) path.closePath();
  }

  polygonPath(geometry) {
    const path = new Path2D();
    for (const polygon of geometry) for (const ring of polygon) this.trace(path, ring, true);
    return path;
  }

  size() {
    return this.stage.getBoundingClientRect();
  }

  worldAt(px, py) {
    const {width, height} = this.size();
    return [this.camera.x + (px - width / 2) / this.camera.scale, this.camera.y - (py - height / 2) / this.camera.scale];
  }

  pixelAt(x, y) {
    const {width, height} = this.size();
    return [width / 2 + (x - this.camera.x) * this.camera.scale, height / 2 - (y - this.camera.y) * this.camera.scale];
  }

  fit(bounds, padding = 64) {
    const {width, height} = this.size();
    if (!width || !height) return;
    const [x0, y0, x1, y1] = bounds;
    this.camera = {
      x: (x0 + x1) / 2, y: (y0 + y1) / 2,
      scale: Math.min(Math.max(60, width - padding) / Math.max(34, x1 - x0),
                      Math.max(60, height - padding) / Math.max(34, y1 - y0)),
    };
    this.drawSoon();
  }

  locate(bounds) {
    const {width, height} = this.size();
    const [left, bottom] = this.pixelAt(bounds[0], bounds[1]);
    const [right, top] = this.pixelAt(bounds[2], bounds[3]);
    const dx = this.shift(left, right, width);
    const dy = this.shift(top, bottom, height);
    this.camera.x -= dx / this.camera.scale;
    this.camera.y += dy / this.camera.scale;
    this.drawSoon();
  }

  shift(low, high, size) {
    // When the whole case cannot fit at the active zoom, reveal its centre.
    if (high - low > size - 48) {
      const centre = (low + high) / 2;
      return Math.max(24, Math.min(size - 24, centre)) - centre;
    }
    if (low >= 24 && high <= size - 24) return 0;
    return low < 24 ? 24 - low : size - 24 - high;
  }

  zoomAt(px, py, factor) {
    const [x, y] = this.worldAt(px, py);
    const scale = Math.min(42, Math.max(0.06, this.camera.scale * factor));
    const r = this.camera.scale / scale;
    this.camera = {x: x - (x - this.camera.x) * r, y: y - (y - this.camera.y) * r, scale};
    this.onMove();
    this.drawSoon();
  }

  zoom(factor) {
    if (!this.camera) return;
    const {width, height} = this.size();
    this.zoomAt(width / 2, height / 2, factor);
  }

  findHits(px, py) {
    const [x, y] = this.worldAt(px, py);
    const result = [];
    for (const source of this.sources) {
      if (!this.enabled(source)) continue;
      for (const [id, {bounds: [x0, y0, x1, y1], path}] of this.shapes[source]) {
        if (x >= x0 && x <= x1 && y >= y0 && y <= y1 && this.hitContext.isPointInPath(path, x, y, "evenodd")) {
          result.push({source, id});
        }
      }
    }
    return result;
  }

  setBoxDraw(callback) {
    this.boxCallback = callback;
    this.boxRect = null;
    this.canvas.style.cursor = callback ? "crosshair" : "";
    this.drawSoon();
  }

  bindInput() {
    const canvas = this.canvas;
    if(this.keyboard){
      canvas.tabIndex=0;
      canvas.addEventListener("keydown",event=>{
        if(!this.camera||!["ArrowLeft","ArrowRight","ArrowUp","ArrowDown","+","=","-","_","Home"].includes(event.key))return;
        event.preventDefault();
        if(["+","="].includes(event.key))this.zoom(1.25);
        else if(["-","_"].includes(event.key))this.zoom(.8);
        else if(event.key==="Home")this.fit(this.data.bounds,40);
        else {
          const delta=50/this.camera.scale;
          this.camera.x+=event.key==="ArrowLeft"?-delta:event.key==="ArrowRight"?delta:0;
          this.camera.y+=event.key==="ArrowUp"?delta:event.key==="ArrowDown"?-delta:0;this.drawSoon();
        }
      });
    }
    canvas.addEventListener("wheel", event => {
      if (!this.camera) return;
      event.preventDefault();
      const bounds = canvas.getBoundingClientRect();
      const delta = event.deltaY * (event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? bounds.height : 1);
      const factor = Math.exp(-Math.max(-180, Math.min(180, delta)) * 0.003);
      this.zoomAt(event.clientX - bounds.left, event.clientY - bounds.top, factor);
    }, {passive: false});
    canvas.addEventListener("pointerdown", event => {
      if (event.button !== 0 || !this.camera) return;
      if (this.boxCallback) {
        const rect = canvas.getBoundingClientRect();
        const start = this.worldAt(event.clientX - rect.x, event.clientY - rect.y);
        this.drag = {id: event.pointerId, box: true, start};
        this.boxRect = [start[0], start[1], start[0], start[1]];
        canvas.setPointerCapture(event.pointerId);
        return;
      }
      this.drag = {id: event.pointerId, x: event.clientX, y: event.clientY, camera: {...this.camera}, moved: false};
      canvas.setPointerCapture(event.pointerId);
    });
    canvas.addEventListener("pointermove", event => {
      const drag = this.drag;
      if (event.pointerId !== drag?.id) return;
      if (drag.box) {
        const rect = canvas.getBoundingClientRect();
        const cur = this.worldAt(event.clientX - rect.x, event.clientY - rect.y);
        this.boxRect = [drag.start[0], drag.start[1], cur[0], cur[1]];
        this.drawSoon();
        return;
      }
      const dx = event.clientX - drag.x, dy = event.clientY - drag.y;
      if (!drag.moved && Math.hypot(dx, dy) < 5) return;
      if (!drag.moved) this.onMove();
      drag.moved = true;
      canvas.classList.add("dragging");
      this.camera.x = drag.camera.x - dx / this.camera.scale;
      this.camera.y = drag.camera.y + dy / this.camera.scale;
      this.drawSoon();
    });
    canvas.addEventListener("pointerup", event => {
      if (event.pointerId !== this.drag?.id) return;
      if (this.drag.box) {
        const cb = this.boxCallback;
        const rect = this.boxRect;
        this.setBoxDraw(null);
        this.finishDrag();
        if (cb && rect) cb(rect);
        return;
      }
      if (!this.drag.moved) {
        const rect = canvas.getBoundingClientRect();
        this.onHits(this.findHits(event.clientX - rect.x, event.clientY - rect.y));
      }
      this.finishDrag();
    });
    canvas.addEventListener("lostpointercapture", () => this.finishDrag());
  }

  finishDrag() {
    this.drag = null;
    this.canvas.classList.remove("dragging");
  }

  drawSoon() {
    if (this.pending !== null) return;
    this.pending = requestAnimationFrame(() => {
      this.pending = null;
      this.draw();
    });
  }

  stroke(path, color, width, dash = [], fill) {
    if (fill) {
      this.ctx.fillStyle = fill;
      this.ctx.fill(path, "evenodd");
    }
    this.ctx.strokeStyle = color;
    this.ctx.lineWidth = width / this.camera.scale;
    this.ctx.setLineDash(dash.map(gap => gap / this.camera.scale));
    this.ctx.stroke(path);
  }

  draw() {
    const {width, height} = this.size();
    if (!width || !height) return;
    if (!this.data.bounds) return;
    if (!this.camera) this.fit(this.data.bounds, 40);
    const {x, y, scale} = this.camera;
    const {canvas, ctx} = this;
    const density = Math.min(window.devicePixelRatio || 1, 2);
    if (canvas.width !== Math.round(width * density) || canvas.height !== Math.round(height * density)) {
      canvas.width = Math.round(width * density);
      canvas.height = Math.round(height * density);
    }
    ctx.resetTransform();
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.setTransform(scale * density, 0, 0, -scale * density,
      (width / 2 - x * scale) * density, (height / 2 + y * scale) * density);
    ctx.lineJoin = "round";
    this.stroke(this.window, "#829387", 1.15, [5, 3], "#fafbf6");
    this.stroke(this.roads, "#dce3d8", 1.4);
    if (this.drawReference) this.drawReference(this);
    for (const source of this.sources) {
      let drawn = 0;
      if (this.enabled(source)) {
        const isAlkis = source === "alkis";
        for (const {path} of this.shapes[source].values()) {
          const custom=this.baseStyles?.[source];
          this.stroke(path, custom?.color ?? (isAlkis ? "#9ba9a0" : "#6f8da28a"),
            custom ? (scale < 1 ? 0.85 : 1.15) : (scale < 1 ? 0.68 : 0.95),
            isAlkis || (!custom && scale < 0.9) ? [] : [3, 2],
            custom?.fill ?? (isAlkis ? "#a5b4a317" : undefined));
          drawn++;
        }
      }
      canvas.dataset[source + "Drawn"] = drawn;
    }
    for (const item of this.active()) {
      for (const source of this.sources) if (this.enabled(source)) {
        for (const id of item.members[source]) {
          const style=this.colors[item.status],shape=this.shapes[source].get(id);
          if(!style||!shape)continue;
          this.stroke(shape.path,style.color,style.width??(scale>1?1.15:.95),
            style.dashBySource&&source!=="alkis"?[4,3]:[],style.color+(style.fill??"29"));
        }
      }
    }
    for (const entry of this.inspected()) if (this.enabled(entry.source)) {
      const isAlkis = entry.source === "alkis";
      this.stroke(this.shapes[entry.source].get(entry.uid).path, isAlkis ? "#9a432d" : "#185987",
        entry.focused ? 3.2 : 2, isAlkis ? [] : [6, 3], entry.focused ? "#d19e4030" : undefined);
    }
    if (this.boxRect) {
      const [x0, y0, x1, y1] = this.boxRect;
      const p = new Path2D();
      this.trace(p, [[x0, y0], [x1, y0], [x1, y1], [x0, y1]], true);
      this.stroke(p, "#086756", 2, [6, 4], "#08675622");
    }
    const metres = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000].findLast(size => size * scale <= 105) ?? 1;
    this.renderScale(metres, metres * scale);
    Object.assign(canvas.dataset, {centreX: x, centreY: y, pixelsPerMetre: scale});
  }
}

window.FootprintMap = FootprintMap;

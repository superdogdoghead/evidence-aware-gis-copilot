"use strict";

(() => {
  const gis = window.DatasetGIS;
  const projects = window.GISProject;
  const el = (id) => document.getElementById(id);
  const nf = new Intl.NumberFormat("en-GB", { maximumFractionDigits: 3 });
  const fmt = (value) => gis.missing(value) ? "Missing" : typeof value === "number" ?
    (value !== 0 && Math.abs(value) < .001 ? value > 0 ? "<0.001" : ">−0.001" : nf.format(value)) :
    typeof value === "object" ? JSON.stringify(value) : String(value);
  const ramp = ["#f3d16f", "#efae53", "#e98747", "#cb5542", "#a43243", "#651f3f"];
  const palette = ["#64988d", "#d89753", "#778db9", "#a382a8", "#a8ac64", "#db7869", "#806da4", "#489eb0", "#b89a6b"];
  const blankFilter = () => ({ min: null, max: null, category: null, availability: "all", direction: 0 });
  let dataset = null, staged = null, operation = 0, selection = null, selected = null, scope = "all", page = 0;
  let layerGeneration = 0, selectionGeneration = 0, naturalRanking = null;
  let anchor = null, anchorRevision = 0, reference = null, referenceToken = null, referenceRevision = 0;
  let referenceDrawing = null, recovery = null, projectOpenTicket = 0, contextRequest = null;
  const layers = [];
  let contextTicket = 0, customContext = null;
  const contextPrompt = "Analytical map · choose an authorized WGS 84 line extract.";
  let criteria = blankFilter(), fields = [], capability = null, categories = [], profile = "generic";
  const map = window.createMapView({ select: (feature) => inspect(feature, false), onRegion: regionChanged, onAnchor: anchorChanged });

  function msg(id, text = "", error = false) {
    el(id).textContent = text;
    el(id).dataset.error = error;
  }

  async function api(endpoint, value, file) {
    const response = await fetch("/api/" + endpoint, { method: "POST",
      headers: { "X-GIS-Local": "1", "Content-Type": file ? "application/octet-stream" : "application/json",
        ...(file ? { "X-GIS-Filename": encodeURIComponent(file.name) } : {}) },
      body: file ?? JSON.stringify(value) });
    const payload = await response.json();
    if (!response.ok) throw Object.assign(new Error(payload.error), { code: payload.code });
    return payload;
  }

  function clearStage() {
    if (staged) api("discard", { token: staged.token }).catch(() => {});
    staged = null;
    el("import-form").hidden = true;
  }

  async function beginImport(fixture, file) {
    const ticket = ++operation;
    clearStage();
    msg("import-status", "Inspecting local file…");
    try {
      const response = fixture ? await api("fixture", { fixture }) : await api("upload", null, file);
      if (ticket !== operation) { api("discard", { token: response.token }).catch(() => {}); return; }
      staged = response;
      el("stage-name").textContent = staged.name;
      el("layer-choice").replaceChildren(...staged.layers.map((item) => {
        const opt = new Option(item.name + " · " + item.geometry + (item.supported ? "" : " · Unsupported"), item.name);
        opt.disabled = !item.supported;
        return opt;
      }));
      const first = staged.layers.find((item) => item.supported);
      if (first) el("layer-choice").value = fixture === "parcels" ? "Parzellen" : first.name;
      el("load-layer").disabled = !first;
      el("crs-entry").value = "";
      el("crs-help").textContent = "Leave blank to use file metadata or the standard GeoJSON longitude/latitude convention.";
      el("import-form").hidden = false;
      msg("import-status", first ? "Choose a spatial layer and open it." : "This file has no supported polygon layer.", !first);
    } catch (error) {
      if (ticket === operation) msg("import-status", error.message, true);
    }
  }

  async function loadLayer() {
    if (!staged) return;
    const ticket = ++operation;
    el("load-layer").disabled = true;
    msg("import-status", "Reading geometry and attributes…");
    try {
      const layer = await api("open", { token: staged.token, layer: el("layer-choice").value, crs: el("crs-entry").value.trim() });
      if (ticket !== operation) return;
      staged = null;
      el("import-form").hidden = true;
      if (layers.some(item => item.layer.id === layer.id) || layers.length >= 2) {
        api("analysis/remove-source", {source: layer.analysis_source}).catch(() => {});
        msg("import-status", layers.length >= 2 ? "Remove one loaded layer before importing another." : "This layer is already loaded.", true);
        return;
      }
      if (recovery) {
        const expected = recovery.layers.find(item => projects.sameLayer(item,projects.describe(layer)));
        if (!expected) {
          api("analysis/remove-source",{source:layer.analysis_source}).catch(() => {});
          msg("import-status","Source does not match this project. Check the original file, layer and CRS.",true);
          msg("project-status","Source fingerprint, layer or CRS mismatch · saved results remain historical.",true);
          return;
        }
        layers.push({layer,visible:expected.visible});
        renderLayers();
        updateRecovery();
        if (layers.length === recovery.layers.length) await finishRecovery();
        else msg("import-status","Original source verified. Select the remaining source.");
        return;
      }
      layers.push({layer, visible: true});
      if (!dataset) activate(layer);
      renderLayers();
      if (dataset !== layer) chooseReference(layer);
      msg("import-status", "Layer opened locally.");
    } catch (error) {
      if (ticket !== operation) return;
      msg("import-status", error.message, true);
      if (error.code === "crs_required") {
        el("crs-help").textContent = "Enter the verified source EPSG code. The original source is unchanged.";
        el("crs-entry").focus();
      }
    } finally { if (ticket === operation) el("load-layer").disabled = false; }
  }

  function scopeRecords() { return scope === "region" ? selection ?? [] : dataset?.features ?? []; }
  const lookup = (id) => fields.find((field) => field.key === el(id).value) ?? null;

  function options(target, values, placeholder, onKey = (f) => f.key, onLabel = (f) => f.name + (f.unit ? " · " + f.unit : "")) {
    const old = target.value;
    target.replaceChildren(...(placeholder === null ? [] : [new Option(placeholder, "")]),
      ...values.map((item, index) => new Option(onLabel(item), onKey(item, index))));
    if ([...target.options].some((option) => option.value === old)) target.value = old;
  }

  function list(target, rows) {
    target.replaceChildren();
    for (const [label, value] of rows) {
      const dt = document.createElement("dt"), dd = document.createElement("dd");
      dt.textContent = label;
      dd.textContent = value;
      target.append(dt, dd);
    }
  }

  function fillFields() {
    fields = gis.fields(dataset);
    capability = gis.capabilities(dataset);
    dataset.capabilities = capability.report.map(([label, available, detail, id]) => ({
      id, label, available, prerequisite: available ? null : detail, next_action: available ? null : detail, detail,
    }));
    const selectables = fields.filter((field) => field.kind !== "area" || dataset.quality.valid);
    options(el("style-field"), selectables, "Single colour");
    options(el("stats-field"), selectables, "Feature counts only");
    options(el("rank-field"), selectables, selectables.length ? null : "No available scalar attributes");
    options(el("energy-layer"), capability.heat, null);
    for (const item of capability.comparisons) el("energy-layer").add(new Option("Savings · " + gis.roles[item.mapping.role][0], "savings:" + item.key));
    if (dataset.capabilities.find((item) => item.id === "heat_demand_intensity").available) {
      el("energy-layer").add(new Option("Heat intensity · chosen floor area", "intensity"));
    }
    options(el("energy-comparison"), capability.comparisons, capability.comparisons.length ? null : "Requires a compatible scenario pair");
    options(el("energy-area"), capability.areas, "Choose floor-area basis", (f) => f.key, (f) => gis.roles[f.mapping.role][0] + " · " + f.name);
    el("profile").options[1].disabled = !capability.heat.length;
    if (profile === "energy" && !capability.heat.length) { profile = "generic"; el("profile").value = profile; }
    el("energy-style").hidden = el("energy-panel").hidden = profile !== "energy";
    el("capabilities").replaceChildren(...capability.report.map(([label, enabled, note]) => {
      const li = document.createElement("li"), strong = document.createElement("strong");
      strong.textContent = (enabled ? "Available · " : "Unavailable · ") + label;
      li.classList.toggle("disabled-capability", !enabled);
      li.append(strong, note);
      return li;
    }));
  }

  function loadMapContext(layer) {
    if (layer?.layer !== "cmab_buildings") return;
    contextRequest ??= fetch("/beijing-context.json").then(response => response.ok ? response.json() : null)
      .catch(() => null);
    contextRequest.then(context => {
      if (dataset !== layer || customContext || !context || context.source_sha256 !== layer.provenance.fingerprint_sha256 ||
          context.display_crs !== layer.provenance.display_crs) return;
      map.context(context.paths, "Local Beijing snapshot", {kind:"osm_verified"});
    });
  }

  function clearLocalContext() {
    contextTicket++;
    customContext = null;
    el("context-clear").hidden = true;
    msg("context-status", contextPrompt);
    if (dataset) {
      map.context(null, (dataset.source_attribution?.label ?? dataset.layer) + " · local layer · no basemap");
      loadMapContext(dataset);
    }
  }

  async function importLocalContext(file) {
    const layer = dataset, ticket = ++contextTicket;
    if (!layer?.provenance.display_extent) return;
    if (!/\.(?:geojson|json)$/i.test(file.name)) {
      return msg("context-status", "Choose a local GeoJSON file.", true);
    }
    const declared = {kind:el("context-origin").value, label:el("context-credit").value.trim()};
    msg("context-status", "Preparing offline road and waterway context…");
    try {
      const response = await fetch("/api/context/local", {method:"POST",
        headers:{"X-GIS-Local":"1", "X-GIS-Source":layer.analysis_source, "Content-Type":"application/octet-stream"},
        body:file});
      const result = await response.json();
      if (ticket !== contextTicket || dataset !== layer) return;
      if (!response.ok) throw new Error(result.error);
      if (result.source !== layer.analysis_source) return;
      const provenance = result.provenance ?? declared;
      let label = provenance.label;
      if (provenance.kind === "fictional") {
        label = "Fictional map context" + (result.provenance || !label ? "" : " · " + label);
      } else if (provenance.kind === "local") {
        label = "Local context · " + (label || "source unverified");
      }
      customContext = {paths:result.paths, label, provenance};
      map.context(customContext.paths, customContext.label, customContext.provenance);
      el("context-clear").hidden = false;
      msg("context-status", "Local context active: " + file.name);
    } catch (error) {
      if (ticket === contextTicket && dataset === layer) msg("context-status", error.message, true);
    }
  }

  el("context-choose").onclick = () => el("context-file").click();
  el("context-file").onchange = () => {
    const file = el("context-file").files[0];
    el("context-file").value = "";
    if (file) importLocalContext(file);
  };
  el("context-clear").onclick = clearLocalContext;

  function activate(layer, mappingChanged = false, previousReference = reference) {
    const contextChanged = dataset !== layer;
    natural.clear();
    layerGeneration++;
    selectionGeneration = 0;
    dataset = layer;
    anchor = null;
    map.anchor(null);
    el("anchor-status").hidden = true;
    if (mappingChanged) review.mappingChanged();
    else review.clear();
    selection = selected = null;
    scope = "all";
    profile = "generic";
    el("profile").value = profile;
    el("dataset-controls").hidden = !layer;
    el("local-context-controls").hidden = !layer?.provenance.display_extent;
    if (contextChanged) {
      contextTicket++;
      customContext = null;
      el("context-clear").hidden = true;
      el("context-origin").value = "local";
      el("context-credit").value = "";
      msg("context-status", contextPrompt);
    }
    if (layer) {
      layer.mappings = Object.assign(Object.create(null), layer.mappings);
      for (const id of ["style-field", "stats-field", "rank-field", "energy-layer", "energy-comparison", "energy-area"]) el(id).replaceChildren();
      el("dataset-name").textContent = layer.name;
      el("dataset-name").title = layer.name;
      el("dataset-meta").textContent = layer.layer + " · " + layer.format + " · " + fmt(layer.features.length) + " features";
      el("footer-crs").textContent = (layer.provenance.source_crs || "Source CRS") + " → local equal-area metres";
      el("map-credit").textContent = (layer.source_attribution?.label ?? layer.layer) + " · local layer · no basemap";
      el("request-sum").checked = false;
      fillFields();
      resetFilters();
    } else {
      el("footer-crs").textContent = "Local spatial workbench";
      el("map-credit").textContent = "Local data only";
    }
    map.load(layer);
    if (customContext) map.context(customContext.paths, customContext.label, customContext.provenance);
    else loadMapContext(layer);
    if (layer) {
      map.primaryVisibility(layers.find(item => item.layer === layer)?.visible !== false);
      anchorChanged(null);
    }
    const binding = chooseReference(previousReference === layer ? layers.find(item => item.layer !== layer)?.layer ?? null : previousReference);
    showTab("ask");
    if (layer) updateStyle();
    render();
    return binding;
  }

  function renderLayers() {
    el("layer-stack").hidden = !layers.length;
    const label = item => item.layer.layer + " · " + fmt(item.layer.features.length);
    el("primary-layer").replaceChildren(...layers.map(item => new Option(label(item), item.layer.analysis_source)));
    el("primary-layer").value = dataset?.analysis_source ?? "";
    el("reference-layer").replaceChildren(new Option("No reference layer", ""), ...layers
      .filter(item => item.layer !== dataset).map(item => new Option(label(item), item.layer.analysis_source)));
    el("reference-layer").value = reference?.analysis_source ?? "";
    el("primary-layer").disabled = el("reference-layer").disabled = Boolean(recovery);
    el("layer-list").replaceChildren(...layers.map(item => {
      const row = document.createElement("div");
      const label = document.createElement("label");
      const checkbox = document.createElement("input");
      checkbox.type = "checkbox";
      checkbox.checked = item.visible;
      checkbox.onchange = () => {
        item.visible = checkbox.checked;
        if (item.layer === dataset) map.primaryVisibility(item.visible);
        if (item.layer === reference) map.referenceVisibility(item.visible);
      };
      label.append(checkbox, " Show " + item.layer.layer);
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "text-button";
      remove.disabled = Boolean(recovery);
      remove.textContent = "Remove";
      remove.setAttribute("aria-label", "Remove " + item.layer.layer);
      remove.onclick = () => removeLayer(item);
      row.append(label, " ", remove);
      return row;
    }));
    el("layer-colours").hidden = !reference;
  }

  async function chooseReference(layer) {
    const revision = ++referenceRevision;
    reference = layer && layer !== dataset && layers.some(item => item.layer === layer) ? layer : null;
    referenceToken = referenceDrawing = null;
    natural.clear();
    map.reference(null);
    renderLayers();
    if (!dataset) return;
    if (reference) msg("layer-status", "Preparing reference geometry…");
    else msg("layer-status");
    try {
      const binding = await api("analysis/reference", {source: dataset.analysis_source,
        reference: reference?.analysis_source ?? null, revision});
      if (revision !== referenceRevision) return;
      referenceToken = binding.reference;
      if (referenceToken) {
        referenceDrawing = binding.drawing;
        const floodplain = reference.layer === "nyc_floodplain_2050s" && reference.source_attribution;
        map.reference(referenceDrawing, layers.find(item => item.layer === reference)?.visible !== false,
          floodplain ? "floodplain" : "");
        msg("layer-status", "Reference ready. Visibility does not affect analysis.");
      }
    } catch (error) {
      if (revision !== referenceRevision) return;
      reference = null;
      renderLayers();
      msg("layer-status", error.message, true);
    }
  }

  function removeLayer(item) {
    const index = layers.indexOf(item);
    if (index < 0) return;
    layers.splice(index, 1);
    api("analysis/remove-source", {source: item.layer.analysis_source}).catch(() => {});
    if (item.layer === dataset) activate(layers[0]?.layer ?? null);
    else if (item.layer === reference) chooseReference(null);
    else renderLayers();
  }

  function showTab(next) {
    for (const button of document.querySelectorAll("[data-tab]")) button.setAttribute("aria-pressed", button.dataset.tab === next);
    for (const id of ["summary", "results", "details", "ask"]) el(id).hidden = id !== next || (!dataset && id !== "ask");
    el("manual-scope").hidden = next !== "summary" && next !== "results";
  }

  async function anchorChanged(point) {
    if (!dataset) return;
    const source = dataset.analysis_source, layer = layerGeneration, revision = ++anchorRevision;
    const currentPoint = () => revision === anchorRevision && layer === layerGeneration;
    anchor = null;
    natural.clear();
    map.anchor(point);
    el("anchor-status").hidden = !point;
    msg("anchor-status", point ? "Setting analysis point…" : "");
    try {
      const response = await api("analysis/anchor", {source, point, revision});
      if (!currentPoint()) return;
      anchor = response.anchor;
      natural.clear();
      if (anchor) msg("anchor-status", "Analysis point set. Use the blue marker for distance questions.");
    } catch (error) {
      if (!currentPoint()) return;
      map.anchor(null);
      msg("anchor-status", error.message, true);
    }
  }

  function regionChanged(box) {
    if (!dataset) return;
    natural.clear();
    selectionGeneration++;
    selection = box ? gis.region(dataset.features, box) : null;
    scope = box ? "region" : "all";
    page = 0;
    render();
  }

  function render() {
    el("scope-all").setAttribute("aria-pressed", scope === "all");
    el("scope-region").setAttribute("aria-pressed", scope === "region");
    el("scope-region").disabled = el("clear-region").disabled = selection === null;
    el("select-mode").disabled = el("anchor-mode").disabled = !dataset?.quality.valid;
    if (!dataset) return;
    renderSummary();
    renderResults();
    renderDetails();
  }

  function renderSummary() {
    const inventory = scopeRecords(), field = lookup("stats-field");
    const regional = scope === "region";
    el("scope-title").textContent = regional ? "Selected region statistics" : "Full layer statistics";
    el("scope-note").textContent = regional ? "Intersecting valid polygons count once, including boundary touches. Values use whole features." :
      "All records in the layer. Rank and filter results use a separate population.";
    el("total-features").textContent = fmt(dataset.features.length);
    el("selected-count").textContent = fmt(selection?.length ?? 0);
    el("scope-count").textContent = fmt(inventory.length);
    el("request-sum").disabled = !field?.additive;
    if (!field?.additive) el("request-sum").checked = false;
    el("sum-note").textContent = field?.additive ? "Uses the confirmed additive definition." : "Sum requires a confirmed additive metric.";
    const sums = el("request-sum").checked;
    const result = gis.stats(inventory, field, dataset, sums);
    const unit = field?.unit ? " (" + field.unit + ")" : "";
    const stats = field ? [["Valid values", fmt(result.valid)], ["Missing values", fmt(result.missing)]] : [];
    if (field?.type === "number") stats.push(["Minimum" + unit, fmt(result.min)], ["Maximum" + unit, fmt(result.max)], ["Mean" + unit, fmt(result.mean)]);
    if (sums) stats.push(["Sum" + unit, fmt(result.sum)]);
    list(el("stats-values"), stats);
    if (profile !== "energy") return;
    const alternative = capability.comparisons.find((f) => f.key === el("energy-comparison").value);
    const comparison = alternative ? gis.compare(inventory, dataset, alternative) : null;
    list(el("energy-values"), comparison ? [
      ["Paired features", fmt(comparison.eligible_buildings)], ["Missing pair", fmt(inventory.length - comparison.eligible_buildings)],
      ["Existing (GWh/a)", fmt(comparison.baseline_gwh_a)], ["Alternative (GWh/a)", fmt(comparison.comparison_gwh_a)],
      ["Modelled savings (GWh/a)", fmt(comparison.savings_gwh_a)], ["Savings (%)", fmt(comparison.savings_percent)],
    ] : []);
    const floor = capability.areas.find((f) => f.key === el("energy-area").value);
    const styled = lookup("energy-layer") ?? capability.byRole.get("existing") ?? capability.heat[0];
    if (floor && styled) {
      const result = gis.intensity(inventory, dataset, styled, floor);
      el("energy-intensity").textContent = styled.name + " ÷ " + gis.roles[floor.mapping.role][0] + " · " + fmt(result.value) +
        " kWh/(m²·a) · " + fmt(result.eligible) + " eligible";
    } else el("energy-intensity").textContent = "Choose a confirmed gross or heated floor area to calculate intensity.";
  }

  function updateStyle() {
    const rows = [], all = dataset.features, from = (field) => (feature) => gis.valueOf(feature, field, dataset);
    let styleField = lookup("style-field"), getter = from(styleField), energy = profile === "energy";
    let title = styleField?.name ?? "Polygon features", unit = styleField?.unit ?? "", note = "Local polygons on a projected metre grid.";
    let type = styleField?.type ?? null, breaks = null;
    if (energy) {
      const key = el("energy-layer").value;
      styleField = lookup("energy-layer");
      const alternative = capability.comparisons.find((f) => "savings:" + f.key === key);
      title = styleField?.name ?? (alternative ? "Scenario savings" : "Heat intensity");
      unit = "MWh/a";
      type = "number";
      breaks = [10, 25, 50, 100, 200];
      note = "Fixed classes shared across annual heat scenarios.";
      if (alternative) {
        getter = (f) => {
          const b = gis.valueOf(f, capability.byRole.get("existing"), dataset), a = gis.valueOf(f, alternative, dataset);
          return b === null || a === null ? null : b - a;
        };
        note = "Existing minus the selected alternative. A negative value means higher demand.";
      } else if (key === "intensity") {
        const area = capability.areas.find((f) => f.key === el("energy-area").value) ?? null;
        const heat = capability.byRole.get("existing") ?? capability.heat[0];
        getter = (f) => {
          const gfa = gis.valueOf(f, area, dataset), value = gis.valueOf(f, heat, dataset);
          return gfa > 0 && value !== null ? 1000 * value / gfa : null;
        };
        unit = "kWh/(m²·a)";
        breaks = [30, 60, 100, 150, 200];
        note = area ? "Uses " + gis.roles[area.mapping.role][0] + "." : "Choose the intensity area basis in Spatial analysis.";
      } else getter = from(styleField);
    }
    if (type === "number" && !breaks) {
      const { min, max } = gis.stats(all, styleField, dataset);
      breaks = min === null || min === max ? [] : Array.from({ length: 5 }, (_, i) => min + (max / 6 - min / 6) * (i + 1));
      note = "Six equal-width classes from full-layer minimum to maximum. Zero has a separate symbol.";
    }
    let classify;
    if (type === "number") {
      for (let i = 0; i <= breaks.length; i++) rows.push([ramp[i], !breaks.length ? "Numeric value" :
        i === 0 ? (energy ? ">0 to " : "≤ ") + fmt(breaks[0]) : i === breaks.length ? "> " + fmt(breaks[i - 1]) : "> " + fmt(breaks[i - 1]) + " to " + fmt(breaks[i])]);
      if (energy && el("energy-layer").value.startsWith("savings:")) rows.push(["#4b79a3", "Negative savings"]);
      rows.push(["#4d9ea7", "Zero"], ["missing", "Missing"]);
      classify = (f) => {
        const n = getter(f);
        if (gis.missing(n)) return "missing";
        if (n === 0) return "#4d9ea7";
        if (energy && n < 0) return "#4b79a3";
        const index = breaks.findIndex((limit) => n <= limit);
        return ramp[index < 0 ? breaks.length : index];
      };
    } else if (type) {
      const ordered = sortedValues(all, getter);
      const groups = new Map(ordered.slice(0, palette.length).map((value, i) => [value, palette[i]]));
      for (const [value, colour] of groups) rows.push([colour, fmt(value)]);
      if (ordered.length > palette.length) rows.push(["#9da99c", "Other categories"]);
      rows.push(["missing", "Missing"]);
      note = "Categories are ordered by value. Up to nine are shown individually.";
      classify = (f) => gis.missing(getter(f)) ? "missing" : groups.get(getter(f)) ?? "#9da99c";
    } else {
      rows.push(["#648ba1", "Polygon"]);
      classify = () => "#648ba1";
    }
    if (dataset.quality.invalid) rows.push(["#ab412e", "Invalid geometry · excluded from spatial analysis"]);
    const counts = new Map();
    for (const f of all) if (f.geometry_status === "valid") { const colour = classify(f); counts.set(colour, (counts.get(colour) ?? 0) + 1); }
    el("legend-title").textContent = title;
    el("legend-unit").textContent = unit;
    el("legend-note").textContent = note;
    el("legend").replaceChildren(...rows.map(([colour, label]) => {
      const li = document.createElement("li"), swatch = document.createElement("span"), text = document.createElement("span"), count = document.createElement("small");
      swatch.className = colour === "missing" ? "swatch missing" : "swatch";
      if (colour !== "missing") swatch.style.backgroundColor = colour;
      text.textContent = label;
      count.textContent = fmt(colour === "#ab412e" ? dataset.quality.invalid : counts.get(colour) ?? 0);
      li.append(swatch, text, count);
      return li;
    }));
    map.style(classify);
  }

  function sortedValues(records, get) {
    return [...new Set(records.map(get).filter((value) => gis.scalar(value) && !gis.missing(value)))].sort((a, b) => String(a).localeCompare(String(b), "en"));
  }

  function filterControls() {
    const field = lookup("rank-field");
    el("rank-range").hidden = field?.type !== "number";
    el("category-filter").hidden = !field || field.type === "number";
    el("rank-order").options[1].disabled = el("rank-order").options[2].disabled = field?.type !== "number";
    categories = field && field.type !== "number" ? gis.categoryCounts(dataset.features, field, dataset).map(({value}) => value) : [];
    options(el("rank-category"), categories, "All categories", (_, i) => i, fmt);
  }

  function resetFilters() {
    criteria = blankFilter();
    page = 0;
    el("range-min").value = el("range-max").value = el("rank-category").value = "";
    el("rank-order").value = "0";
    el("rank-status").value = "all";
    msg("results-status");
    filterControls();
  }

  function renderResults() {
    const field = lookup("rank-field");
    const scopeName = scope === "region" ? "Selected rectangle" : "Full layer";
    const source = scopeRecords();
    const active = criteria.min !== null || criteria.max !== null || criteria.category !== null || criteria.availability !== "all";
    const matches = active && field ? gis.filter(source, field, dataset, criteria) : source;
    const ranked = criteria.direction && field?.type === "number" ? gis.rank(matches, field, dataset, criteria.direction).slice(0, 10) : null;
    const length = ranked?.length ?? matches.length;
    el("results-scope").textContent = scopeName + " · " + fmt(matches.length) + " matching of " + fmt(source.length) +
      (ranked ? " · " + length + " ranked" : "");
    const start = page * 10, end = Math.min(start + 10, length);
    const rows = ranked ?? matches.slice(start, end).map((feature) => ({ feature, value: gis.valueOf(feature, field, dataset) }));
    const container = el("results-list");
    container.start = start + 1;
    container.replaceChildren(...rows.map(({ feature, value }) => {
      const li = document.createElement("li"), button = document.createElement("button"), name = document.createElement("strong"), val = document.createElement("span");
      button.type = "button";
      button.dataset.key = feature.key;
      if (selected === feature) button.setAttribute("aria-current", "true");
      name.textContent = featureLabel(feature);
      val.className = "rank-value";
      val.textContent = field ? fmt(value) + (value !== null && field.unit ? " " + field.unit : "") : feature.geometry_status;
      button.append(name, val);
      button.onclick = () => inspect(feature, true);
      li.append(button);
      return li;
    }));
    el("results-pages").hidden = length <= 10;
    el("page-info").textContent = (start + 1) + "–" + end + " of " + fmt(length);
    el("page-prev").disabled = page === 0;
    el("page-next").disabled = end >= length;
    const normalRanking = ranked ? ranked.map(({feature}) => feature) : [];
    map.results(naturalRanking ? null : active ? new Set(matches.map((f) => f.key)) : null, naturalRanking ?? normalRanking);
  }

  function featureLabel(f) {
    const id = capability.byRole.get(profile === "energy" ? "building_id" : "feature_id");
    return id ? fmt(gis.valueOf(f, id, dataset)) : f.source_id !== null && f.source_id !== undefined ? "Feature " + fmt(f.source_id) : "Feature " + f.key.split(":").at(-1);
  }

  function inspect(feature, focus) {
    selected = feature;
    map.selected(feature, focus);
    if (feature) showTab("details");
    renderDetails();
    for (const button of el("results-list").querySelectorAll("button")) {
      if (button.dataset.key === selected?.key) button.setAttribute("aria-current", "true");
      else button.removeAttribute("aria-current");
    }
  }

  function renderDetails() {
    const f = selected;
    el("feature-status").textContent = f ? featureLabel(f) + " · " + (f.warning ?? "Valid geometry") : "Select a feature on the map or in the results.";
    el("raw-title").hidden = el("mapped-title").hidden = !f;
    list(el("feature-provenance"), f ? [["Internal ID", f.key], ["Source feature ID", fmt(f.source_id)], ["Projected area", fmt(f.area_m2) + (f.area_m2 === null ? "" : " m²")],
      ["Source layer", dataset.layer], ["Source CRS", dataset.provenance.source_crs]] : []);
    list(el("feature-raw"), f ? dataset.fields.map(({ name }) => [name, fmt(Object.hasOwn(f.attributes, name) ? f.attributes[name] : null)]) : []);
    el("feature-mapped").replaceChildren(...(f ? fields.filter((item) => item.mapping).map((field) => {
      const m = field.mapping;
      const card = document.createElement("p");
      card.className = "mapped-card";
      const raw = Object.hasOwn(f.attributes, field.name) ? f.attributes[field.name] : null;
      card.textContent = gis.roles[m.role][0] + " · " + field.name + " · " + fmt(raw) + (m.original_unit ? " " + m.original_unit : "") +
        " → " + fmt(gis.valueOf(f, field, dataset)) + (m.unit ? " " + m.unit : "") + " · " + m.rule + " · " + m.method + " · " + m.source +
        (m.basis ? " · Basis " + m.basis : "") + (m.review ? " · Confirmed from " +
          (m.review.suggestion_transport === "mock" ? "a mocked suggestion" :
            ({ rule: "local rules", ai: "a provider suggestion", test: "a local contract test", user: "manual review" })[m.review.suggestion_method]) : "");
      return card;
    }) : []));
  }

  function showDialog(title) {
    el("dialog-title").textContent = title;
    const content = el("dialog-content");
    content.replaceChildren();
    if (!el("dataset-dialog").open) el("dataset-dialog").showModal();
    return content;
  }

  function table(parent, header, rows) {
    const wrap = document.createElement("div");
    wrap.className = "table-wrap";
    const t = document.createElement("table");
    t.className = "quality-table";
    const h = t.createTHead().insertRow();
    for (const name of header) { const th = document.createElement("th"); th.scope = "col"; th.textContent = name; h.append(th); }
    const body = t.createTBody();
    for (const row of rows) {
      const tr = body.insertRow();
      for (const value of row) tr.insertCell().textContent = value;
    }
    wrap.append(t);
    parent.append(wrap);
  }

  function quality() {
    const content = showDialog("Data quality report");
    const p = document.createElement("p");
    p.textContent = fmt(dataset.quality.valid) + " valid · " + fmt(dataset.quality.invalid) + " invalid · " + fmt(dataset.quality.empty) +
      " empty geometries. Invalid and empty features remain in the layer and attributes. They are excluded from spatial selection and area measurements.";
    content.append(p);
    table(content, ["Attribute", "Detected type", "Missing", "Duplicate scalar records", "Unique candidate", "Numeric range"],
      dataset.fields.map((f) => [f.name, f.type, fmt(f.missing), fmt(f.duplicate_records), f.unique_candidate ? "Yes" : "—",
        f.range ? f.range.map(fmt).join(" to ") : "—"]));
    const issues = dataset.features.filter((f) => f.warning).slice(0, 10);
    if (issues.length) table(content, ["Feature key (first 10 issues)", "Geometry status", "Warning"], issues.map((f) => [f.key, f.geometry_status, f.warning]));
  }

  function information() {
    const content = showDialog("Dataset information");
    const descriptor = document.createElement("dl");
    descriptor.className = "detail-grid";
    const p = dataset.provenance;
    list(descriptor, [["Dataset", dataset.name], ["Layer", dataset.layer], ["Format", dataset.format], ["Feature count", fmt(dataset.features.length)],
      ["Geometry types", Object.entries(dataset.geometry_types).map(([name, count]) => name + " " + fmt(count)).join(" · ") || "No displayable geometry"],
      ["Source CRS", p.source_crs + " · " + p.crs_authority], ["Source extent (XY)", p.source_extent?.map(fmt).join(", ") ?? "Unavailable"],
      ["Display CRS", p.display_crs], ["Analysis CRS", p.analysis_crs], ["Transformation", p.method], ["Limitations", p.limitations],
      ["Source SHA-256", p.fingerprint_sha256], ["Dataset contract", dataset.schema_version + " · revision " + dataset.revision]]);
    content.append(descriptor);
    const names = dataset.fields.map((f) => f.name);
    table(content, ["Original attributes · first five features", ...names], dataset.features.slice(0, 5).map((f) =>
      [featureLabel(f), ...names.map((name) => fmt(Object.hasOwn(f.attributes, name) ? f.attributes[name] : null))]));
  }

  function mappingDialog(initial, candidate = null) {
    const content = showDialog("Field mapping");
    const layout = document.createElement("div");
    layout.className = "mapping-layout";
    layout.innerHTML = `
      <div>
        <h3>Confirm a semantic role</h3>
        <p class="scope-note" id="mapping-origin">Suggestions are optional. Original attributes stay unchanged.</p>
        <label class="control-label" for="mapping-field">Original field</label><select id="mapping-field"></select>
        <label class="control-label" for="mapping-role">Semantic role</label><select id="mapping-role"></select>
        <p id="mapping-suggestion" class="scope-note"></p><p id="mapping-definition" class="mapping-definition" hidden></p>
        <label id="mapping-definition-input" class="control-label" for="mapping-custom">Metric definition</label><input id="mapping-custom" placeholder="E.g. count of residents">
        <div id="mapping-unit-wrap"><label class="control-label" for="mapping-unit">Original unit</label><select id="mapping-unit"></select><p class="scope-note" id="mapping-target"></p></div>
        <div id="mapping-unit-text-wrap"><label class="control-label" for="mapping-unit-text">Attribute unit (optional)</label><input id="mapping-unit-text"></div>
        <label class="control-label" for="mapping-source">Data source or declaration</label><input id="mapping-source" placeholder="E.g. fictional scenario worksheet">
        <label class="control-label" for="mapping-method">How the value was produced</label><select id="mapping-method"><option value="unknown">Unknown</option><option value="measured">Measured</option><option value="estimated">Estimated</option><option value="modelled">Modelled</option></select>
        <div id="mapping-basis-wrap"><label class="control-label" for="mapping-basis">Comparison basis or denominator</label><input id="mapping-basis" placeholder="E.g. same scope, method and year"><p class="scope-note">Scenario pairs must share the same declared basis and method.</p></div>
        <label class="checkbox" id="mapping-confirm-wrap"><input type="checkbox" id="mapping-confirm"> Confirm the definition, original unit, normalized unit and provenance.</label>
        <label class="checkbox" id="mapping-add-wrap"><input type="checkbox" id="mapping-add"> Declare this quantity additive across whole features.</label>
        <div class="filter-actions"><button class="action-button" type="button" id="save-mapping">Save mapping</button>
          <button class="text-button" type="button" id="back-to-review">Back to suggestions</button></div>
        <p class="scope-note" role="status" id="mapping-message"></p>
      </div>
      <div><h3>Confirmed fields</h3><div id="mapped-fields" class="mapping-list"></div>
      <p class="scope-note">Unmapped fields remain available for suitable general GIS operations. Editing a mapping clears selections and active results.</p></div>`;
    content.append(layout);
    const field = el("mapping-field"), role = el("mapping-role");
    options(field, dataset.fields, "Select a source field", (x) => x.name, (x) => x.name + " · " + x.type);
    options(role, Object.entries(gis.roles), "Unmapped", ([key]) => key, ([, def]) => def[0]);
    field.value = initial ?? "";
    el("back-to-review").onclick = () => review.show();
    function renderUnits() {
      const dimension = gis.roles[role.value]?.[1];
      const units = gis.conversions[dimension];
      el("mapping-unit-wrap").hidden = el("mapping-confirm-wrap").hidden = !units;
      el("mapping-definition").hidden = !gis.definitions[role.value];
      el("mapping-definition").textContent = gis.definitions[role.value] ?? "";
      el("mapping-basis-wrap").hidden = dimension !== "demand" && dimension !== "intensity";
      el("mapping-add-wrap").hidden = role.value !== "numeric";
      el("mapping-custom").hidden = el("mapping-definition-input").hidden = el("mapping-unit-text-wrap").hidden = Boolean(units);
      options(el("mapping-unit"), Object.keys(units ?? {}), "Select original unit", (x) => x, (x) => x);
      updateTarget();
    }
    function updateTarget() {
      const result = gis.conversions[gis.roles[role.value]?.[1]]?.[el("mapping-unit").value];
      el("mapping-target").textContent = result ? "Normalized unit · " + result[0] + " · multiply by " + result[1] : "Choose a unit to preview the conversion.";
    }
    function updateField() {
      const item = Object.hasOwn(dataset.mappings, field.value) ? dataset.mappings[field.value] : null;
      const offered = field.value === initial ? candidate : null;
      const metadata = dataset.field_declarations?.[field.value];
      const inspected = dataset.fields.find((meta) => meta.name === field.value);
      const suggestion = inspected ? MappingSuggestions.suggestField({ field: field.value, type: inspected.type,
        identifier_candidate: inspected.unique_candidate, description: metadata?.description ?? "", unit: metadata?.unit ?? null }) : null;
      const hint = suggestion?.candidate_role;
      role.value = item?.role ?? offered?.candidate_role ?? "";
      el("mapping-origin").textContent = item ? "Validated mapping. Save explicitly to replace it." :
        offered ? "Suggested draft. Confirm the definition and units before saving." : "Manual mapping. Original attributes stay unchanged.";
      el("mapping-suggestion").textContent = hint ? "Suggested role · " + gis.roles[hint][0] : field.value ? "No confirmed suggestion. Choose a role if its meaning is known." : "";
      el("mapping-method").value = item?.method ?? "unknown";
      el("mapping-source").value = item?.source ?? "";
      el("mapping-basis").value = item?.basis ?? "";
      el("mapping-custom").value = item?.definition ?? metadata?.description ?? offered?.evidence_definition ?? "";
      el("mapping-unit-text").value = item?.original_unit ?? "";
      el("mapping-confirm").checked = false;
      el("mapping-add").checked = item?.additive ?? false;
      renderUnits();
      el("mapping-unit").value = item?.original_unit ?? offered?.candidate_unit ?? metadata?.unit ?? "";
      updateTarget();
    }
    field.onchange = updateField;
    role.onchange = () => { el("mapping-confirm").checked = false; renderUnits(); };
    el("mapping-unit").onchange = () => { el("mapping-confirm").checked = false; updateTarget(); };
    el("save-mapping").onclick = () => {
      if (!field.value) return msg("mapping-message", "Choose an original field.", true);
      try {
        if (!role.value) {
          if (!Object.hasOwn(dataset.mappings, field.value)) return msg("mapping-message", "This field is already unmapped.");
          delete dataset.mappings[field.value];
        } else {
          const dimension = gis.roles[role.value][1];
          const withUnits = Boolean(gis.conversions[dimension]);
          const metadata = dataset.field_declarations?.[field.value];
          const offered = initial === field.value ? candidate : null;
          if (withUnits || el("mapping-add").checked) {
            MappingSuggestions.checkDeclaration(field.value, metadata?.description, role.value);
          }
          const mapped = gis.mapped(dataset, field.value, { role: role.value,
            unit: el(withUnits ? "mapping-unit" : "mapping-unit-text").value.trim(), source: el("mapping-source").value,
            definition: el("mapping-custom").value, method: el("mapping-method").value,
            basis: el("mapping-basis").value, confirmed: el("mapping-confirm").checked, additive: !withUnits && role.value === "numeric" && el("mapping-add").checked });
          const previous = dataset.mappings[field.value];
          const cited = offered?.evidence_pack_version ? offered :
            previous?.role === mapped.role ? previous.review : null;
          dataset.mappings[field.value] = { ...mapped, review: {
            source_field: field.value, source_definition: metadata?.description || offered?.evidence_definition ||
              cited?.source_definition || null,
            ...(cited?.evidence_pack_version ? { evidence_pack_version: cited.evidence_pack_version,
              evidence_refs: [...cited.evidence_refs] } : {}),
            declared_unit: metadata?.unit || null, suggestion_method: offered?.method ?? "user",
            suggestion_transport: offered?.transport ?? null,
            proposed_role: offered?.candidate_role ?? null, confirmed_role: mapped.role, normalized_unit: mapped.unit,
            conversion_rule: mapped.rule, clarification: metadata?.description || null,
            limitations: [offered?.clarification, dimension === "demand" ? "User declares scenario scope and comparability." : null].filter(Boolean),
            dataset_id: dataset.id, mapping_revision: dataset.revision + 1, metadata_revision: dataset.metadata_revision ?? 0,
          } };
        }
        dataset.revision++;
        activate(dataset, true);
        mappingDialog(field.value);
        msg("mapping-message", "Mapping revision saved. Spatial and filter results cleared.");
      } catch (error) { msg("mapping-message", error.message, true); }
    };
    const confirmed = Object.entries(dataset.mappings);
    el("mapped-fields").replaceChildren(...confirmed.map(([name, m]) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "secondary-action";
      button.textContent = name + " → " + gis.roles[m.role][0] + (m.unit ? " · " + m.unit : "");
      button.onclick = () => { field.value = name; updateField(); };
      return button;
    }));
    if (!confirmed.length) el("mapped-fields").textContent = "No field mappings confirmed.";
    updateField();
  }

  const natural = window.NaturalAnalysis.createPanel({
    current: () => !recovery && dataset && {dataset, selection, anchor, anchorRevision, reference, referenceToken, referenceRevision, snapshot: [layerGeneration, selectionGeneration, dataset.metadata_revision ?? 0].join(":")},
    api, format: fmt, inspect, featureLabel, spatialOverlay: result => map.spatialResult(result),
    referenceDrawing: () => referenceDrawing, sourceNeeded: () => Boolean(recovery), openAssistant: () => showTab("ask"),
    highlight(ranked) {
      if (ranked === naturalRanking) return;
      naturalRanking = ranked;
      if (dataset) renderResults();
    },
  });
  const review = window.createMappingReview({ currentDataset: () => dataset, dialog: showDialog, edit: mappingDialog });
  function updateRecovery() {
    el("project-recovery").hidden = !recovery;
    el("project-sources").replaceChildren(...(recovery?.layers ?? []).map(expected => {
      const row = document.createElement("li"), details = document.createElement("small");
      row.textContent = expected.name;
      const verified = layers.some(({layer}) => projects.sameLayer(expected,projects.describe(layer)));
      row.dataset.verified = String(verified);
      details.textContent = expected.layer + " · " + expected.source_crs + " · " + (verified ? "Verified" : "Original file needed");
      row.append(details);
      return row;
    }));
    el("project-rebind").hidden = !recovery || layers.length !== recovery.layers.length;
  }

  async function finishRecovery() {
    const saved = recovery;
    if (!saved || layers.length !== saved.layers.length) return;
    const find = id => layers.find(({layer}) => layer.id === id)?.layer ?? null;
    msg("project-status","Verifying the original layer roles…");
    el("project-rebind").disabled = true;
    try {
      await activate(find(saved.primary),false,find(saved.reference));
      if (recovery !== saved) return;
      if (saved.reference !== null && !referenceToken) {
        activate(null,false,null);
        msg("project-status","Original files verified. The reference layer could not be prepared. Retry the binding.",true);
        return;
      }
      recovery = null;
      renderLayers();
      updateRecovery();
      const rebound = natural.rebindProject();
      natural.clear();
      msg("import-status","Original layers opened locally.");
      msg("project-status","Sources verified · " + rebound + " saved results available on the live map.");
    } finally { el("project-rebind").disabled = false; }
  }

  function replaceProject(saved) {
    operation++;
    clearStage();
    for (const {layer} of layers) api("analysis/remove-source",{source:layer.analysis_source}).catch(() => {});
    layers.length = 0;
    recovery = saved.layers.length ? {layers:saved.layers,primary:saved.primary,reference:saved.reference} : null;
    activate(null,false,null);
    natural.restoreProject(saved.research,saved.report);
    showTab("ask");
    el("project-title").value = saved.title;
    msg("import-status");
    updateRecovery();
    msg("project-status", recovery ? "Project opened · original source files needed." :
      saved.research.entries.length ? "Project opened · saved results are historical." : "Import a layer to start research.");
  }

  async function openProject(readFile) {
    const ticket = ++projectOpenTicket;
    try {
      const saved = await projects.read(await readFile());
      if (ticket !== projectOpenTicket) return;
      if ((layers.length || natural.projectState().research.entries.length) &&
          !window.confirm("Replace the open project? Save your current work first if you need it.")) return;
      replaceProject(saved);
    } catch (error) {
      if (ticket === projectOpenTicket) msg("project-status",error.message,true);
    }
  }

  for (const button of document.querySelectorAll("[data-city-demo]")) {
    button.onclick = () => openProject(async () => {
      const response = await fetch("/api/demo/" + button.dataset.cityDemo);
      if (!response.ok) throw new Error("The local demonstration project is unavailable.");
      return response.blob();
    });
  }

  el("project-open").onclick = () => el("project-file").click();
  el("project-file").onchange = async () => {
    const file = el("project-file").files[0];
    el("project-file").value = "";
    if (file) await openProject(() => file);
  };
  el("project-rebind").onclick = finishRecovery;
  el("project-new").onclick = () => {
    if ((layers.length || natural.projectState().research.entries.length) &&
        !window.confirm("Start a new project? Save your current work first if you need it.")) return;
    projectOpenTicket++;
    replaceProject({title:"",layers:[],research:{entries:[],turns:[],selected:"",wide:false},
      report:{title:"",maps:true,technical:false,results:[],explanations:[]}});
  };
  el("project-save").onclick = async () => {
    const button = el("project-save");
    button.disabled = true;
    try {
      const state = natural.projectState();
      if (!layers.length && !recovery && !state.research.entries.length) throw new Error("Import a layer before saving a project.");
      const references = recovery?.layers ?? layers.map(({layer,visible}) => ({...projects.describe(layer),visible}));
      await projects.save({title:el("project-title").value.trim() || "Untitled research",saved_at:new Date().toISOString(),
        layers:references,primary:recovery?.primary ?? dataset?.id ?? null,
        reference:recovery ? recovery.reference : reference?.id ?? null,...state});
      msg("project-status","Project file downloaded. Keep the original GIS files for reopening.");
    } catch (error) { msg("project-status",error.message,true); }
    finally { button.disabled = false; }
  };
  el("map-focus").onclick = () => {
    const active = el("workspace").classList.toggle("map-focus");
    el("map-focus").setAttribute("aria-pressed", String(active));
    el("map-focus").textContent = active ? "Show panels" : "Focus map";
    el("map-focus").title = active ? "Restore project and assistant panels" : "Collapse project and assistant panels";
  };
  el("header-report").onclick = () => el("project-report").click();
  el("primary-layer").onchange = () => {
    const item = layers.find(record => record.layer.analysis_source === el("primary-layer").value);
    if (item && item.layer !== dataset) activate(item.layer);
  };
  el("reference-layer").onchange = () =>
    chooseReference(layers.find(record => record.layer.analysis_source === el("reference-layer").value)?.layer ?? null);
  el("choose-file").onclick = () => el("source-file").click();
  el("source-file").onchange = () => { const f = el("source-file").files[0]; if (f) beginImport(null, f); el("source-file").value = ""; };
  el("open-parcels").onclick = () => beginImport("parcels");
  el("open-chinese").onclick = () => beginImport("chinese");
  el("open-evaluation").onclick = () => beginImport("mapping");
  el("cancel-import").onclick = () => { operation++; clearStage(); msg("import-status"); };
  el("load-layer").onclick = loadLayer;
  el("open-flensburg").onclick = () => {
    operation++;
    clearStage();
    el("workspace").hidden = true;
    el("domain-demo").hidden = false;
    el("flensburg-frame").src = "/flensburg/index.html";
  };
  el("close-flensburg").onclick = () => {
    el("flensburg-frame").removeAttribute("src");
    el("domain-demo").hidden = true;
    el("workspace").hidden = false;
    activate(dataset);
  };
  el("open-info").onclick = information;
  el("open-quality").onclick = quality;
  el("open-mapping").onclick = () => mappingDialog();
  el("open-understanding").onclick = () => review.show();
  el("close-dialog").onclick = () => el("dataset-dialog").close();
  el("dataset-dialog").addEventListener("close", review.clear);
  el("style-field").onchange = () => {
    profile = el("profile").value = "generic";
    el("energy-style").hidden = el("energy-panel").hidden = true;
    updateStyle();
  };
  el("profile").onchange = () => {
    profile = el("profile").value;
    fillFields();
    if (profile === "energy") {
      el("stats-field").value = (capability.byRole.get("existing") ?? capability.heat[0]).key;
      el("request-sum").checked = true;
    }
    updateStyle();
    renderSummary();
  };
  el("energy-layer").onchange = () => {
    const active = lookup("energy-layer");
    if (active) el("stats-field").value = active.key;
    updateStyle(); renderSummary();
  };
  el("energy-comparison").onchange = renderSummary;
  el("energy-area").onchange = () => { updateStyle(); renderSummary(); };
  el("stats-field").onchange = el("request-sum").onchange = renderSummary;
  el("scope-all").onclick = () => { scope = "all"; page = 0; render(); };
  el("scope-region").onclick = () => { if (selection !== null) { scope = "region"; page = 0; render(); } };
  for (const button of document.querySelectorAll("[data-tab]")) button.onclick = () => showTab(button.dataset.tab);
  el("rank-field").onchange = () => { naturalRanking = null; resetFilters(); renderResults(); };
  el("apply-filter").onclick = () => {
    const field = lookup("rank-field");
    const bound = (id) => el(id).value === "" ? null : el(id).valueAsNumber;
    const min = field?.type === "number" ? bound("range-min") : null, max = field?.type === "number" ? bound("range-max") : null;
    if ((min !== null && !Number.isFinite(min)) || (max !== null && !Number.isFinite(max)) ||
        (min !== null && max !== null && min > max)) return msg("results-status", "Enter an ordered numeric range.", true);
    naturalRanking = null;
    criteria = { min, max, category: el("rank-category").value === "" ? null : categories[Number(el("rank-category").value)],
      availability: el("rank-status").value, direction: Number(el("rank-order").value) };
    page = 0;
    msg("results-status", "Results use the active scope. Summary figures exclude list filters.");
    renderResults();
  };
  el("clear-filter").onclick = () => { naturalRanking = null; resetFilters(); renderResults(); };
  el("page-next").onclick = () => { page++; renderResults(); };
  el("page-prev").onclick = () => { page--; renderResults(); };
  activate(null);
})();

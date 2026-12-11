"use strict";

(() => {
  const ui = window.inspector;
  const get = id => document.getElementById(id);
  const el = ui.el;
  const ROLES = {alkis: "Primary", osm: "Comparison"};
  const CONCEPTS = {use: "Use / function", storeys: "Storey count", height: "Height"};
  let layers = {}, settings = emptySettings(), staged = null;
  let queue = Promise.resolve();
  let activeTasks = 0;
  let deliveryGeneration = 0;

  function emptySettings() {
    return {preset: "main", scopes: {alkis: {mode: "uncertain"}, osm: {mode: "uncertain"}},
      fields: {alkis: {}, osm: {}}, declarations: {alkis: {}, osm: {}}};
  }

  function show(view) {
    document.querySelector('[data-view="' + view + '"]').click();
  }

  async function api(endpoint, value, raw = false) {
    const response = await fetch(endpoint, {method: "POST", cache: "no-store",
      headers: {"Content-Type": raw ? "application/octet-stream" : "application/json"},
      body: raw ? value : JSON.stringify(value)});
    const output = await response.json();
    if (!response.ok) throw new Error(output.error || "The local request failed.");
    return output;
  }

  function busy() {
    get("compare").disabled = Boolean(activeTasks || !layers.alkis || !layers.osm);
    for (const id of ["open-example", "import-alkis", "import-osm", "threshold", "open-project"]) get(id).disabled = Boolean(activeTasks);
  }

  function schedule(action, onError = value => { get("workflow-status").textContent = value; }) {
    activeTasks++;
    busy();
    queue = queue.then(action).catch(error => onError(error.message)).finally(() => {
      activeTasks--;
      busy();
    });
    return queue;
  }

  function select(options, selected) {
    const control = el("select");
    for (const [value, label] of options) {
      const option = el("option", label);
      option.value = value;
      control.append(option);
    }
    control.value = selected;
    return control;
  }

  function label(name, control) {
    const container = el("label", name);
    control.setAttribute("aria-label", name);
    container.append(control);
    return container;
  }

  function setStatus(value) {
    get("workflow-status").textContent = value;
  }

  function clearComparison(reason) {
    if (ui.data) {
      setResult(null);
      setStatus(reason);
      schedule(() => api("/api/dirty", {}));
    }
  }

  function invalidateSettings() {
    clearComparison("Settings changed. Compare again to refresh review findings.");
    document.dispatchEvent(new CustomEvent("inspector-settings"));
  }

  function definitionsFor(role) {
    return {...layers[role].published_fields, ...settings.declarations[role]};
  }

  function buildScope(panel, role, fields) {
    const container = el("fieldset");
    container.append(el("legend", "Feature scope and paired fields"));
    const grid = el("div", "", "field-grid");
    const scope = settings.scopes[role];
    const mode = select([["uncertain", "Scope uncertain"], ["whole", "Declared whole buildings"], ["filter", "Field equals value"]], scope.mode);
    mode.onchange = () => {
      settings.scopes[role] = mode.value === "filter" ?
        {mode: mode.value, field: fields[0]?.[0] || "", value: ""} : {mode: mode.value};
      invalidateSettings();
      health();
    };
    grid.append(label("Feature scope", mode));
    if (scope.mode === "filter") {
      const field = select(fields, scope.field);
      const value = el("input");
      value.type = "text";
      value.value = scope.value;
      value.maxLength = 160;
      field.onchange = () => { scope.field = field.value; invalidateSettings(); };
      value.onchange = () => { scope.value = value.value; invalidateSettings(); };
      grid.append(label("Include field", field), label("Include exact value", value));
    }
    for (const [concept, title] of Object.entries(CONCEPTS)) {
      const control = select([["", "Unmapped"], ...fields], settings.fields[role][concept] || "");
      control.onchange = () => { settings.fields[role][concept] = control.value; invalidateSettings(); };
      grid.append(label(title, control));
    }
    container.append(grid, el("p", "Known ALKIS and OSM building parts are excluded. Other part codes require a source-specific inclusion rule.", "case-check"));
    panel.append(container);
  }

  function buildDefinitionEditor(panel, role, fields) {
    if (!fields.length) return;
    const details = el("details");
    details.append(el("summary", "Add or revise a local field definition"));
    const grid = el("div", "", "field-grid");
    const field = select(fields, fields[0][0]);
    const values = {};
    grid.append(label("Declaration field", field));
    for (const [key, title] of Object.entries({definition: "Meaning", unit: "Unit", provenance: "Definition source",
      basis: "Shared comparability basis"})) {
      const input = el("input");
      input.type = "text";
      input.maxLength = 280;
      values[key] = input;
      grid.append(label(title, input));
    }
    function refresh() {
      const row = definitionsFor(role)[field.value] || {};
      for (const [key, input] of Object.entries(values)) input.value = row[key] || "";
    }
    field.onchange = refresh;
    refresh();
    const status = el("p", "", "case-check");
    const save = el("button", "Save declaration", "outline-button");
    save.type = "button";
    save.onclick = () => {
      if (!values.definition.value.trim() || !values.provenance.value.trim()) {
        status.textContent = "Supply both the meaning and its source.";
        return;
      }
      settings.declarations[role][field.value] = Object.fromEntries(
        Object.entries(values).map(([key, input]) => [key, input.value.trim()]));
      invalidateSettings();
      renderProfile(panel.querySelector(".health-profile"), role);
      status.textContent = "Local declaration saved. Compare again to apply changes.";
    };
    details.append(grid, el("p", "Use the same nonempty basis and unit in both layers only when source evidence establishes compatible quantities.", "case-check"), save, status);
    panel.append(details);
  }

  function renderProfile(target, role) {
    const definitions = definitionsFor(role);
    const table = el("table");
    const head = el("thead"), row = el("tr"), body = el("tbody");
    for (const name of ["Field", "Type · present", "Null / Absent / Blank", "Summary or definition"]) {
      const header = el("th", name);
      header.scope = "col";
      row.append(header);
    }
    head.append(row);
    for (const field of layers[role].health.fields) {
      const item = el("tr"), descriptor = definitions[field.name];
      const name = el("th", field.name);
      name.scope = "row";
      const numeric = field.numeric;
      item.append(name, el("td", field.type + " · " + field.present), el("td", [field.null, field.absent, field.blank].join(" / ")));
      const info = el("td");
      if (numeric) info.append(el("p", [numeric.min + " to " + numeric.max, "median " + numeric.median].join(" · ")));
      info.append(el("p", descriptor ? [descriptor.definition, descriptor.unit || "Unit unspecified", descriptor.origin, descriptor.provenance].join(" · ") : "Definition and unit unknown"));
      item.append(info);
      body.append(item);
    }
    table.append(head, body);
    target.replaceChildren(table);
  }

  function health() {
    const target = get("health-view");
    target.replaceChildren();
    for (const [role, title] of Object.entries(ROLES)) {
      const panel = el("section", "", "panel");
      panel.append(el("h2", title + " dataset health"));
      target.append(panel);
      const layer = layers[role];
      if (!layer) {
        panel.append(el("p", "Import a layer to see its health and field evidence."));
        continue;
      }
      const quality = layer.quality;
      const scope = layer.provenance;
      const excluded = ui.data?.metadata.eligibility_exclusions[role];
      panel.append(el("p", layer.name + " · " + layer.layer + " · " + layer.format),
        el("p", quality.valid + " valid · " + quality.invalid + " invalid · " + quality.empty + " empty"),
        el("p", "Geometry types · " + (Object.entries(layer.geometry_types).map(([name,n]) => name + " " + n).join(", ") || "none")),
        el("p", "Source CRS · " + scope.source_crs + " · " + scope.crs_authority),
        el("p", "Geographic extent · " + (scope.geographic_extent?.map(value => value.toFixed(5)).join(", ") || "none")),
        el("p", "Exact geometry duplicate excess " + layer.health.duplicate_geometry_excess +
          " · repeated source ID excess " + layer.health.repeated_source_id_excess),
        el("p", "Known part tags " + layer.potential_parts + (excluded ? " · comparison exclusions " + JSON.stringify(excluded) : ""), "note"),
        el("p", layer.health.duplicate_basis + " Source SHA-256 " + scope.fingerprint_sha256, "pair-definition"));
      const fields = layer.health.fields.map(row => [row.name, row.name]);
      const area = layer.health.footprint_area_m2;
      if (area) panel.append(el("p", "Import projection area · median " + area.median.toFixed(2) +
        " m², range " + area.min.toFixed(2) + " to " + area.max.toFixed(2) + " m².", "note"));
      buildScope(panel, role, fields);
      buildDefinitionEditor(panel, role, fields);
      const table = el("div", "", "health-profile");
      panel.append(table);
      renderProfile(table, role);
    }
  }

  function setResult(result, decisions = {}) {
    deliveryGeneration++;
    ui.setWorkspace(result, layers, decisions);
    health();
    deliver();
    busy();
  }

  function applyLayers(next, replacement) {
    layers = next;
    if (replacement) {
      settings.scopes[replacement] = {mode: "uncertain"};
      settings.fields[replacement] = {};
      settings.declarations[replacement] = {};
    }
    setResult(null);
  }

  function finishComparison(result, decisions) {
    settings = structuredClone(result.metadata.settings);
    get("threshold").value = settings.preset;
    setResult(result, decisions);
    setStatus("Compared " + result.diagnostics.eligible + " eligible footprints · " +
      result.diagnostics.evaluated_cases + " cases evaluated locally.");
    show("review");
  }

  function captureGoal() {
    return {preset: get("research-goal").value, custom: get("goal-text").value};
  }

  function deliver() {
    const result = ui.data, decisions = ui.reviews();
    for (const key of ["save-project", "export-review", "export-report"]) get(key).disabled = !result;
    if (!result) {
      get("review-progress").textContent = "Run a comparison to start reviewing.";
      get("report").textContent = "";
      return;
    }
    const reviewed = Object.values(decisions).filter(row => row.status !== "Not reviewed").length;
    get("review-progress").textContent = reviewed + " of " + result.cases.length + " cases reviewed";
    const text = report(result, decisions);
    get("report").replaceChildren(...text.trim().split("\n").map(line =>
      line.startsWith("## ") ? el("h3", line.slice(3)) : line.startsWith("# ") ? el("h2", line.slice(2)) : el("p", line)));
    get("report").dataset.download = text;
  }

  function report(result, decisions) {
    const meta = result.metadata, active = result.outcomes[meta.settings.preset];
    const write = ["# Research readiness", "", "Research goal · " +
        (captureGoal().preset === "custom" ? captureGoal().custom : get("research-goal").selectedOptions[0].textContent),
      "", "## Sources and eligibility"];
    for (const [role, title] of Object.entries(ROLES)) {
      const layer = layers[role];
      write.push(title + " · " + layer.name + " / " + layer.layer + " · SHA-256 " + meta.sources[role].fingerprint,
        "Scope " + meta.settings.scopes[role].mode + " · " + active[role].tested + " eligible / " + layer.count + " source features.",
        "Valid/invalid/empty " + [layer.quality.valid, layer.quality.invalid, layer.quality.empty].join("/") +
        " · Exact valid source geometry duplicate excess " + layer.health.duplicate_geometry_excess + ".",
        "No candidate " + active[role].no_candidate + " · Positive overlap " + active[role].positive_area_any +
        " · Boundary-only contact " + active[role].boundary_only_any + ".");
    }
    write.push("", "## Comparison and priority evidence", "Projection " + meta.analysis_crs + " · Algorithm " + meta.algorithm,
      "Active threshold " + meta.settings.preset + " · " + meta.rule.join(" / ") + " (area m², IoU, larger and smaller fractions).",
      "Candidate components " + Object.entries(active.component_counts).map(([key,n]) => key + " " + n).join(", "),
      "Signal counts " + Object.entries(result.diagnostics.signal_counts).map(([key,n]) => key + " " + n).join(", "),
      "Field evidence revision " + meta.field_definitions_revision);
    for (const item of ui.priorityOrder(captureGoal().preset).slice(0, 5)) {
      write.push(item.key + " · " + item.signals.map(key => result.diagnostics.labels[key]).join(" / "));
    }
    if (meta.study_window_crs84) write.push("Berlin screening · use ALKIS as the initial cadastral inventory and OSM to review discrepancies or independently verify supplemental information.");
    write.push("", "## Recorded decisions");
    const entries = Object.entries(decisions);
    if (!entries.length) write.push("No review status or notes have been recorded.");
    for (const [key, row] of entries) write.push(key + " · " + row.status + (row.note ? " · " + row.note : ""));
    write.push("", "## Limits and next checks", meta.coverage_limit, meta.edge_limit,
      result.diagnostics.field_coverage_limit,
      "Confirm building identity, scope and dates, taxonomy and field compatibility before transfer. Review records do not establish completeness.",
      "Provider responses, if any, are separate session records.", "Comparison fingerprint " + result.fingerprint);
    return write.join("\n") + "\n";
  }

  get("open-example").onclick = () => schedule(async () => {
    setStatus("Loading the synthetic source files…");
    const answer = await api("/api/example", {});
    settings = answer.settings;
    get("threshold").value = settings.preset;
    applyLayers(answer.layers);
    setStatus("Synthetic inputs loaded. Inspect Understand or run Compare datasets.");
    show("health");
  });

  for (const role of Object.keys(ROLES)) {
    const input = get("input-" + role);
    get("import-" + role).onclick = () => input.click();
    input.onchange = () => {
      const file = input.files[0];
      input.value = "";
      if (!file) return;
      schedule(async () => {
        const name = new URLSearchParams({role, name: file.name});
        const upload = await api("/api/stage?" + name, file, true);
        staged = {role, token: upload.token};
        get("staged-name").textContent = upload.name;
        const layer = get("layer-choice");
        layer.replaceChildren();
        for (const item of upload.layers) {
          const option = el("option", item.name + " · " + item.geometry);
          option.value = item.name;
          option.disabled = !item.supported;
          layer.append(option);
        }
        const first = upload.layers.find(item => item.supported);
        if (first) layer.value = first.name;
        get("open-layer").disabled = !first;
        get("crs-entry").value = "";
        get("import-status").textContent = first ? "" : "No supported polygon layer was found.";
        get("import-dialog").showModal();
      });
    };
  }
  get("cancel-import").onclick = () => get("import-dialog").close();
  get("open-layer").onclick = () => {
    if (!staged) return;
    const chosen = {...staged, layer: get("layer-choice").value, crs: get("crs-entry").value.trim()};
    get("open-layer").disabled = true;
    schedule(async () => {
      try {
        const answer = await api("/api/open", chosen);
        applyLayers(answer.layers, chosen.role);
        get("import-dialog").close();
        setStatus(ROLES[chosen.role] + " layer loaded. Inspect the feature scope and field mappings.");
        show("health");
      } finally {
        get("open-layer").disabled = false;
      }
    }, message => { get("import-status").textContent = message; });
  };
  get("threshold").onchange = () => {
    settings.preset = get("threshold").value;
    invalidateSettings();
  };
  get("compare").onclick = () => schedule(async () => {
    const snapshot = structuredClone(settings);
    setStatus("Computing projected overlap and the candidate graph locally…");
    const answer = await api("/api/compare", snapshot);
    const previous = ui.data?.fingerprint === answer.result.fingerprint ? ui.reviews() : {};
    finishComparison(answer.result, previous);
  });

  get("save-project").onclick = () => {
    const result = ui.data;
    ui.saveDownload("spatial-inspector-project.json", {version: "inspector-project-1",
      sources: result.metadata.sources, settings: result.metadata.settings, comparison_fingerprint: result.fingerprint,
      decisions: ui.reviews(), goal: captureGoal(), ai: "Session audit is exported separately. Recommendations are not rebound."});
  };
  get("open-project").onclick = () => get("project-file").click();
  get("project-file").onchange = () => {
    const input = get("project-file");
    const file = input.files[0];
    input.value = "";
    if (!file) return;
    schedule(async () => {
      const saved = JSON.parse(await file.text());
      const answer = await api("/api/reopen", saved);
      get("research-goal").value = answer.goal.preset;
      get("goal-text").value = answer.goal.custom;
      finishComparison(answer.result, answer.decisions);
      document.dispatchEvent(new CustomEvent("inspector-goal-restored"));
      get("delivery-status").textContent = "Rebound to the exact source files and parameters. " + answer.historical_ai;
      show("deliver");
    }, message => { get("delivery-status").textContent = message; show("deliver"); });
  };
  get("export-review").onclick = async () => {
    const generation = deliveryGeneration;
    try {
      const file = await api("/api/export", {fingerprint: ui.data.fingerprint, decisions: ui.reviews()});
      if (generation === deliveryGeneration) ui.saveDownload("spatial-inspector-review.json", file);
    } catch (error) {
      get("delivery-status").textContent = error.message;
    }
  };
  get("export-report").onclick = () => ui.saveDownload("research-readiness.md", get("report").dataset.download, "text/markdown");
  document.addEventListener("inspector-review", deliver);
  get("research-goal").addEventListener("change", deliver);
  get("goal-text").addEventListener("input", deliver);
  health();
  deliver();
  busy();
})();

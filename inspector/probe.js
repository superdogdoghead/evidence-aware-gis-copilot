"use strict";

let data = null;
let layers = {};
const EMPTY_MAP = {features: {alkis: {}, osm: {}}, bounds: null, window: [], context: []};
const $ = id => document.getElementById(id);
const fmt = new Intl.NumberFormat("en", {maximumFractionDigits: 2});
const count = n => fmt.format(n);
const SOURCE_NAMES = {alkis: "Primary", osm: "Comparison"};
const CATEGORY = {
  "alkis-only": {short: "Primary only", label: "Primary · no candidate", color: "#a64b37"},
  "osm-only": {short: "Comparison only", label: "Comparison · no candidate", color: "#255a8c"},
  complex: {short: "Complex", label: "Complex component", color: "#78539b"},
  weak: {short: "Weak overlap", label: "Weak overlap", color: "#855b13"},
};
const CLASS_NAMES = {
  one_to_one: "One-to-one",
  one_to_many: "One primary to many comparison",
  many_to_one: "Many primary to one comparison",
  ambiguous_many_to_many: "Many-to-many",
};
const SOURCE_STYLE = {
  alkis: {line: "#aa513c", fill: "#aa513c35", dash: []},
  osm: {line: "#21629a", fill: "#21629a2e", dash: [6, 3]},
};
const casesByKey = new Map();
let selection = null;
let selectedPair = 0;
let visible = [];
let selectedFeature = null;
let queueSelection = null;

function el(tag, value, className) {
  const node = document.createElement(tag);
  if (value) node.textContent = value;
  if (className) node.className = className;
  return node;
}

function term(name, value) {
  const item = el("div");
  item.append(el("dt", name), el("dd", value));
  return item;
}

function formatDate(value) {
  return value.slice(0, 10) + " · " + value.slice(11, 19) + " UTC";
}

function renderSources() {
  const panel = $("sources");
  panel.replaceChildren();
  $("scope").textContent = data ? data.metadata.coverage_limit : "Inspect source quality, compare footprints and record your review.";
  for (const [source, heading] of [["alkis", "Primary"], ["osm", "Comparison"]]) {
    const layer = layers[source];
    const article = el("article", "", "source " + source);
    article.setAttribute("aria-label", heading);
    const identity = el("div");
    identity.append(el("h2", layer ? layer.publication?.source || layer.name : heading),
      el("p", layer ? heading + " · " + layer.layer : "Choose regional polygon data"));
    article.append(identity);
    const summary = data?.outcomes[data.metadata.settings.preset][source];
    if (layer) for (const [value, label] of [[layer.count, "Source features"],
      [summary ? summary.no_candidate : layer.quality.valid, summary ? "No candidate" : "Valid"]]) {
      const metric = el("div", "", "metric");
      metric.append(el("strong", count(value)), el("small", label));
      article.append(metric);
    }
    if (layer) article.append(el("p", [layer.provenance.source_crs,
      layer.publication ? "Snapshot · " + formatDate(layer.publication.date) : "Acquisition date unverified",
      layer.publication?.license].filter(Boolean).join("  /  "), "source-meta"));
    panel.append(article);
  }
  $("map-credit").textContent = Object.values(layers).map(l => l.publication?.license).filter(Boolean).join(" · ") || "Imported source geometry · local workspace";
}

function renderFilters() {
  for (const [key, details] of Object.entries(CATEGORY)) {
    const label = el("span", "", key);
    label.append(el("i", "", "dot"), el("span", details.label));
    $("legend").append(label);
  }
}

function priorityOrder(preset) {
  if (!data) return [];
  const order = data.diagnostics.priority_orders[preset] || data.diagnostics.priority_orders.custom;
  const rank = item => order.findIndex(signal => item.signals.includes(signal));
  return data.cases.filter(item => item.signals.length).sort((a, b) => rank(a) - rank(b) ||
    b.signals.length - a.signals.length || a.key.localeCompare(b.key));
}

function visibleCases() {
  if (!data) return [];
  const type = $("filters").value;
  const status = $("review-filter").value;
  const query = $("query").value.trim().toLowerCase();
  const candidates = type === "priorities" ? priorityOrder($("research-goal").value) : data.cases;
  return candidates.filter(item => {
    if (type === "geometry" && !item.signals.some(signal => ["geometry", "complex", "edge"].includes(signal))) return false;
    if (type === "attributes" && !item.signals.some(signal => ["labels", "numeric", "semantics"].includes(signal))) return false;
    if (type === "missing" && !item.signals.includes("missing")) return false;
    if (["alkis-only", "osm-only", "complex"].includes(type) && item.status !== type) return false;
    if (status && (reviewState[item.key]?.status || "Not reviewed") !== status) return false;
    const search = [item.key, ...Object.keys(SOURCE_NAMES).flatMap(source =>
      item.members[source].map(uid => sourceId(source, uid)))];
    return !query || search.some(id => id.toLowerCase().includes(query));
  });
}

function sourceId(source, uid) {
  const raw = data.features[source][uid].source_id;
  return raw === null ? uid : typeof raw === "object" ? JSON.stringify(raw) : String(raw);
}

function caseLabel(item) {
  if (item.classification !== "no_candidate") return item.key;
  const source = item.members.alkis.length ? "alkis" : "osm";
  return sourceId(source, item.members[source][0]);
}

function setWorkspace(result, nextLayers = layers, nextReviews = {}) {
  data = result;
  layers = nextLayers;
  casesByKey.clear();
  reviewState = nextReviews;
  for (const item of data?.cases || []) casesByKey.set(item.key, item);
  selection = selectedFeature = queueSelection = null;
  selectedPair = 0;
  renderSources();
  renderMethods();
  updateQueue();
  viewMap.setData(data || EMPTY_MAP);
  $("map-empty").hidden = Boolean(data);
  $("map").hidden = !data;
  for (const id of ["zoom-in", "zoom-out", "fit-all", "overview"]) $(id).disabled = !data;
  $("zoom-case").disabled = true;
  $("map-extent").textContent = data ? "Study window" : "Awaiting live comparison";
  showEvidence();
  viewMap.drawSoon();
  document.dispatchEvent(new CustomEvent("inspector-binding"));
}


function describe(item) {
  if (item.status === "complex") {
    return CLASS_NAMES[item.classification] + " · " + item.members.alkis.length + " primary / " + item.members.osm.length + " comparison";
  }
  if (item.status === "ordinary") return "One-to-one candidate · IoU " + item.pairs[0].iou.toFixed(3);
  if (item.status === "weak") return "One-to-one · IoU " + item.pairs[0].iou.toFixed(3);
  return SOURCE_NAMES[item.members.alkis.length ? "alkis" : "osm"] + " · No candidate under selected rule";
}

function updateQueue() {
  visible = visibleCases();
  const list = $("cases");
  list.replaceChildren();
  list.scrollTop = 0;
  $("queue-count").textContent = data ? count(visible.length) + " of " + count(data.cases.length) + " cases" : "No comparison loaded";
  if (!visible.length) list.append(el("p", "No cases match these filters.", "blank"));
  for (const item of visible.slice(0, 500)) {
    const button = el("button", "", "case " + item.status);
    button.type = "button";
    button.dataset.case = item.key;
    button.setAttribute("aria-pressed", String(queueSelection === item.key));
    const text = el("span");
    text.append(el("strong", caseLabel(item), "case-id"),
      el("span", describe(item) + (item.signals.length ? " · " + item.signals.length + " review signals" : ""), "case-desc"));
    button.append(el("span", "", "dot"), text);
    button.onclick = () => selectCase(item);
    list.append(button);
  }
  if (visible.length > 500) list.append(el("p", "Showing the first 500. Filter or search to locate more.", "blank"));
  viewMap.drawSoon();
}

function currentKey() {
  return selection?.key ?? null;
}

function notifySelection() {
  document.dispatchEvent(new CustomEvent("inspector-case", {detail: currentKey()}));
}

function syncQueue() {
  for (const control of $("cases").children) {
    control.setAttribute("aria-pressed", String(control.dataset.case === queueSelection));
  }
}

function selectCase(item, feature = null) {
  selection = item;
  selectedFeature = feature;
  queueSelection = feature ? null : item.key;
  selectedPair = 0;
  if (feature) {
    const index = item.pairs.findIndex(pair => pair[feature.source] === feature.id);
    if (index >= 0) selectedPair = index;
  }
  syncQueue();
  $("map-extent").textContent = feature ? "Inspecting " + SOURCE_NAMES[feature.source] + " footprint" : "Located " + caseLabel(item);
  $("zoom-case").disabled = false;
  hidePicker();
  if (!feature) viewMap.locate(item.bounds);
  showEvidence();
  viewMap.drawSoon();
  notifySelection();
}

function resetMap() {
  $("map-extent").textContent = "Study window";
  hidePicker();
  if (data) viewMap.fit(data.bounds, 40);
}

function clearSelection() {
  selection = null;
  selectedFeature = null;
  queueSelection = null;
  selectedPair = 0;
  $("zoom-case").disabled = true;
  $("map-extent").textContent = "No footprint selected";
  hidePicker();
  syncQueue();
  showEvidence();
  viewMap.drawSoon();
  notifySelection();
}

function hidePicker() {
  $("source-picker").hidden = true;
}

function inspect(hits) {
  if (!hits.length) {
    clearSelection();
    return;
  }
  function choose(hit) {
    const key = data.featureCase[hit.source][hit.id];
    selectCase(casesByKey.get(key), hit);
  }
  if (hits.length === 1) {
    choose(hits[0]);
    return;
  }
  const picker = $("source-picker");
  picker.replaceChildren(el("h3", "Choose a footprint"));
  for (const hit of hits) {
    const button = el("button", SOURCE_NAMES[hit.source] + " · " + sourceId(hit.source, hit.id), "outline-button");
    button.type = "button";
    button.onclick = () => choose(hit);
    picker.append(button);
  }
  const close = el("button", "Cancel", "text-button");
  close.type = "button";
  close.onclick = hidePicker;
  picker.append(close);
  picker.hidden = false;
  picker.querySelector("button").focus({preventScroll: true});
}


function selectedGeometries(item) {
  const items = new Map();
  for (const source of Object.keys(SOURCE_NAMES)) {
    for (const uid of item.members[source]) {
      items.set(source + "/" + uid, {source, uid, geometry: data.features[source][uid]});
    }
  }
  const pair = item.pairs[selectedPair];
  if (pair) for (const source of Object.keys(SOURCE_NAMES)) {
    const uid = pair[source];
    items.set(source + "/" + uid, {source, uid, geometry: data.features[source][uid]});
  }
  return items;
}

function edgeText() {
  return data.metadata.edge_limit + " A counterpart may fall outside the supplied cohort.";
}

function renderPair(target, item) {
  target.replaceChildren();
  const pair = item.pairs[selectedPair];
  if (!pair) {
    target.append(el("p", "No intersecting pair appears for this footprint in the frozen outputs.", "empty-pair"));
    return;
  }
  const decision = pair.accepted ? "Passes main candidate rule" : "Strongest recorded intersection by IoU · below selected rule";
  target.append(el("p", decision, "pair-definition"));
  const grid = el("dl", "", "pair-metrics");
  const area = pair.intersection_m2 > 0 && pair.intersection_m2 < 0.001 ? "< 0.001 m²" :
    pair.intersection_m2.toLocaleString("en", {maximumFractionDigits: 3}) + " m²";
  const percent = ratio => (ratio * 100).toLocaleString("en", {maximumFractionDigits: 4}) + "%";
  grid.append(term("IoU", pair.iou > 0 && pair.iou < 0.001 ? pair.iou.toPrecision(3) : pair.iou.toFixed(3)),
    term("Intersection", area), term("Share of primary", percent(pair.alkis_overlap_ratio)),
    term("Share of comparison", percent(pair.osm_overlap_ratio)));
  grid.append(term("Comparison minus primary area", count(pair.area_difference_m2) + " m²"));
  target.append(grid, el("p", sourceId("alkis", pair.alkis) + " × " + sourceId("osm", pair.osm), "pair-definition"));
}

function showEvidence() {
  const target = $("evidence");
  target.replaceChildren();
  target.scrollTop = 0;
  $("clear").hidden = !selection;
  if (!selection) {
    target.append($("empty-evidence").content.cloneNode(true));
    if (data) {
      const outcome = data.outcomes[data.metadata.settings.preset];
      for (const [key, name] of Object.entries(CLASS_NAMES)) $("group-counts").append(term(name, count(outcome.component_counts[key] || 0)));
      $("group-counts").append(term("Positive-area pairs", count(outcome.pair_relation.positive_area || 0)),
        term("Boundary-only pairs", count(outcome.pair_relation.boundary_only || 0)));
    }
    return;
  }
  const item = selection;
  target.append(el("h3", selectedFeature ? sourceId(selectedFeature.source, selectedFeature.id) : caseLabel(item), "case-heading"));
  const kind = el("p", "", "case-kind " + (item.status === "ordinary" ? "" : item.status));
  const caption = describe(item);
  if (item.status !== "ordinary") kind.append(el("i", "", "dot"));
  kind.append(el("span", selectedFeature ? SOURCE_NAMES[selectedFeature.source] + " · " + item.key + " · " + caption : caption));
  target.append(kind);

  const edge = [...selectedGeometries(item).values()].some(entry => entry.geometry.edge);
  if (edge) target.append(el("p", edgeText(), "notice"));
  const assumption = {
    complex: "Membership can be indirect through other pairs. Check whether building segmentation or edits explain the component.",
    ordinary: "The footprint belongs to a one-to-one geometric candidate. Verify identity before transferring any field.",
    weak: "The pair passed the footprint coverage test. Its lower IoU warrants checking the outlines and their vintages before transfer.",
    "alkis-only": "This primary footprint has no comparison candidate under the frozen rule.",
    "osm-only": "This comparison footprint has no primary candidate under the frozen rule.",
  }[item.status];
  target.append(el("p", assumption, "case-check"));
  const researchPanel = el("div", "", "review-tools");
  const explain = el("button", "Explain for my research", "primary-button");
  explain.type = "button";
  explain.id = "explain-case";
  explain.onclick = () => document.dispatchEvent(new CustomEvent("inspector-explain", {detail: item.key}));
  const output = el("div");
  output.id = "case-research";
  researchPanel.append(explain, output);
  target.append(researchPanel);
  const attributes = el("section");
  attributes.id = "local-attributes";
  attributes.tabIndex = -1;
  renderAttributeChecks(attributes, item);
  target.append(attributes);
  target.append(el("h3", "Source footprints"));
  const list = el("div", "", "member-list");
  for (const entry of selectedGeometries(item).values()) {
    const {source, uid, geometry} = entry;
    const viewed = selectedFeature?.source === source && selectedFeature.id === uid;
    const member = el("div", "", "member " + source + (viewed ? " viewed" : ""));
    const heading = SOURCE_NAMES[source] + " · " + sourceId(source, uid);
    const role = item.members[source].includes(uid) ? "" : " · below-rule overlap";
    member.append(el("strong", heading), el("small", count(geometry.area) + " m²" + role +
      (geometry.edge ? " · near edge" : "")), showRaw(source, geometry));
    list.append(member);
  }
  target.append(list, el("h3", item.pairs[0]?.accepted ? "Candidate pair evidence" : "Overlap evidence"));
  if (item.pairs.length > 1) {
    const input = el("select", "", "pair-select");
    input.id = "pair-choice";
    input.setAttribute("aria-label", "Candidate pair");
    item.pairs.forEach((pair, index) => {
      const option = el("option", "Pair " + (index + 1) + " of " + item.pairs.length + " · IoU " + pair.iou.toFixed(3));
      option.value = index;
      input.append(option);
    });
    input.value = selectedPair;
    input.onchange = () => {
      selectedPair = Number(input.value);
      renderPair($("pair-evidence"), item);
      viewMap.drawSoon();
    };
    target.append(input);
  }
  const pairArea = el("div");
  pairArea.id = "pair-evidence";
  renderPair(pairArea, item);
  target.append(pairArea, el("p", "Verify building identity and check the meaning, unit and date of an attribute before transfer.", "notice neutral"));
  renderReview(target, item);
}

const REVIEW_OPTIONS = ["Not reviewed", "Needs investigation", "Exclude from proposed transfer", "Decision recorded"];
let reviewState = {};

function saveDownload(name, value, type = "application/json") {
  let contents;
  if (type === "application/json") {
    const json = JSON.stringify(value, null, 2);
    if (json === undefined) throw new TypeError("Expected a JSON-serializable payload.");
    contents = json + "\n";
  } else if (type === "text/markdown") {
    if (typeof value !== "string") throw new TypeError("Expected Markdown text.");
    contents = value;
    type = "text/markdown;charset=utf-8";
  } else {
    throw new TypeError("Unsupported download type: " + type);
  }
  const url = URL.createObjectURL(new Blob([contents], {type}));
  const link = el("a");
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function renderReview(target, item) {
  const tools = el("div", "", "review-tools");
  tools.append(el("h3", "Local review decision"));
  const previous = reviewState[item.key] ?? {};
  const statusLabel = el("label", "Review status");
  const status = el("select");
  status.setAttribute("aria-label", "Review status");
  statusLabel.append(status);
  for (const option of REVIEW_OPTIONS) status.append(el("option", option));
  status.value = REVIEW_OPTIONS.includes(previous.status) ? previous.status : REVIEW_OPTIONS[0];
  const noteLabel = el("label", "Research note");
  const note = el("textarea");
  note.rows = 2;
  note.maxLength = 500;
  note.value = typeof previous.note === "string" ? previous.note : "";
  note.setAttribute("aria-label", "Research note");
  noteLabel.append(note);
  const reminder = el("small", "Local only. A recorded decision does not establish identity.");
  const save = el("button", "Save review", "outline-button");
  save.type = "button";
  save.onclick = () => {
    reviewState[item.key] = {status: status.value, note: note.value.trim()};
    reminder.textContent = "Review saved for this comparison. Save the project to keep it.";
    updateQueue();
    document.dispatchEvent(new CustomEvent("inspector-review"));
  };
  tools.append(statusLabel, noteLabel, reminder, save);
  target.append(tools);
}


function showRaw(source, geometry) {
  const detail = el("details");
  detail.append(el("summary", "Original source attributes"));
  const body = el("dl", "", "group-counts");
  for (const [field, value] of Object.entries(geometry.attributes)) {
    body.append(term(field, value === null ? "Null" : typeof value === "string" && !value.trim() ?
      "Blank text" : typeof value === "object" ? JSON.stringify(value) : String(value)));
  }
  detail.append(body);
  return detail;
}

function renderAttributeChecks(target, item) {
  target.append(el("h3", "Attribute diagnosis"));
  if (!Object.keys(item.attribute_checks).length) {
    target.append(el("p", "Direct field differences require an isolated one-to-one candidate. Source values remain available above.", "case-check"));
    return;
  }
  for (const key of ["use", "storeys", "height", "footprint"]) {
    const row = item.attribute_checks[key];
    const card = el("div", "", "attribute-row");
    card.append(el("h4", row.concept));
    if (row.status === "shared_analysis_crs") {
      card.append(el("p", "Primary " + count(row.primary) + " m² · Comparison " + count(row.comparison) +
        " m² · Difference " + count(row.delta) + " m²", "observed"));
    } else if (row.status === "unmapped") {
      card.append(el("p", "Choose source fields in Understand to inspect this concept."));
    } else {
      for (const [role, val] of [["Primary", row.primary], ["Comparison", row.comparison]]) {
        const raw = typeof val.value === "object" ? JSON.stringify(val.value) : String(val.value);
        card.append(el("p", role + (val.field ? " · " + val.field : "") + " · " +
          (val.state === "present" ? raw : val.state), "observed"));
        if (val.field) card.append(el("p", val.definition ? [val.definition.definition, val.definition.unit,
          val.definition.origin, val.definition.provenance].filter(Boolean).join(" · ") : "Definition and unit unknown."));
      }
      if (row.delta !== undefined) card.append(el("p", "Comparison minus primary · " + count(row.delta) + " " + row.unit));
    }
    if (row.limit) card.append(el("p", row.limit, "case-check"));
    target.append(card);
  }
}

function renderMethods() {
  const method = $("method"), decision = $("decision");
  method.replaceChildren();
  decision.replaceChildren();
  if (!data) {
    method.append(el("p", "Compare datasets to inspect the shared CRS, eligibility and threshold sensitivity."));
    return;
  }
  const meta = data.metadata;
  const [area, iou, big, small] = meta.rule;
  method.append(el("p", meta.eligibility), el("p", "Analysis CRS · " + meta.analysis_crs),
    el("p", meta.settings.preset + " rule · intersection ≥ " + area + " m² and (IoU ≥ " + iou +
      " or larger directional fraction ≥ " + big + " and smaller ≥ " + small + ").", "rule"),
    el("p", meta.edge_limit), el("p", meta.coverage_limit), el("h3", "Threshold sensitivity"));
  for (const [preset, out] of Object.entries(data.outcomes)) {
    method.append(el("p", preset + " · Primary without candidate " + out.alkis.no_candidate +
      " · Comparison without candidate " + out.osm.no_candidate + " · Candidate pairs " + out.candidate_pairs));
  }
  decision.append(el("p", "Decide which source is fit for the research objective. Check scope, geometry quality, field meaning and provenance."));
  if (meta.study_window_crs84) {
    decision.append(el("p", "For this Berlin screening case, ALKIS is the cadastral starting inventory. Use OSM to investigate discrepancies and verify supplemental attributes."));
  }
  decision.append(el("p", "Candidate relations guide review. Confirm identity, compatible definitions and source dates before using any candidate to support transfer.", "notice neutral"));
}


const viewMap = new window.FootprintMap({
  data: EMPTY_MAP, stage: $("map-stage"), canvas: $("map"), active: () => visible.filter(item => item.status !== "ordinary"),
  enabled: source => $("show-" + source).checked,
  inspected: () => selection ? [...selectedGeometries(selection).values()].map(entry => ({
    ...entry, focused: selectedFeature ? selectedFeature.source === entry.source && selectedFeature.id === entry.uid :
      selection.pairs[selectedPair]?.[entry.source] === entry.uid,
  })) : [],
  onHits: inspect, onMove: hidePicker, colors: CATEGORY,
  renderScale: (metres, pixels) => {
    $("scale").textContent = metres + " m";
    $("scale").style.setProperty("--bar", Math.max(3, pixels) + "px");
  },
});
window.inspector = {
  currentKey, select: key => {
    const item = casesByKey.get(key);
    if (!item) return;
    if ($("review-view").hidden) document.querySelector('[data-view="review"]').click();
    selectCase(item);
  },
  get data() { return data; }, casesByKey, el, saveDownload, priorityOrder, setWorkspace, updateQueue,
  reviews: () => reviewState,
};
renderFilters();
setWorkspace(null);
$("query").addEventListener("input", updateQueue);
for (const id of ["filters", "review-filter", "research-goal"]) $(id).addEventListener("change", updateQueue);
$("clear").onclick = clearSelection;
$("overview").onclick = resetMap;
$("fit-all").onclick = resetMap;
$("zoom-case").onclick = () => {
  if (!selection) return;
  hidePicker();
  viewMap.fit(selection.bounds, 130);
  $("map-extent").textContent = "Zoomed to " + selection.key;
};
$("zoom-in").onclick = () => viewMap.zoom(1.35);
$("zoom-out").onclick = () => viewMap.zoom(1 / 1.35);
for (const source of ["alkis", "osm"]) $("show-" + source).onchange = () => {
  hidePicker();
  viewMap.drawSoon();
};
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && !$("source-picker").hidden) hidePicker();
});
for (const tab of document.querySelectorAll(".view-button")) {
  tab.onclick = () => {
    for (const button of document.querySelectorAll(".view-button")) {
      button.classList.toggle("current", button === tab);
      button.setAttribute("aria-pressed", String(button === tab));
      $(button.dataset.view + "-view").hidden = button !== tab;
    }
    viewMap.drawSoon();
  };
}

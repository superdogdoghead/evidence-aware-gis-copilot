"use strict";

(() => {
  const ui = window.inspector;
  const {casesByKey, el, select, currentKey, saveDownload} = ui;
  const get = id => document.getElementById(id);
  const localBridge = location.protocol === "http:" && location.hostname === "127.0.0.1";
  const goals = {
    energy: ["Building energy modelling", ["weak", "complex", "alkis-only", "osm-only"]],
    morphology: ["Urban morphology analysis", ["complex", "weak", "osm-only", "alkis-only"]],
    integration: ["Building dataset integration", ["complex", "alkis-only", "osm-only", "weak"]],
    custom: ["Custom goal · generic checklist", ["complex", "weak", "alkis-only", "osm-only"]],
  };
  const shortlistText = {
    energy: "Review weak geometry and segmentation before using footprint or storey proxies.",
    morphology: "Review units of representation before comparing area, density or shape.",
    integration: "Review segmentation and gaps before designing a transfer rule.",
    custom: "The deterministic order uses general geometry and provenance checks.",
  };
  const modes = {offline: "Offline · no provider access", mock: "Mock validation · no external provider",
    deepseek: "DeepSeek · approval required"};
  let state = {mode: "offline", budget: 0, used: 0, remaining: 0};
  let pending = null;
  let previewSerial = 0;
  let previewQueue = Promise.resolve();
  let activeAnalysis = null;
  let binding = 0;
  let goalChange = Promise.resolve();
  let waiting = false;
  let rules = false;
  const investigations = new Map(), explanations = new Map();

  function objective() {
    const preset = get("research-goal").value;
    return {preset, custom: preset === "custom" ? get("goal-text").value.trim() : ""};
  }

  const goalKey = () => JSON.stringify([binding, ui.data?.fingerprint, objective()]);
  const caseKey = (key, goal = goalKey()) => JSON.stringify([key, goal]);

  function message(value) {
    get("assistant-status").textContent = value;
  }

  function showMode(value) {
    state = value;
    get("provider-mode").textContent = modes[state.mode] + (state.mode !== "offline" ?
      " · " + state.remaining + " of " + state.budget + " attempts remaining" : "");
    get("download-audit").hidden = !localBridge || !state.used;
  }

  async function api(endpoint, value) {
    const response = await fetch(endpoint, value === undefined ? {cache: "no-store"} : {
      method: "POST", cache: "no-store", headers: {"Content-Type": "application/json"}, body: JSON.stringify(value),
    });
    const output = await response.json();
    if (output.mode && Number.isInteger(output.remaining)) showMode(output);
    if (!response.ok) throw new Error(output.error || "The local request failed.");
    return output;
  }

  function ruleCheck(item, preset) {
    const order = ui.data.diagnostics.priority_orders[preset];
    const reason = order.find(signal => item.signals.includes(signal));
    return ({
      numeric: "Verify which comparable value is supported before using it.",
      labels: "Check taxonomy and current use before interpreting different labels.",
      missing: "Verify the relevant missing field before using a proxy or combining sources.",
      semantics: "Review meanings and units before comparing mapped numeric values.",
      complex: "Check segmentation and source identity before deciding how to compare this component.",
      geometry: "Inspect the outline conventions and the recorded overlap under the selected rule.",
      edge: "Check scope and whether a counterpart may lie outside the supplied extent.",
    })[reason] || "Check source dates, field definitions and independent identity evidence.";
  }

  function caseLink(key, text) {
    const button = el("button", text || key, "text-button");
    button.type = "button";
    button.onclick = () => select(key);
    return button;
  }

  function renderPriorities() {
    const panel = get("priorities");
    panel.replaceChildren();
    panel.hidden = !ui.data || !rules;
    if (!ui.data) return;
    if (rules) {
      const preset = objective().preset;
      const stats = ui.data.diagnostics;
      panel.append(el("h3", "Rule-based suggestions"), el("p", shortlistText[preset]),
        el("p", stats.evaluated_cases + " cases from " + stats.eligible + " eligible footprints evaluated locally."),
        el("p", "Order · " + stats.priority_orders[preset].map(k => stats.labels[k]).join(" → ")));
      const list = el("ol");
      for (const item of ui.priorityOrder(preset).slice(0, 3)) {
        const row = el("li");
        row.append(caseLink(item.key), el("p", ruleCheck(item, preset)));
        list.append(row);
      }
      panel.append(list);
    }

  }

  function summaryFacts(target, facts) {
    const details = el("details");
    details.append(el("summary", "Inspect cited facts"));
    for (const [id, value] of Object.entries(facts)) {
      details.append(el("p", id), el("pre", JSON.stringify(value, null, 2)));
    }
    target.append(details);
  }

  function renderInvestigation(target, result) {
    const card = el("section", "", "response-card");
    card.append(el("h3", "Investigation shortlist"),
      el("p", result.lens),
      el("p", result.case_count + (result.case_count === 1 ? " case provided" : " cases provided") +
        " · provider-selected actions with local evidence and wording."));
    if (result.mode !== "mock" && result.usage?.total_tokens !== undefined) {
      card.append(el("p", "Usage reported by provider · " + result.usage.total_tokens + " tokens."));
    }
    {
      const links = el("div", "", "priority-links");
      for (const item of result.priorities) links.append(caseLink(item.case, item.case + " · " + item.alias));
      card.append(links);
    }
    for (const [index, item] of result.priorities.entries()) {
      const section = el("details", "", "response-card");
      section.open = index === 0;
      const heading = el("summary", (index + 1) + ". " + item.case + " · " + item.check);
      section.append(heading, caseLink(item.case, "Locate " + item.case + " · " + item.alias));
      section.append(el("p", item.reason + " [" + item.evidence_ids.join(", ") + "]"),
        el("p", "Potential impact · " + item.impact),
        el("p", "Missing evidence · " + item.missing),
        el("p", "Next check · " + item.next));
      const evidence = casesByKey.get(item.case);
      if (evidence?.pairs.length) {
        const pair = evidence.pairs[0];
        section.append(el("p", "Local geometry · strongest reported IoU " +
          (pair.iou < .001 ? pair.iou.toPrecision(3) : pair.iou.toFixed(3)) +
          (pair.accepted ? " · passes the main rule" : " · below the main rule")));
      }
      summaryFacts(section, item.facts);
      card.append(section);
    }
    card.append(el("p", "Use the recommendation for review. Identity and transfer eligibility require independent verification."));
    target.append(card);
  }

  const references = ids => " [" + ids.join(", ") + "]";
  const factKey = id => id.split("@")[0].split("-").at(-1);

  function factSummary(id, fact) {
    if (fact.concept) {
      const names = {use: "Use / function", storeys: "Storeys", height: "Height"};
      const show = side => {
        if (side.state !== "present") return side.state;
        return side.value === undefined ? "present, kept local" :
          String(side.value) + (side.unit ? " " + side.unit : "");
      };
      const labels = {
        label_difference: "raw labels differ, semantic alignment unverified",
        label_agreement_unverified: "same label text, semantic alignment unverified",
        numeric_difference: "comparable under the recorded basis",
        numeric_agreement: "agreement under the recorded basis",
        verify_compatibility: "check measurement definitions and units",
        missing: "mapped information incomplete",
        unmapped: "fields unmapped",
        verify_value: "check numeric representation",
      };
      let text = names[fact.concept] + " · Primary: " + show(fact.primary) + " / Comparison: " + show(fact.comparison) +
        " · " + (labels[fact.status] || fact.status);
      const direction = {
        comparison_gt_primary: "Comparison is higher than Primary under the recorded basis.",
        primary_gt_comparison: "Primary is higher than Comparison under the recorded basis.",
        equal: "Primary and Comparison are equal under the recorded basis.",
      }[fact.comparison_direction];
      if (direction) text += " · " + direction;
      const delta = fact.difference_under_recorded_basis;
      if (typeof delta === "number") text += " · comparison minus primary " + (delta > 0 ? "+" : "") + delta + " " + fact.comparison_unit;
      if (fact.verified_unit_expression) text += " · comparison expressed as " +
        fact.verified_unit_expression.comparison_m + " m; measurement compatibility still requires verification";
      return text;
    }
    const pair = fact.strongest_pair?.[0];
    if (pair) return "Strongest reported overlap · IoU " + pair.iou.toFixed(3);
    return {
      C: "Candidate class · " + (fact.class || "").replaceAll("_", " "),
      E: fact.near_edge ? "Extent or study-window edge flagged" : "No study-window edge flag on this case",
      A: fact.has_missing_mapped_values ? "Missing mapped information flagged" : "Case aggregate attribute signals",
    }[factKey(id)] || "Local source context";
  }

  function labelled(target, title, content) {
    const row = el("section", "", "analysis-item");
    row.append(el("h4", title), el("p", content));
    target.append(row);
  }

  function renderAnalysis(scroll = false) {
    const panel = get("ai-analysis");
    panel.replaceChildren();
    const key = currentKey();
    const result = activeAnalysis === "investigation" ? investigations.get(goalKey()) :
      key ? explanations.get(caseKey(key)) : null;
    panel.hidden = !result;
    if (!result) return;
    const heading = el("h2", "AI research analysis");
    heading.tabIndex = -1;
    panel.append(heading);
    if (result.error) {
      panel.append(el("p", "Explanation unavailable · " + result.error.replace(/^Explanation unavailable\. /, "")),
        el("p", "The deterministic case evidence and rule-based check are available for this comparison."));
    } else {
      const origin = result.mode === "mock" ? "Mock fixture · no external provider" :
        result.model + " · DeepSeek Responses · " + result.started_utc;
      const area = el("p", origin + " · approval " + result.sha256.slice(0, 12), "analysis-provenance");
      area.title = "Approved request SHA-256 " + result.sha256;
      panel.append(area);
      if (result.explanation) {
        const {case: localCase, primary, supporting_checks: support, facts, supporting_context: context} = result.explanation;
        const summary = el("div", "", "analysis-grid");
        const model = el("section", "", "analysis-column");
        const local = el("section", "", "analysis-column");
        const refs = references(primary.evidence_ids);
        model.append(el("h3", result.mode === "mock" ? "Illustrative fixture wording" : "Model interpretation"),
          el("p", result.lens),
          el("h4", "Primary finding · " + primary.check_label));
        if (primary.claim_type !== "comparable_difference") labelled(model, "Why it matters", primary.why + refs);
        labelled(model, "Possible research consequence", primary.consequence + refs);
        labelled(model, "Remaining uncertainty", primary.missing + refs);
        labelled(model, "Next verification action", primary.next_action + refs);
        if (support.length) labelled(model, "Supporting checks", support.map(row => row.check_label + references(row.evidence_ids)).join(" · "));
        local.append(el("h3", "Verified local evidence"));
        const list = el("ul", "", "analysis-facts");
        for (const [id, fact] of Object.entries(facts)) {
          if (fact.concept || factKey(id) === "O" || primary.evidence_ids.includes(id)) {
            list.append(el("li", factSummary(id, fact) + " [" + id + "]"));
          }
        }
        local.append(list);
        summaryFacts(local, {...facts, ...context});
        const inspect = caseLink(localCase, "Inspect " + localCase + " source attributes ↓");
        inspect.onclick = () => {
          if (get("review-view").hidden) document.querySelector('[data-view="review"]').click();
          if (currentKey() !== localCase) select(localCase);
          get("local-attributes")?.scrollIntoView({block: "center"});
          get("local-attributes")?.focus({preventScroll: true});
        };
        local.append(inspect, el("p", "Local match and field diagnostics remain subject to independent review."));
        summary.append(model, local);
        panel.append(summary);
      } else {
        panel.append(el("p", result.case_count + " cases included · " + result.excluded + " excluded from provider review. " + result.scope));
        renderInvestigation(panel, result);
      }
    }
    if (scroll) {
      panel.scrollIntoView({block: "start"});
      heading.focus({preventScroll: true});
    }
  }

  function renderCase() {
    const key = currentKey();
    const target = get("case-research");
    if (ui.data && key && target) {
      target.replaceChildren(el("p", "Rule-based check · " + ruleCheck(casesByKey.get(key), objective().preset), "case-check"));
    }
    renderAnalysis();
  }

  function goalChanged() {
    const custom = get("research-goal").value === "custom";
    get("goal-text").hidden = !custom;
    invalidateProvider(false);
    if (localBridge) goalChange = goalChange.then(() => api("/api/invalidate", {})).catch(error => message(error.message));
    renderPriorities();
    renderCase();
  }

  function updateApproval() {
    const modeReady = pending && pending.result.mode !== "offline" && pending.result.remaining > 0;
    get("approve-box").disabled = !modeReady;
    get("send-approved").disabled = !modeReady || !get("approve-box").checked;
  }

  function showApproval(result, kind, key, goal) {
    pending = {result, kind, key, goal};
    get("approval-summary").textContent = (result.mode === "mock" ? "Local mock fixture. No external send. " :
      result.mode === "offline" ? "Offline preview. Sending is unavailable. " : "") +
      result.model + " · POST " + result.endpoint + " · " + result.bytes + " bytes · " + result.remaining +
      " attempt(s) remaining · expires in " + result.expires_seconds + " seconds";
    get("approval-scope").textContent = result.case_count + " included · " + result.excluded + " excluded · " + result.locally_evaluated + " evaluated locally. " + result.scope;
    get("approval-values").replaceChildren(el("p", result.shared_field_values.length ?
      "Field values included in this exact body:" : "No raw field values included."));
    if (result.shared_field_values.length) {
      const values = el("ul");
      for (const row of result.shared_field_values) values.append(el("li",
        row.source + " · " + row.field + " · " + row.value + (row.unit ? " " + row.unit : "")));
      get("approval-values").append(values);
    }
    get("approval-digest").textContent = "SHA-256 " + result.sha256;
    get("approval-bytes").textContent = result.body;
    get("approval-bytes").scrollTop = 0;
    get("approve-box").checked = false;
    get("send-approved").textContent = result.mode === "mock" ? "Run approved mock fixture" :
      "Send one approved request";
    updateApproval();
    if (!get("approval-dialog").open) get("approval-dialog").showModal();
  }

  async function prepare(kind, key, goal) {
    const id = ++previewSerial;
    const fingerprint = ui.data.fingerprint;
    pending = null;
    updateApproval();
    get("approval-bytes").textContent = "Preparing the selected evidence locally…";
    get("approval-digest").textContent = "";
    get("approval-values").replaceChildren();
    await goalChange;
    if (id !== previewSerial || goal !== goalKey()) return;
    const sharing = kind === "case" && ui.data.semantic_value_sharing ?
      Array.from(get("share-fields").querySelectorAll(":checked"), input => input.value) : [];
    const request = {...objective(), kind, case: key, fingerprint, sharing,
      pool_mode: kind === "investigation" ? get("investigation-pool").value : "fixed"};
    const queued = previewQueue.then(() => id === previewSerial ? api("/api/preview", request) : null);
    previewQueue = queued.catch(() => {});
    const result = await queued;
    if (!result) return;
    if (id !== previewSerial || goal !== goalKey() || (kind === "case" && currentKey() !== key)) return;
    showApproval(result, kind, key, goal);
    message("Preview prepared locally. No request has been sent to a provider.");
  }

  async function preview(kind, key = null) {
    if (waiting || get("approval-dialog").open) return;
    if (!ui.data) { message("Compare the current layers first."); return; }
    if (!localBridge) {
      message("File mode · start server.py for exact request review. The map and rule-based checks work offline.");
      return;
    }
    const source = kind === "case" ? ui.data.semantic_value_sharing : null;
    get("share-fields").hidden = !source;
    get("sharing-source").textContent = source ? source + " · select only the values you want to send." : "";
    for (const input of get("share-fields").querySelectorAll("input")) input.checked = false;
    waiting = true;
    try {
      await prepare(kind, key, goalKey());
    } catch (error) {
      message(error.message);
    } finally {
      waiting = false;
    }
  }

  get("share-fields").addEventListener("change", async () => {
    const key = currentKey();
    if (!key || !ui.data || !get("approval-dialog").open) return;
    get("approve-box").checked = false;
    try {
      await prepare("case", key, goalKey());
    } catch (error) {
      get("approval-bytes").textContent = error.message;
    }
  });

  async function approve() {
    if (!pending || get("send-approved").disabled || waiting) return;
    const {result, kind, key, goal} = pending;
    waiting = true;
    get("approval-dialog").close();
    message(result.mode === "mock" ? "Running one approved local mock." : "One approved DeepSeek attempt is in progress.");
    try {
      const output = await api("/api/approve", {token: result.token, sha256: result.sha256, approved: true});
      if (goal !== goalKey() || output.fingerprint !== ui.data?.fingerprint) return;
      if (kind === "case") explanations.set(caseKey(key, goal), output);
      else investigations.set(goal, output);
      activeAnalysis = kind;
      if (get("review-view").hidden) document.querySelector('[data-view="review"]').click();
      message(output.mode === "mock" ? "Mock response validated. This fixture contains no model reasoning." :
        "One DeepSeek response validated against the approved case and evidence IDs.");
      renderPriorities();
      renderCase();
      if (kind !== "case" || currentKey() === key) renderAnalysis(true);
    } catch (error) {
      if (goal === goalKey() && (kind !== "case" || currentKey() === key)) {
        message(error.message);
        if (kind === "case") {
          explanations.set(caseKey(key, goal), {error: error.message});
          activeAnalysis = kind;
          renderAnalysis(true);
        }
      }
    } finally {
      waiting = false;
    }
  }

  function invalidateProvider(note) {
    binding++;
    previewSerial++;
    pending = null;
    activeAnalysis = null;
    investigations.clear();
    explanations.clear();
    if (get("approval-dialog").open) get("approval-dialog").close();
    if (note) message(ui.data ? "Choose a goal to investigate the current comparison." : "Compare two datasets to investigate their evidence.");
    renderPriorities();
    renderCase();
  }

  get("research-goal").addEventListener("change", goalChanged);
  get("investigation-pool").addEventListener("change", goalChanged);
  get("goal-text").addEventListener("input", goalChanged);
  get("show-rules").onclick = () => {
    rules = !rules;
    get("show-rules").setAttribute("aria-expanded", String(rules));
    renderPriorities();
  };
  get("investigate").onclick = () => preview("investigation");
  get("approve-box").onchange = updateApproval;
  get("close-approval").onclick = () => get("approval-dialog").close();
  get("approval-dialog").addEventListener("close", () => {
    if (!get("approval-dialog").open) { pending = null; previewSerial++; }
  });
  get("send-approved").onclick = approve;
  get("download-audit").onclick = async () => {
    try {
      saveDownload("berlin-ai-session-audit.json", await api("/api/audit"));
    } catch (error) {
      message(error.message);
    }
  };
  document.addEventListener("inspector-case", renderCase);
  document.addEventListener("inspector-binding", () => {
    invalidateProvider(true);
    get("investigate").disabled = !ui.data;
    get("show-rules").disabled = !ui.data;
  });
  document.addEventListener("inspector-goal-restored", goalChanged);
  get("investigate").disabled = !ui.data;
  get("show-rules").disabled = !ui.data;
  document.addEventListener("inspector-explain", event => preview("case", event.detail));
  if (localBridge) api("/api/status").catch(() => message("Local bridge unavailable. Rule-based review remains available."));
  else showMode(state);
})();

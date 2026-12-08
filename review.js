"use strict";

window.createMappingReview = function ({ currentDataset, dialog, edit }) {
  const engine = window.MappingSuggestions;
  const gis = window.DatasetGIS;
  const el = (id) => document.getElementById(id);
  const fields = () => currentDataset()?.fields ?? [];
  const typeNames = { building: "Building polygons", energy_building: "Building polygons with energy attributes",
    general_polygon: "General polygon layer", unknown: "Unknown polygon dataset" };
  const labels = { supported: "Supported by description", likely: "Likely candidate", ambiguous: "Needs clarification",
    unsupported: "Use as original attribute", unknown: "Meaning unknown" };
  let bound = null, proposal = null, preview = null, proposalEvidence = null, method = "rule", request = 0;
  let providerStatus = null, usage = null;

  function providerLabel(status) {
    if (status.id === "deepseek") {
      const mode = status.test_only ? "Local contract test" :
        status.configured ? "Configured" : "API key not configured";
      const permission = status.external_transmission ? "External request requires approval" : "External transmission disabled";
      return "Local GIS · DeepSeek " + status.model + " · " + mode + " · " + permission;
    }
    return status.id === "gemini" ? "Local GIS · Gemini " + status.model + " · Fictional demo" : "Local · Offline";
  }

  function showProvider(status) {
    providerStatus = status;
    const badge = el("provider-status");
    badge.title = providerLabel(status);
    if (status.id === "deepseek" && !status.test_only) {
      badge.textContent = status.planner_live ? "Live AI Demo · DeepSeek · Approval required" :
        status.external_transmission ? "DeepSeek evidence evaluation · Approval required" : "Offline Demo · Local computation";
    } else badge.textContent = providerLabel(status);
  }

  fetch("/api/mapping/status").then(response => {
    if (!response.ok) throw new Error("Provider status unavailable");
    return response.json();
  }).then(status => {
    el("open-flensburg").hidden = !status.private_demo;
    for (const button of document.querySelectorAll("[data-city-demo]")) {
      button.hidden = !status.local_demos?.includes(button.dataset.cityDemo);
    }
    if (!providerStatus) showProvider(status);
  }).catch(() => {
    if (!providerStatus) el("provider-status").textContent = "Local GIS · Provider status unavailable";
  });

  function usageLine(counts) {
    return [["Input", counts.input_tokens], ["Output", counts.output_tokens],
      ["Reasoning", counts.output_tokens_details?.reasoning_tokens], ["Total", counts.total_tokens]]
      .filter(([, value]) => Number.isInteger(value)).map(([label, value]) => label + " " + value).join(" · ");
  }

  function button(label, handler, className = "secondary-action") {
    const b = document.createElement("button");
    b.type = "button";
    b.className = className;
    b.textContent = label;
    b.onclick = handler;
    return b;
  }

  function text(tag, value, className) {
    const node = document.createElement(tag);
    node.textContent = value;
    if (className) node.className = className;
    return node;
  }

  function declarations(dataset) {
    return dataset.field_declarations ??= Object.create(null);
  }

  function reviewState(dataset) {
    return dataset.mapping_review ??= Object.create(null);
  }

  function reviewToken(dataset) {
    return dataset?.mapping_evidence?.token ?? dataset?.mapping_demo;
  }

  function cancelPreview(dataset, pending) {
    if (pending && reviewToken(dataset)) {
      api("invalidate", { token: reviewToken(dataset), digest: pending.digest }).catch(() => {});
    }
  }

  function dropEvidence(dataset) {
    if (dataset?.mapping_evidence) {
      api("invalidate", { token: dataset.mapping_evidence.token }).catch(() => {});
      delete dataset.mapping_evidence;
    }
  }

  function clear() {
    if (bound !== currentDataset()) dropEvidence(bound);
    cancelPreview(bound, preview);
    proposal = preview = proposalEvidence = usage = null;
    request++;
    bound = currentDataset();
  }

  function mappingChanged() {
    const refreshRules = bound === currentDataset() && proposal && method === "rule";
    dropEvidence(currentDataset());
    clear();
    if (refreshRules) proposal = engine.suggest(engine.profile(bound, declarations(bound)));
  }

  function tell(message, error = false) {
    const node = el("review-status");
    if (node) {
      node.textContent = message;
      node.dataset.error = error;
    }
  }

  async function api(endpoint, value) {
    const reply = await fetch("/api/mapping/" + endpoint, { method: "POST",
      headers: { "Content-Type": "application/json", "X-GIS-Local": "1" }, body: JSON.stringify(value) });
    const body = await reply.json();
    if (!reply.ok) throw new Error(body.error);
    return body;
  }

  function appendFacts(target, facts, title) {
    if (!facts.length) return;
    const details = document.createElement("details");
    details.className = "review-evidence";
    details.append(text("summary", title));
    const list = document.createElement("ul");
    for (const fact of facts) {
      const row = document.createElement("li");
      row.append(text("strong", fact.field + " · " + fact.type.replaceAll("_", " ")),
        text("p", JSON.stringify(fact.value)),
        text("p", fact.source + " · " + fact.method, "scope-note"),
        text("p", fact.population.scope + " · " + fact.population.denominator + " records", "scope-note"),
        text("small", fact.id));
      list.append(row);
    }
    details.append(list);
    target.append(details);
  }

  function show(fieldName = null, note = "") {
    const dataset = currentDataset();
    if (!dataset) return;
    if (dataset !== bound) clear();
    const content = dialog("Understand this dataset");
    const heading = document.createElement("div");
    heading.className = "review-heading";
    heading.append(text("h3", dataset.layer + " · " + dataset.features.length + " features"),
      text("p", "Review the field meaning before opening specialised analysis. These suggestions never save a mapping.", "scope-note"));
    const actions = document.createElement("div");
    actions.className = "review-actions";
    actions.append(button("Generate local suggestions", () => {
      clear();
      method = "rule";
      proposal = engine.suggest(engine.profile(dataset, declarations(dataset)));
      show();
    }, "action-button"), button("Open manual mapping", () => edit(null, null), "text-button"));
    const evidence = dataset.mapping_evidence && !dataset.local_metadata_edited;
    const shared = dataset.mapping_demo && !dataset.local_metadata_edited;
    if (evidence) actions.append(button("Preview real dataset evidence", startPreview));
    if (shared) actions.append(button("Preview fictional AI request", startPreview));
    heading.append(actions);
    heading.append(text("p", proposal ? typeNames[proposal.dataset_type] + " · " +
      ({ rule: "Local rule-based suggestions", mock: "Mock AI response", ai: "Gemini suggestions",
         deepseek: "DeepSeek suggestions", test: "Local contract test · no model inference" })[method] :
      "Local suggestions use the inspected schema and any descriptions you enter.", "review-mode"));
    if (evidence) {
      const status = providerStatus;
      heading.append(text("p", status?.id === "deepseek" ? providerLabel(status) :
        "This experiment previews an approved evidence package locally. External transmission is disabled.", "scope-note"));
    } else if (!shared) heading.append(text("p", dataset.mapping_evidence_unavailable ??
      "Field descriptions and suggestions stay local for this layer.", "scope-note"));
    if (usage && usageLine(usage)) {
      const line = text("p", (method === "test" ? "Fixture token counts · " : "Provider token usage · ") + usageLine(usage), "scope-note");
      line.id = "provider-usage";
      heading.append(line);
    }
    const status = text("p", note, "scope-note");
    status.id = "review-status";
    status.setAttribute("role", "status");
    heading.append(status);
    content.append(heading);
    const attribution = dataset.source_attribution;
    if (attribution?.field_definitions) {
      const details = document.createElement("details");
      details.append(text("summary", attribution.label + " · official field definitions"));
      for (const [field, entry] of Object.entries(attribution.field_definitions)) {
        details.append(text("p", field + " · " + entry.description));
      }
      content.append(details);
    }

    if (preview) {
      const box = document.createElement("div");
      box.className = "review-preview";
      const real = Boolean(preview.evidence);
      const test = preview.provider === "evidence-test";
      const deepseek = preview.provider_status?.id === "deepseek";
      const live = preview.provider === "deepseek";
      box.append(text("strong", deepseek ? "DeepSeek " + preview.provider_status.model +
        (preview.body_sha256 && !live ? " · CMAB V2 local preview only" : " · External request preview") :
        real ? "Real dataset evidence · local preview only" :
        preview.provider === "mock" ? "Mock transport · nothing leaves this device" : "One fictional Gemini request"));
      if (deepseek) {
        box.append(text("p", live ? "External request awaiting approval. Nothing has been sent." :
          "Local preview. No external request has been sent.", "scope-note"));
      }
      box.append(text("p", real ?
        "Only the reviewed field summaries and evidence below are in the proposed body. Source files, coordinates, feature rows, names and identifiers stay local." :
        "Only the reviewed fictional field names, types, descriptions and declared units are included.", "scope-note"));
      if (real) box.append(text("p", preview.evidence.version + " · " + preview.evidence.facts.length + " evidence facts", "scope-note"));
      if (preview.body_sha256) {
        box.append(text("p", (preview.provider_status.configured ? "DEEPSEEK_API_KEY: CONFIGURED" :
          "DEEPSEEK_API_KEY: NOT CONFIGURED") + " · " +
          (preview.provider_status.external_transmission ? "External request requires approval" :
            "External transmission disabled"), "scope-note"));
        box.append(text("p", "CMAB V2 · " + preview.body_bytes + " bytes · Reasoning: " + preview.reasoning, "scope-note"));
      }
      const details = document.createElement("details");
      details.id = "exact-request-preview";
      details.open = real;
      details.append(text("summary", "Exact request body · " + preview.endpoint),
        text("p", Object.entries(preview.headers).map(([name, value]) => name + ": " + value).join(" · ") +
          (preview.body_sha256 ? "" : " · SHA-256 " + preview.digest), "scope-note"));
      if (preview.body_sha256) {
        details.append(text("p", "Request body SHA-256 " + preview.body_sha256, "scope-note"));
      }
      details.append(text("pre", preview.body));
      if (real) {
        appendFacts(box, preview.evidence.facts, "Inspect all evidence facts");
      } else {
        const catalogue = JSON.parse(JSON.parse(preview.body).input).field_catalogue;
        const overview = document.createElement("ul");
        overview.className = "review-catalogue";
        for (const field of catalogue) {
          const item = document.createElement("li");
          item.append(text("strong", field.field + " · " + field.type + (field.unit ? " · " + field.unit : "")),
            text("span", field.description || "No source description supplied."));
          overview.append(item);
        }
        box.append(overview);
      }
      box.append(details);
      if (preview.provider !== "preview-only") {
        const label = document.createElement("label");
        const check = document.createElement("input");
        check.type = "checkbox"; check.id = "review-consent";
        label.append(check, test ? " Approve these exact bytes for the local contract test." :
          live ? " I approve sending these exact evidence bytes to DeepSeek." :
          preview.provider === "mock" ? " Run one mock request using this preview." :
          " I approve this exact fictional request and confirm the configured project has Free Tier access without paid billing.");
        const send = button(test ? "Run local contract test" : live ? "Send one request to DeepSeek" :
          preview.provider === "mock" ? "Run mock request" : "Send one request to Gemini",
        () => runPreview(check.checked), "action-button");
        send.id = "send-mapping-preview"; send.disabled = true;
        check.onchange = () => { send.disabled = !check.checked; };
        box.append(label, send);
      }
      if (real) box.append(button("Reject evidence request", () => {
        cancelPreview(dataset, preview);
        preview = null;
        request++;
        show(null, "Evidence request rejected. Nothing was sent.");
      }, "text-button"));
      content.append(box);
    }

    if (fieldName !== null) {
      const box = document.createElement("div");
      box.className = "review-preview";
      const declaration = Object.hasOwn(declarations(dataset), fieldName) ? declarations(dataset)[fieldName] : {};
      const label = text("label", "Source definition · " + fieldName);
      label.htmlFor = "review-description";
      const description = document.createElement("textarea");
      description.id = "review-description";
      description.rows = 3;
      description.maxLength = 500;
      description.value = declaration.description ?? "";
      const unit = document.createElement("input");
      unit.id = "review-declared-unit";
      unit.placeholder = "Declared original unit, e.g. m²";
      unit.setAttribute("aria-label", "Declared original unit");
      unit.maxLength = 30;
      unit.value = declaration.unit ?? "";
      box.append(label, description, unit, button("Save local description", () => {
        declarations(dataset)[fieldName] = { description: description.value.trim(), unit: unit.value.trim() };
        dataset.metadata_revision = (dataset.metadata_revision ?? 0) + 1;
        dropEvidence(dataset);
        dataset.local_metadata_edited = true;
        if (reviewState(dataset)[fieldName] === "rejected") delete reviewState(dataset)[fieldName];
        clear();
        method = "rule";
        proposal = engine.suggest(engine.profile(dataset, declarations(dataset)));
        show(null, "Description saved. Previous suggestions were replaced by fresh local rules.");
      }, "action-button"));
      content.append(box);
    }

    const table = document.createElement("div");
    table.className = "review-grid";
    const entries = new Map((proposal?.suggestions ?? []).map((s) => [s.field, s]));
    for (const field of fields()) {
      const row = document.createElement("article");
      row.className = "review-field";
      const existing = Object.hasOwn(dataset.mappings, field.name) ? dataset.mappings[field.name] : null;
      const candidate = entries.get(field.name);
      const rejected = !existing && reviewState(dataset)[field.name] === "rejected";
      const content = document.createElement("div");
      content.append(text("h4", field.name), text("p", field.type + " · " + field.missing + " missing" +
        (field.unique_candidate ? " · Unique candidate" : ""), "scope-note"));
      if (Object.hasOwn(declarations(dataset), field.name)) {
        const declaration = declarations(dataset)[field.name];
        if (declaration.description || declaration.unit) content.append(text("p", [declaration.description, declaration.unit].filter(Boolean).join(" · "), "review-description"));
      }
      const meaning = document.createElement("div");
      const role = candidate?.candidate_role ? gis.roles[candidate.candidate_role][0] : null;
      meaning.append(text("strong", existing ? "Validated mapping · " + gis.roles[existing.role][0] :
        rejected ? "Rejected · left unmapped" : role ? role + (candidate.candidate_unit ? " · " + candidate.candidate_unit : "") :
          candidate ? labels[candidate.status] : "No suggestion yet"));
      if (candidate && !rejected) meaning.append(text("p", (role ? labels[candidate.status] + ". " : "") + candidate.reason, "scope-note"));
      if (candidate?.clarification && !rejected) meaning.append(text("p", candidate.clarification, "review-clarification"));
      const retained = existing?.review;
      const knownEvidence = existing && retained?.evidence_pack_version === dataset.reviewed_evidence?.version ?
        dataset.reviewed_evidence : proposalEvidence;
      const refs = existing ? retained?.evidence_refs : candidate?.evidence_refs;
      if (!rejected && knownEvidence && refs?.length) {
        appendFacts(meaning, knownEvidence.facts.filter(fact => refs.includes(fact.id)), "Inspect cited evidence");
      }
      const controls = document.createElement("div");
      controls.className = "review-row-actions";
      if (!existing && !rejected && role) controls.append(button("Review & accept", () => edit(field.name, {
        ...candidate, method: method === "rule" || method === "test" ? method : "ai",
        transport: { ai: "gemini", deepseek: "deepseek", mock: "mock", test: "evidence-test" }[method] ?? null,
        evidence_pack_version: proposalEvidence?.version,
        evidence_definition: proposalEvidence?.facts.find(fact =>
          fact.id === proposalEvidence.gates[field.name]?.ref)?.value?.definition,
      })));
      controls.append(button(existing ? "Review mapping" : "Edit mapping", () => edit(field.name, null), "text-button"));
      controls.append(button("Describe field", () => show(field.name), "text-button"));
      if (candidate && !existing && !rejected) controls.append(button("Leave unmapped", () => {
        reviewState(dataset)[field.name] = "rejected";
        show(null, "Field left unmapped.");
      }, "text-button"));
      row.dataset.field = field.name;
      row.append(content, meaning, controls);
      table.append(row);
    }
    if (!fields().length) table.append(text("p", "This layer has geometry without source attributes.", "scope-note"));
    content.append(table);
  }

  async function startPreview() {
    const dataset = currentDataset();
    const current = ++request;
    const token = reviewToken(dataset);
    cancelPreview(dataset, preview);
    preview = null;
    tell("Preparing the exact local request preview…");
    try {
      const next = await api("preview", { token });
      if (current !== request || !el("dataset-dialog").open) {
        if (next.evidence) api("invalidate", { token, digest: next.digest }).catch(() => {});
        return;
      }
      if (next.evidence && next.evidence.version !== dataset.mapping_evidence?.version) {
        throw new Error("The evidence preview belongs to a different dataset version.");
      }
      if (next.provider_status) showProvider(next.provider_status);
      preview = next;
      show();
    } catch (error) {
      if (current === request) tell(error.message, true);
    }
  }

  async function runPreview(approved) {
    const dataset = currentDataset();
    const pending = preview;
    const current = ++request;
    if (!pending || pending.provider === "preview-only") return;
    preview = null;
    show(null, pending.provider === "deepseek" ? "Submitting the approved request to DeepSeek…" : "Waiting for one response…");
    try {
      const response = await api("suggest", { token: reviewToken(dataset), digest: pending.digest, approved });
      if (response.provider === "deepseek") el("provider-status").textContent =
        "Local GIS · DeepSeek " + pending.provider_status.model + " · External request sent";
      if (current !== request || !el("dataset-dialog").open) return;
      proposal = engine.validate(response.proposal, engine.profile(dataset, declarations(dataset)), pending.evidence);
      proposalEvidence = pending.evidence ?? null;
      if (proposalEvidence) dataset.reviewed_evidence = proposalEvidence;
      method = { "evidence-test": "test", mock: "mock", gemini: "ai", deepseek: "deepseek" }[response.provider];
      usage = response.usage ?? null;
      const note = response.provider === "deepseek" ? "External request sent to DeepSeek. " :
        pending.provider_status?.id === "deepseek" ? "Local contract test completed. No external request was sent. " : "";
      show(null, note + "Suggestions are ready to review. No mappings were applied.");
    } catch (error) {
      if (current === request) tell(error.message + " Manual mapping and local suggestions are available.", true);
    }
  }

  return { show, clear, mappingChanged };
};

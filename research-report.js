"use strict";

(() => {
  const research = typeof module === "object" ? require("./research-result.js") : window.GISResearch;
  const conversation = typeof module === "object" ? require("./research-conversation.js") : window.GISConversation;
  const png = /^data:image\/png;base64,[A-Za-z0-9+/]+={0,2}$/;
  const number = new Intl.NumberFormat("en", {maximumFractionDigits: 3});
  const display = value => value == null ? "—" : typeof value === "number" ? number.format(value) : String(value);
  const decimal = value => value == null ? "—" : value.toFixed(2);
  const label = item => item.kind ? item.id + " · Ranking by " + item.plan.field : item.id + " · " + item.field + " comparison";
  const evidenceTarget = id => "evidence-" + id.replaceAll(":", "-");

  function capture(item, parent, dataset, referenceDrawing) {
    if (!parent || !dataset.provenance.display_extent || !referenceDrawing?.paths.length) return null;
    const eligible = new Set([...parent.populations.A.feature_keys, ...parent.populations.B.feature_keys]);
    const byKey = new Map(dataset.features.map(feature => [feature.key, feature]));
    const stored = keys => keys.map(key => byKey.get(key));
    const scoped = item.kind ? parent.populations[item.lineage.selected_population] : parent.populations.A;
    const matches = stored(scoped.feature_keys);
    const complement = item.kind ? [] : stored(parent.populations.B.feature_keys);
    const ranked = item.kind ? stored(item.ranking.map(row => row.key)) : [];
    if ([...matches, ...complement, ...ranked].some(feature => !feature || feature.geometry_status !== "valid")) return null;

    const canvas = document.createElement("canvas");
    canvas.width = 1080;
    canvas.height = 650;
    const view = window.createMapView({}, canvas);
    view.load(dataset);
    view.style(feature => eligible.has(feature.key) ? "#c4d2c8" : "#e5e8e2");
    view.reference(referenceDrawing);
    view.spatialResult({matches, complement, comparison: true});
    view.results(null, ranked);
    const image = view.capture();
    if (!image || !png.test(image)) return null;
    return Object.freeze({result_id: item.id, format: "image/png", image, captured_at: new Date().toISOString(),
      width: canvas.width, height: canvas.height, legend: item.kind ?
        [scoped === parent.populations.A ? "Group A · saved scope" : "Group B · saved scope", "Ranked primary polygons", "Reference layer"] :
        ["Group A · intersecting", "Group B · non-intersecting", "Reference layer"]});
  }

  function selectedResults(entries, ids) {
    const chosen = new Set(ids);
    for (const id of chosen) {
      const result = entries.get(id)?.result;
      if (!result) throw new Error("Choose a completed research result.");
      if (result.kind === "derived_ranking") chosen.add(result.lineage.parent_id);
    }
    return [...entries].filter(([id]) => chosen.has(id)).map(([,entry]) => entry);
  }

  function resultData(item, technical) {
    if (item.kind) {
      return {...item, ranking: item.ranking.map(({key, value}) => technical ? {key, value} : {value})};
    }
    const group = ({feature_keys, ...population}) => technical ? {...population, feature_keys} : population;
    return {...item, populations: {eligible: item.populations.eligible,
      A: group(item.populations.A), B: group(item.populations.B)}};
  }

  const rankDefinition = item => item.lineage.primary?.source_attribution?.field_definitions?.[item.plan.field];

  function reportTables(item) {
    if (item.kind) return [{
      id: item.id + "-ranking", result_id: item.id, unit: rankDefinition(item)?.unit ?? "Original values · units unverified",
      columns: ["rank","field","value"], rows: item.ranking.map(({value}, i) => [i+1, item.plan.field, value]),
    }];
    const {A, B} = item.populations;
    return [{
      id: item.id + "-comparison", result_id: item.id, unit: "Percent and percentage points",
      columns: ["field","category","a_count","a_population","a_valid","a_missing","a_percent",
        "b_count","b_population","b_valid","b_missing","b_percent","difference_pp"],
      rows: item.categories.map(row => [item.field,row.category,row.a_count,A.population,A.valid,A.missing,row.a_percent,
        row.b_count,B.population,B.valid,B.missing,row.b_percent,row.difference_pp]),
    },{
      id: item.id + "-populations", result_id: item.id, unit: "Features",
      columns: ["group","population","valid","missing","definition"],
      rows: [["A",A.population,A.valid,A.missing,A.definition],["B",B.population,B.valid,B.missing,B.definition]],
    }];
  }

  function assemble({entries, resultIds, explanationIds, turns, title, maps = true, technical = false,
      id = crypto.randomUUID(), created = new Date().toISOString()}) {
    const selected = selectedResults(entries, resultIds);
    if (!selected.length) throw new Error("Choose at least one completed result.");
    const lookup = new Map(selected.map(entry => [entry.result.id, entry.result]));
    const included = new Set(explanationIds);
    const explanations = turns.filter(turn => included.has(turn.id) && turn.status === "Completed" && turn.answer)
      .map(turn => {
        const [parent] = turn.referenced_result_ids;
        const item = lookup.get(parent);
        if (!item?.populations) throw new Error("Include the source comparison for the selected explanation.");
        const claims = conversation.validateStoredExplanation(turn.answer, item);
        return {id: turn.id, result_id: item.id, question: turn.question, origin: turn.origin, claims};
      });
    if (explanations.length !== included.size) throw new Error("Select completed explanations from the included research.");

    const results = selected.map(({result, snapshot, historical, identities}) => ({
      artifact: resultData(result, technical),
      historical,
      map_status: !maps ? "excluded" : snapshot?.result_id === result.id && png.test(snapshot.image) ?
        historical ? "historical_snapshot" : "snapshot" : "unavailable",
      snapshot: maps && snapshot?.result_id === result.id && png.test(snapshot.image) ? snapshot : null,
      ...(technical && result.kind ? {ranked_source_ids: identities} : {}),
    }));
    const evidence = selected.flatMap(({result}) => result.kind ?
      [{id:result.evidence.id, type:"calculation_method", detail:[result.evidence.selection_method,
        result.evidence.missing_policy,result.evidence.limitation].join(" ")}] :
      conversation.evidencePack(result).evidence.map(({alias, ...item}) => item));
    // Take one detached snapshot for all exports. Subsequent UI changes cannot affect its content.
    return structuredClone({
      manifest:{version:"research-report-v1", id, title:title.trim().slice(0,160) || "Spatial research report", created_at:created,
        results:results.map(({artifact, map_status, historical}) => ({id:artifact.id, origin:artifact.plan_origin, map_status, historical})),
        explanation_ids:explanations.map(turn => turn.id), includes_maps:results.some(row => row.snapshot),
        technical_feature_identifiers:technical},
      results, explanations, evidence,
      tables:selected.flatMap(({result}) => reportTables(result)),
    });
  }

  const standaloneStyles = ` 
    :root{color:#152f32;background:#e8eee8;font:16px/1.53 system-ui,sans-serif}
    *{box-sizing:border-box}
    body{margin:0}
    main{max-width:980px;margin:auto;padding:clamp(20px,5vw,62px);background:#fffefa}
    header{border-top:7px solid #24635d;padding:22px 0 12px}
    h1{font-size:clamp(1.7rem,5vw,2.85rem);line-height:1.13;letter-spacing:-.03em;margin:0 0 .4em}
    h2{color:#214e49;margin:1.4em 0 .35em;border-bottom:1px solid #c5d6cd;padding-bottom:.25em}
    h3{margin:1em 0 .4em}
    p{margin:.5em 0}
    nav{padding:.75em 0;border-bottom:1px solid #c5d6cd;display:flex;flex-wrap:wrap;gap:.45em 1.2em}
    a{color:#155952;text-decoration-thickness:1px;text-underline-offset:.18em}
    small,.note,figcaption{color:#405c56}
    ul{padding-left:1.3em} li{margin:.35em 0}
    th,td{border-bottom:1px solid #d6e0d9;text-align:left;padding:.38em .52em}
    th{background:#e8f0e9} table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
    figure{margin:1em 0;padding:.6em;border:1px solid #bdcfc4}
    img{display:block;width:100%;height:auto}
    figcaption{font-size:.875em;margin:.45em 0}
    strong,td,li,p{overflow-wrap:anywhere}
    .map-legend{display:flex;flex-wrap:wrap;gap:.5em 1em;font-size:.86em;margin:.4em 0}
    .map-legend span::before{content:"";display:inline-block;width:1em;margin-right:.35em;border-bottom:3px solid #a04b26;vertical-align:middle}
    .map-legend span:nth-child(2)::before{border-color:#237a69}
    .map-legend span:nth-child(3)::before{border-color:#4557a4;border-bottom-style:dashed}
    .ranking-map .map-legend span:nth-child(2)::before{border-color:#0a7770}
    .research-chart{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.3em .65em;margin:.6em 0;font-size:.86em}
    meter{display:block;width:100%;height:.65em}
    meter::-webkit-meter-bar{background:#e1e9e4;border:0}
    .research-a meter::-webkit-meter-optimum-value{background:#a04b26}
    .research-b meter::-webkit-meter-optimum-value{background:#237a69}
    @page{margin:13mm}
    @media print{
      :root{background:white;font-size:10pt;print-color-adjust:exact;-webkit-print-color-adjust:exact}
      main{width:auto;padding:0}
      h1,h2,h3{break-after:avoid}
      figure,.research-chart,tr{break-inside:avoid}
      thead{display:table-header-group}
      figure img{max-height:120mm;object-fit:contain}
      nav{display:none}
    }
  `;

  function standalone(report, doc = document.implementation.createHTMLDocument()) {
    const {manifest, results, explanations, evidence} = report;
    doc.documentElement.lang = "en";
    doc.title = manifest.title;
    const element = (tag, content = "") => Object.assign(doc.createElement(tag), {textContent:String(content)});
    const meta = doc.createElement("meta");
    meta.setAttribute("charset","utf-8");
    const viewport = doc.createElement("meta");
    viewport.name = "viewport";
    viewport.content = "width=device-width, initial-scale=1";
    const policy = doc.createElement("meta");
    policy.httpEquiv = "Content-Security-Policy";
    policy.content = "default-src 'none'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'";
    doc.head.prepend(meta, viewport, policy);
    doc.head.append(element("style", standaloneStyles));
    const main = element("main"), header = element("header");
    const nav = element("nav");
    nav.setAttribute("aria-label","Report contents");
    const link = (target, text) => Object.assign(element("a", text), {href:"#"+target});
    function section(id, heading) {
      const node = element("section");
      node.id = id;
      node.append(element("h2", heading));
      main.append(node);
      nav.append(link(id, heading));
      return node;
    }
    function table(headers, rows) {
      const node = element("table"), head = node.createTHead().insertRow(), body = node.createTBody();
      for (const value of headers) {
        const cell = element("th",value);
        cell.scope = "col";
        head.append(cell);
      }
      for (const row of rows) {
        const tr = body.insertRow();
        for (const value of row) tr.append(element("td", display(value)));
      }
      return node;
    }
    function sourcedList(target, identity, role) {
      const at = identity.source_attribution ?? {};
      target.append(element("h3", role + " · " + identity.layer), element("p",
        [at.label, "Dataset version " + identity.dataset_version, "Source CRS " + identity.source_crs, at.license].filter(Boolean).join(" · ")));
      for (const value of [at.citation, at.attribution, at.article, at.dataset, at.copyright,
        at.snapshot_utc && "Source snapshot " + at.snapshot_utc]) {
        if (value) target.append(element("p", value));
      }
      target.append(element("p", "Source SHA-256 " + identity.source_sha256));
    }
    function citations(target, ids) {
      const line = element("p", "Evidence ");
      ids.forEach((id, index) => {
        if (index) line.append(" · ");
        line.append(link(evidenceTarget(id), id));
      });
      target.append(line);
    }
    function mapFigure(target, entry) {
      const {artifact, snapshot, map_status: status} = entry;
      if (!snapshot) {
        target.append(element("p", status === "excluded" ? "Map omitted by report selection." :
          "Map unavailable. No valid snapshot is stored for this result."));
        return;
      }
      const figure = element("figure");
      if (artifact.kind) figure.className = "ranking-map";
      const image = element("img");
      image.src = snapshot.image;
      image.width = snapshot.width;
      image.height = snapshot.height;
      image.alt = "Verified map for " + label(artifact);
      const legend = element("div");
      legend.className = "map-legend";
      legend.append(...snapshot.legend.map(value => element("span",value)));
      const source = artifact.kind ? artifact.lineage : artifact.method.relationship;
      figure.append(image, legend, element("figcaption", (status === "historical_snapshot" ? "Historical snapshot · " : "") +
        snapshot.result_id + " · " + source.primary.layer + " × " + source.reference.layer +
        " · projected metre grid · " + snapshot.captured_at + " · no basemap"));
      target.append(figure);
    }

    header.append(element("h1", manifest.title), element("small", manifest.created_at + " · " + manifest.id),
      element("p", manifest.results.length + " verified results · " + explanations.length + " selected validated explanations"));
    if (manifest.includes_maps) header.append(element("p", "This local report includes geographic map images."));
    main.append(header, nav);
    const executive = section("summary", "Executive summary");
    const questions = section("questions", "Research questions");
    const sources = section("sources", "Data sources and study population");
    const methods = section("methods", "Analysis methods");
    const comparison = section("comparison", "Spatial comparison");
    const rankings = results.some(({artifact}) => artifact.kind) ? section("ranking", "Derived analysis") : null;
    const findings = section("findings", "Validated findings and evidence");
    const limits = section("limitations", "Methodological limitations");
    const reproducibility = section("provenance", "Reproducibility and provenance");
    const seenSources = new Set();
    for (const entry of results) {
      const item = entry.artifact;
      const title = label(item);
      questions.append(element("h3", title), element("p", item.question));
      if (entry.historical) questions.append(element("small", "Historical result at report creation"));
      if (item.kind) {
        const {lineage, totals, plan} = item;
        executive.append(element("p", title + " retained " + item.ranking.length + " ranks from group " + lineage.selected_population +
          " of " + lineage.parent_id + "."));
        methods.append(element("h3", title), element("p", item.evidence.selection_method),
          ...item.evidence.trace.filter(step => step.operation === "filter_eq").map(step => element("p",
            step.condition.field + " = " + JSON.stringify(step.condition.value) + " · " + step.limitation)),
          element("p", item.evidence.missing_policy));
        rankings.append(element("h3", title), element("p", "Parent " + lineage.parent_id + " · group " +
          lineage.selected_population + " · " + lineage.definition),
          table(["In parent group","After filter","Eligible","Missing"],[[totals.scope,totals.filtered,totals.eligible,totals.missing]]),
          table(["Rank",plan.field + (rankDefinition(item)?.unit ? " (" + rankDefinition(item).unit + ")" : "")],
            item.ranking.map(({value}, i) => [i+1,value])),
          element("p", rankDefinition(item)?.description ?? "Ranking by original values. Units are unverified."));
        mapFigure(rankings, entry);
        citations(rankings, [lineage.parent_id + ":v1:populations", item.evidence.id]);
        limits.append(element("p", item.evidence.limitation));
      } else {
        const {relationship, denominator} = item.method;
        executive.append(element("p", title + " includes " + display(item.populations.eligible) + " eligible primary features."));
        for (const role of ["primary","reference"]) {
          const identity = relationship[role];
          const key = role + ":" + identity.dataset_id + ":" + identity.source_sha256;
          if (!seenSources.has(key)) {
            seenSources.add(key);
            sourcedList(sources, identity, role === "primary" ? "Primary" : "Reference");
          }
        }
        const {A,B} = item.populations;
        sources.append(element("h3", title), table(["Group","Features","Valid","Missing"],[
          ["A",A.population,A.valid,A.missing],["B",B.population,B.valid,B.missing],
        ]), element("p", "A · " + A.definition), element("p", "B · " + B.definition),
        element("p", "Usable reference polygons " + display(relationship.reference_usable_population) +
          " · primary / reference geometry excluded " + relationship.primary_excluded_geometry + " / " + relationship.reference_excluded_geometry));
        methods.append(element("h3",title), ...[relationship.method,relationship.boundary_rule,relationship.deduplication,
          relationship.invalid_geometry_policy,denominator].map(value => element("p",value)));
        comparison.append(element("h3",title), table(["Original category","A count","A share %","B count","B share %","A − B pp"],
          item.categories.map(row => [row.category,row.a_count,decimal(row.a_percent),row.b_count,decimal(row.b_percent),decimal(row.difference_pp)])),
          research.createChart(item.categories,display,doc), element("p", denominator + " A minus B is in percentage points. — indicates an unavailable share."));
        mapFigure(comparison, entry);
        citations(comparison, [item.id + ":v1:distribution", item.id + ":v1:method", item.id + ":v1:populations"]);
        limits.append(element("h3",title), ...[item.method.definition_status,item.method.limitations,relationship.limitation]
          .map(value => element("p",value)));
      }
      const details = element("p", title + " · " + item.plan_origin + " · " + item.plan.operation);
      reproducibility.append(details);
      if (!item.kind) reproducibility.append(element("p", "Calculation CRS " + item.method.relationship.calculation_crs));
    }
    for (const {artifact:item} of results.filter(({artifact}) => !artifact.kind)) {
      const related = explanations.filter(turn => turn.result_id === item.id);
      if (!related.length) {
        findings.append(element("h3",label(item) + " · Deterministic local summary"));
        const row = item.summary.largest_difference;
        if (row) {
          const claim = conversation.localExplanation(item)[0];
          findings.append(element("p",conversation.explanationText(claim,item,"")));
          citations(findings,claim.evidence_refs);
        } else findings.append(element("p","A difference is unavailable because a group has no valid category values."));
      }
      for (const turn of related) {
        findings.append(element("h3",item.id + " · " + turn.origin),element("p",turn.question));
        questions.append(element("p",turn.question));
        for (const claim of turn.claims) {
          findings.append(element("p",conversation.explanationText(claim,item,turn.question)));
          citations(findings,claim.evidence_refs);
        }
      }
    }
    const index = element("ul");
    for (const ref of evidence) {
      const row = element("li");
      row.id = evidenceTarget(ref.id);
      row.append(element("strong",ref.id + " · " + ref.type.replaceAll("_"," ")),element("p",ref.detail));
      index.append(row);
    }
    findings.append(element("h3","Evidence index"),index);
    reproducibility.append(element("p","The JSON record contains selected results, plans, lineage, evidence and table definitions. " +
      "Recalculation requires the original source datasets and a compatible GIS runtime."));
    doc.body.append(main);
    return "<!doctype html>\n" + doc.documentElement.outerHTML;
  }

  function csv({columns, rows}) {
    const field = value => {
      if (value == null) return "";
      if (typeof value === "number") return String(value);
      const text = String(value);
      const protectedText = /^[\s\u0000-\u001f\u007f]*[=+\-@＝＋－＠]/u.test(text) || /^[\t\r\n]/u.test(text) ?
        "'" + text : text;
      return '"' + protectedText.replaceAll('"','""') + '"';
    };
    return [columns,...rows].map(row => row.map(field).join(",")).join("\r\n") + "\r\n";
  }

  function jsonRecord(report) {
    return JSON.stringify({...report, results:report.results.map(({snapshot, ...entry}) => ({
      ...entry, snapshot:snapshot ? {...snapshot, image:undefined} : null,
    }))},null,2) + "\n";
  }

  function createPanel({history, thread, currentPair, activeResult}) {
    const el = id => document.getElementById(id);
    const dialog = el("report-dialog");
    const resultList = el("report-results"), explanationList = el("report-explanations");
    const frame = el("report-frame"), status = el("report-status"), downloads = el("report-downloads");
    let built = null, previewURL = null, choices = null;
    function preferences() {
      return {title: el("report-title").value, maps: el("report-map-option").checked,
        technical: el("report-technical").checked, results: choices?.results ?? [], explanations: choices?.explanations ?? []};
    }
    function restore(settings) {
      choices = {results: settings.results, explanations: settings.explanations};
      el("report-title").value = settings.title;
      el("report-map-option").checked = settings.maps;
      el("report-technical").checked = settings.technical;
      invalidate();
    }

    function options(container, values, getLabel, checked) {
      container.replaceChildren(...values.map(value => {
        const label = document.createElement("label");
        const box = document.createElement("input");
        box.type = "checkbox";
        box.value = value.id;
        box.checked = checked.has(value.id);
        label.append(box, " ", getLabel(value));
        return label;
      }));
    }
    const selected = container => [...container.querySelectorAll("input:checked")].map(box => box.value);
    const invalidate = () => {
      if (previewURL) URL.revokeObjectURL(previewURL);
      previewURL = null;
      built = null;
      frame.removeAttribute("src");
      frame.hidden = downloads.hidden = true;
      status.textContent = "";
    };
    function refreshExplanations() {
      const picked = new Set(selectedResults(history, selected(resultList)).map(entry => entry.result.id));
      const matched = thread.list().filter(turn => turn.status === "Completed" && turn.answer &&
        turn.referenced_result_ids.every(id => picked.has(id)));
      const previous = new Map([...explanationList.querySelectorAll("input")].map(box => [box.value,box.checked]));
      options(explanationList, matched, turn => turn.origin + " · " + turn.question,
        new Set(matched.filter(turn => previous.get(turn.id) !== false).map(turn => turn.id)));
      el("report-none").hidden = matched.length > 0;
    }
    function open() {
      const pair = currentPair();
      const entries = [...history.values()];
      options(resultList, entries.map(entry => entry.result), item => {
        const entry = history.get(item.id);
        return label(item) + (item.kind ? " · includes parent " + item.lineage.parent_id : "") +
          (entry.pair !== pair ? " · historical" : "") + (!entry.snapshot ? " · map unavailable" : "");
      }, new Set(choices?.results.length ? choices.results : [activeResult()]));
      explanationList.replaceChildren();
      refreshExplanations();
      if (choices?.explanations !== null && choices?.results.length) {
        for (const box of explanationList.querySelectorAll("input")) box.checked = choices.explanations.includes(box.value);
      }
      invalidate();
      dialog.showModal();
    }
    el("report-open").onclick = open;
    el("project-report").onclick = open;
    resultList.onchange = () => { refreshExplanations(); invalidate(); };
    explanationList.onchange = el("report-map-option").onchange = el("report-technical").onchange =
      el("report-title").oninput = invalidate;
    el("report-close").onclick = () => dialog.close();
    dialog.addEventListener("close", invalidate);

    function blob(text, type) {
      return URL.createObjectURL(new Blob([text], {type:type + ";charset=utf-8"}));
    }
    function download(name, text, type) {
      const url = blob(text,type), anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = name;
      anchor.click();
      setTimeout(() => URL.revokeObjectURL(url), 30000);
    }

    el("report-generate").onclick = () => {
      invalidate();
      try {
        const pair = currentPair();
        const entries = new Map([...history].map(([id, entry]) => [id, {...entry,historical:entry.pair !== pair}]));
        const report = assemble({entries, resultIds:selected(resultList), explanationIds:selected(explanationList),
          turns:thread.list(), title:el("report-title").value, maps:el("report-map-option").checked,
          technical:el("report-technical").checked});
        const html = standalone(report);
        built = {report, html};
        choices = {results: selected(resultList), explanations: selected(explanationList)};
        previewURL = blob(html,"text/html");
        frame.src = previewURL;
        frame.hidden = downloads.hidden = false;
        status.textContent = report.results.length + " results · " + report.explanations.length + " explanations · " +
          report.results.filter(entry => entry.snapshot).length + " maps · " +
          report.results.filter(entry => entry.map_status === "unavailable").length + " maps unavailable.";
        const tables = el("report-csv-links");
        tables.replaceChildren(...report.tables.map(entry => {
          const button = document.createElement("button");
          button.type = "button";
          button.dataset.table = entry.id;
          button.className = "secondary-action";
          button.textContent = "CSV · " + entry.id;
          button.onclick = () => download(entry.id + ".csv", csv(entry), "text/csv");
          return button;
        }));
      } catch (error) {
        status.textContent = error.message;
      }
    };
    el("report-html").onclick = () => { if (built) download("research-report.html",built.html,"text/html"); };
    el("report-json").onclick = () => {
      if (built) download(built.report.manifest.technical_feature_identifiers ? "research-record-technical.json" :
        "research-record.json",jsonRecord(built.report),"application/json");
    };
    el("report-print").onclick = () => {
      if (!built) return;
      const url = blob(built.html,"text/html");
      window.open(url,"_blank","noopener");
      setTimeout(() => URL.revokeObjectURL(url),60000);
      status.textContent = "Print view opened. Use your browser’s Print command to print or save as PDF.";
    };
    return {preferences, restore};
  }

  const core = {assemble, standalone, csv, jsonRecord, capture, createPanel};
  if (typeof module === "object") module.exports = core;
  else window.GISReport = core;
})();

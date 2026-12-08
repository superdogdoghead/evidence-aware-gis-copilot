"use strict";

(() => {
  const gis = typeof module === "object" ? require("./dataset.js") : window.DatasetGIS;
  const denominator = "Percentages use features with a valid category, separately within each group.";
  const limitation = "This is a descriptive comparison of the supplied layers. It does not establish building identity, coverage, causes or statistical significance.";
  const definitions = "The calculation uses observed source labels. It applies no verified semantic definition to these categories.";
  const freeze = value => {
    if (value && typeof value === "object" && !Object.isFrozen(value)) {
      Object.values(value).forEach(freeze);
      Object.freeze(value);
    }
    return value;
  };

  function create({id, question, bound, dataset, datasetView, field, spatial}) {
    const relation = spatial.relationship;
    if (!relation.reference_usable_population) throw new Error("The reference layer has no usable geometry for a comparison.");
    const eligible = new Set(spatial.eligible_keys), matches = new Set(spatial.keys);
    if (eligible.size !== spatial.eligible_keys.length || eligible.size !== relation.primary_eligible_population ||
        matches.size !== spatial.keys.length || matches.size !== relation.matched_population ||
        [...matches].some(key => !eligible.has(key))) {
      throw new Error("The intersection response cannot be partitioned into distinct eligible features.");
    }
    const a = [], b = [];
    for (const feature of dataset.features) {
      if (eligible.has(feature.key)) (matches.has(feature.key) ? a : b).push(feature);
    }
    if (a.length !== matches.size || a.length + b.length !== eligible.size) {
      throw new Error("The comparison population does not match the active layer.");
    }
    const summarize = (features, definition) => {
      const categories = gis.categoryCounts(features, field, datasetView);
      const valid = categories.reduce((total, row) => total + row.count, 0);
      return {definition, population: features.length, valid, missing: features.length - valid,
        feature_keys: features.map(feature => feature.key), categories};
    };
    const A = summarize(a, "Eligible primary polygons intersecting at least one usable reference polygon.");
    const B = summarize(b, "Eligible primary polygons with no intersection in the supplied reference layer.");
    const countsA = new Map(A.categories.map(row => [row.value, row.count]));
    const countsB = new Map(B.categories.map(row => [row.value, row.count]));
    const categories = [...new Set([...countsA.keys(), ...countsB.keys()])]
      .sort((left,right) => String(left).localeCompare(String(right),"en"))
      .map(category => {
        const a_count = countsA.get(category) ?? 0, b_count = countsB.get(category) ?? 0;
        const a_percent = A.valid ? 100 * a_count / A.valid : null;
        const b_percent = B.valid ? 100 * b_count / B.valid : null;
        return {category, a_count, b_count, a_percent, b_percent,
          difference_pp: a_percent === null || b_percent === null ? null : a_percent - b_percent};
      });
    const largest = categories.reduce((best,row) => row.difference_pp !== null &&
      (best === null || Math.abs(row.difference_pp) > Math.abs(best.difference_pp)) ? row : best, null);
    const sourceDefinition = relation.primary.source_attribution?.field_definitions?.[field.name]?.description;
    const definitionStatus = sourceDefinition ? sourceDefinition + " The comparison uses the original category labels." : definitions;
    return freeze(structuredClone({
      id, question, plan: bound.plan, plan_origin: bound.origin, field: field.name,
      method: {relationship: relation, denominator, definition_status: definitionStatus, limitations: limitation},
      populations: {eligible: eligible.size, A, B},
      categories,
      summary: {largest_difference: largest,
        evidence_refs: ["local:partition", "local:distributions", "local:source-schema"]},
      evidence: [
        {id:"local:partition", title:"Spatial partition", detail:relation.method + " " + relation.boundary_rule},
        {id:"local:distributions", title:"Category counts and denominators", detail:denominator},
        {id:"local:source-schema", title:"Observed source schema", detail:field.name + " · " + field.type + ". " + definitionStatus},
      ],
      trace: [
        {operation:"intersects", input:relation.primary_population, reference_usable:relation.reference_usable_population,
          excluded_primary:relation.primary_excluded_geometry, excluded_reference:relation.reference_excluded_geometry, matched:a.length},
        {operation:"partition", eligible:eligible.size, intersecting:a.length, non_intersecting:b.length},
        {operation:"compare_group_count", field:field.name, denominator_A:A.valid, denominator_B:B.valid,
          missing_A:A.missing, missing_B:B.missing, category_count:categories.length},
      ],
    }));
  }

  function pairKey(context) {
    if (!context?.referenceToken || !context.reference) return null;
    const identity = layer => [layer.analysis_source, layer.id, layer.schema_version,
      layer.provenance.fingerprint_sha256, layer.revision];
    return JSON.stringify([identity(context.dataset), identity(context.reference), context.referenceToken]);
  }

  function render(card, item, {format, table, apply, mode, stale}) {
    const make = (tag, value, className) => Object.assign(document.createElement(tag), {textContent:value, ...(className ? {className} : {})});
    const {A,B,eligible} = item.populations;
    const pct = value => value === null ? "—" : value.toFixed(2) + "%";
    const points = value => value === null ? "—" : (value > 0 ? "+" : "") + value.toFixed(2);
    const largest = item.summary.largest_difference;
    card.replaceChildren(make("h4","Locally verified research comparison"),make("p",item.question),
      make("p",item.plan_origin + " · " + item.method.relationship.primary.layer + " × " + item.method.relationship.reference.layer,"scope-note"),
      make("p",stale ? "Historical result · participating layer or reference binding changed. Overlay unavailable." :
        "Current layer pair · " + format(eligible) + " eligible primary features.","scope-note"));
    if (largest && largest.difference_pp !== 0) {
      const finding = make("div","","research-finding");
      finding.append(make("span","Largest observed difference"),
        make("strong",format(largest.category)), make("b",points(largest.difference_pp) + " pp"),
        make("small",pct(largest.a_percent) + " in A · " + pct(largest.b_percent) + " in B"));
      card.append(finding);
    } else {
      card.append(make("p",largest ? "Observed shares are equal across the displayed categories." :
        "A category-share difference is unavailable because a group has no valid values.","scope-note"));
    }
    const controls = document.createElement("fieldset");
    controls.className = "research-map-controls";
    controls.append(make("legend","Map groups"));
    for (const [view,label,style] of [["both","Both groups",""],["a","A · Intersecting","research-a"],
        ["b","B · Non-intersecting","research-b"],["original","Original layer",""]]) {
      const button = make("button",label,"text-button " + style);
      button.type = "button";
      button.disabled = stale;
      button.dataset.view = view;
      button.setAttribute("aria-pressed",String(view === mode));
      button.onclick = () => apply(view);
      controls.append(button);
    }
    const toolbar = make("div","","comparison-toolbar");
    toolbar.append(controls);
    const population = make("div","","comparison-population");
    for (const [id,label,group] of [["a","A · Intersecting",A],["b","B · Non-intersecting",B]]) {
      const tile = make("div","","population-tile research-" + id);
      tile.append(make("span",label),make("strong",format(group.population)),
        make("small",format(group.valid) + " valid · " + format(group.missing) + " missing"));
      population.append(tile);
    }
    toolbar.append(population);
    card.append(toolbar);
    card.append(make("p",denominator + " A − B is in percentage points. — means unavailable.","scope-note"));
    const breakdown = make("div","","comparison-breakdown");
    breakdown.append(table(["Category","A · n (%)","B · n (%)","A − B pp"],item.categories.map(row => [
      format(row.category),format(row.a_count) + " (" + pct(row.a_percent) + ")",
      format(row.b_count) + " (" + pct(row.b_percent) + ")",points(row.difference_pp),
    ])));
    const chartDetails = document.createElement("details");
    chartDetails.open = true;
    chartDetails.append(make("summary","Category shares"),createChart(item.categories, format));
    breakdown.append(chartDetails);
    card.append(breakdown);
    card.append(make("p",limitation,"scope-note"));
    const details = document.createElement("details");
    details.append(make("summary","Evidence and method"),make("p","Verified method: " + item.method.relationship.method),
      make("p",item.method.definition_status),make("p",item.method.relationship.limitation));
    const refs = document.createElement("ul");
    for (const reference of item.evidence) {
      if (item.summary.evidence_refs.includes(reference.id)) refs.append(make("li",reference.title + " · " + reference.detail));
    }
    const raw = document.createElement("details");
    raw.append(make("summary","Validated plan and result JSON"),make("pre",JSON.stringify(item,null,2)));
    details.append(refs,raw);
    card.append(details);
  }

  function createChart(categories, format, doc = document) {
    const pct = value => value === null ? "—" : value.toFixed(2) + "%";
    const make = (tag, value, className = "") => Object.assign(doc.createElement(tag), {textContent:value, className});
    const chart = doc.createElement("div");
    chart.className = "research-chart";
    chart.setAttribute("aria-label","Category share, with A first and B second in each pair");
    for (const row of categories) {
      chart.append(make("span",format(row.category)));
      for (const [code,value] of [["a",row.a_percent],["b",row.b_percent]]) {
        const label = make("label",code.toUpperCase() + " · " + pct(value),"research-" + code);
        if (value !== null) {
          const bar = doc.createElement("meter");
          bar.min = 0; bar.max = 100; bar.value = value;
          label.append(bar);
        }
        chart.append(label);
      }
    }
    return chart;
  }

  const research = {create,pairKey,render,createChart};
  if (typeof module === "object") module.exports = research;
  else window.GISResearch = research;
})();

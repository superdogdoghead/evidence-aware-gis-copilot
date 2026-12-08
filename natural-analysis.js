"use strict";

(() => {
  const gis = typeof module === "object" ? require("./dataset.js") : window.DatasetGIS;
  const research = typeof module === "object" ? require("./research-result.js") : window.GISResearch;
  const conversation = typeof module === "object" ? require("./research-conversation.js") : window.GISConversation;
  const keys = ["status", "operation", "scope", "field", "sort_direction", "limit", "message"];
  const filterKeys = ["field", "operator", "value"];
  const scopes = ["full_layer", "selected_region", "within_distance", "intersects_layer"];
  const groupTypes = ["text", "boolean"];
  const operationLabels = {count_features: "Count features", group_count: "Count by category",
    compare_group_count: "Compare category distributions", rank_features: "Rank features"};
  const scopeLabel = scope => ({selected_region: "Selected rectangle", within_distance: "Within distance of analysis point",
    intersects_layer: "Intersects reference layer", full_layer: "Full layer"})[scope];
  const validRadius = distance => Number.isFinite(distance) && distance >= 1 && distance <= 10000;
  const abstain = (status, message) => ({status, operation: null, scope: null, field: null, sort_direction: null, limit: null, message});
  const ready = (operation, scope, field = null, sort_direction = null, limit = null) =>
    ({status: "ready", operation, scope, field, sort_direction, limit, message: null});
  const bindingKey = (context) => context ? JSON.stringify([context.dataset.id, context.dataset.schema_version,
    context.dataset.layer, context.dataset.provenance.fingerprint_sha256, context.dataset.revision, context.snapshot, context.anchor ?? null, context.anchorRevision ?? 0,
    research.pairKey(context), context.referenceRevision ?? 0]) : null;
  const rawFields = (dataset) => dataset.fields.filter((field) => ["number", ...groupTypes].includes(field.type));
  const hasKeys = (value, names) => value && typeof value === "object" && !Array.isArray(value) &&
    Object.keys(value).length === names.length && names.every(key => Object.hasOwn(value, key));
  const compatibleValue = (kind, value) =>
    (kind === "text" && typeof value === "string" && Array.from(value).length <= 500) ||
    (kind === "boolean" && typeof value === "boolean") ||
    (kind === "number" && Number.isFinite(value) && (!Number.isInteger(value) || Number.isSafeInteger(value)));
  const fieldMeta = (dataset, name) => rawFields(dataset).find(field => field.name === name);
  const attribute = (meta) => meta ? {name: meta.name, kind: "attribute", type: meta.type} : null;
  const filterLabel = (filter) => filter.field + " = " + JSON.stringify(filter.value);

  function validate(plan, context) {
    const extras = ["filter", "distance_m", "reference_layer"].filter(key => plan && Object.hasOwn(plan, key));
    if (!hasKeys(plan, [...keys, ...extras]) ||
        !["ready", "clarification", "unsupported"].includes(plan.status)) {
      throw new Error("Invalid analysis plan.");
    }
    const {status, operation, scope, field, sort_direction: direction, limit, message, filter = null, distance_m: radius = null, reference_layer: referenceAlias = null} = plan;
    if (status !== "ready") {
      if ([operation, scope, field, direction, limit, filter, radius, referenceAlias].some((value) => value !== null) ||
          typeof message !== "string" || !message.trim() || Array.from(message).length > 180) {
        throw new Error("Invalid analysis clarification.");
      }
      return plan;
    }
    if (message !== null || typeof operation !== "string" || !Object.hasOwn(operationLabels, operation) || !scopes.includes(scope) ||
        (scope === "selected_region" && context.selection === null)) throw new Error("The requested operation or region is unavailable.");
    if (scope === "intersects_layer" ?
        referenceAlias !== "reference" || !context.referenceToken || context.reference?.id === context.dataset.id :
        referenceAlias !== null) {
      throw new Error("Intersection requires one distinct, active reference layer.");
    }
    if (scope === "within_distance" ? !context.anchor || !validRadius(radius) : radius !== null) {
      throw new Error("Distance analysis requires an active point and a radius from 1 to 10,000 metres.");
    }
    if (filter !== null && (!hasKeys(filter, filterKeys) || filter.operator !== "eq" ||
        !compatibleValue(fieldMeta(context.dataset, filter.field)?.type, filter.value))) {
      throw new Error("The equality filter requires an existing field and a scalar value of its observed type.");
    }
    const kind = fieldMeta(context.dataset, field)?.type;
    if ((operation === "count_features" && field === null && direction === null && limit === null) ||
        (operation === "group_count" && groupTypes.includes(kind) && direction === null && limit === null) ||
        (operation === "compare_group_count" && scope === "intersects_layer" && filter === null &&
          groupTypes.includes(kind) && direction === null && limit === null) ||
        (operation === "rank_features" && kind === "number" && ["asc", "desc"].includes(direction) &&
          Number.isInteger(limit) && limit >= 1 && limit <= 20)) return plan;
    throw new Error("The attribute type, direction or rank limit is outside the plan contract.");
  }

  function bind(plan, context, origin) {
    const validated = {...validate(plan, context)};
    if (validated.filter) validated.filter = Object.freeze({...validated.filter});
    return {plan: Object.freeze(validated), binding: bindingKey(context), origin};
  }

  function bindDerived(question, entry, context) {
    if (!context || entry.pair !== research.pairKey(context)) {
      throw new Error("The referenced comparison is historical. Run a current comparison before deriving a result.");
    }
    const group = conversation.groupOf(question);
    const plan = localPlan(conversation.rankingQuestion(question, entry.result), context);
    if (plan.status !== "ready" || plan.operation !== "rank_features" || plan.scope !== "full_layer" ||
        plan.filter?.field !== entry.result.field) {
      throw new Error(plan.message ?? "Choose a numeric ranking in one saved population.");
    }
    return {...bind(plan, context, "Local rules"), parent: entry.result, group, pair: entry.pair};
  }

  function execute(bound, context, spatial = null, resultMetadata = null) {
    if (bound.binding !== bindingKey(context)) throw new Error("The layer, selection or analysis point changed. Generate a fresh plan.");
    const plan = validate(bound.plan, context);
    if (plan.status !== "ready") throw new Error("This plan requires clarification and cannot be executed.");
    const {dataset, selection} = context;
    const source = {...dataset, mappings: {}};
    const regional = plan.scope === "selected_region";
    const metric = plan.scope === "within_distance";
    const relation = plan.scope === "intersects_layer";
    const saved = bound.parent?.populations[bound.group];
    let scoped = regional ? selection : dataset.features;
    if (bound.parent) {
      if (!saved || bound.pair !== research.pairKey(context) || metric || relation || regional ||
          plan.operation !== "rank_features" || plan.filter?.field !== bound.parent.field) {
        throw new Error("The saved population no longer belongs to the active comparison.");
      }
      const keys = new Set(saved.feature_keys);
      scoped = dataset.features.filter(feature => keys.has(feature.key));
      if (keys.size !== saved.population || scoped.length !== saved.population) {
        throw new Error("The saved population does not match the active layer.");
      }
    }
    if (metric || relation) {
      const currentScope = spatial?.source === dataset.analysis_source && (metric ?
        spatial.anchor === context.anchor && spatial.distance.requested_metres === plan.distance_m :
        spatial.reference === context.referenceToken && spatial.relationship.primary.dataset_id === dataset.id &&
        spatial.relationship.reference.dataset_id === context.reference.id);
      if (!currentScope) throw new Error("The spatial population belongs to a different layer, point or radius.");
      const keys = new Set(spatial.keys);
      scoped = dataset.features.filter(feature => keys.has(feature.key));
      if (keys.size !== scoped.length || scoped.length !== (spatial.relationship ?? spatial.distance).matched_population) {
        throw new Error("The spatial response does not match the active layer.");
      }
    }
    const filter = plan.filter ?? null;
    const filterField = filter ? attribute(fieldMeta(dataset, filter.field)) : null;
    const filterMissing = filterField ? gis.stats(scoped, filterField, source).missing : 0;
    const records = filter ? gis.filter(scoped, filterField, source,
      {min: null, max: null, category: filter.value, availability: "valid"}) : scoped;
    const field = attribute(fieldMeta(dataset, plan.field));
    if (plan.operation === "compare_group_count") {
      return {research: research.create({...resultMetadata, bound, dataset, datasetView: source, field, spatial})};
    }
    const totals = gis.stats(records, field, source);
    let groups = null, ranking = null, missing = totals.missing;
    if (plan.operation === "group_count") {
      groups = gis.categoryCounts(records, field, source);
      missing = records.length - groups.reduce((count, row) => count + row.count, 0);
    }
    if (plan.operation === "rank_features") {
      const ordered = gis.rank(records, field, source, plan.sort_direction === "asc" ? 1 : -1);
      missing = records.length - ordered.length;
      ranking = ordered.slice(0, plan.limit);
    }
    const selectionMethod = saved ? "Stored group " + bound.group + " of " + bound.parent.id + ". " + saved.definition :
      metric ? spatial.distance.method : relation ? spatial.relationship.method : regional ?
      "Valid polygons intersecting the drawn rectangle, including boundary touches. Each feature counts once." :
      "All records in the layer; no spatial selection is applied.";
    const missingPolicy = !field ? "Attribute completeness does not affect a feature count." :
      groups ? "Missing or incompatible values are excluded from category rows and reported separately." :
      "Missing and non-finite values are excluded. Numeric ties use internal feature-key order.";
    const limitation = field || filterField ?
      "Uses original attribute values. Units and semantic definitions are unspecified unless independently verified." :
      "Counts records from this layer only; dataset coverage is unspecified.";
    const eligible = records.length - (missing ?? 0);
    const resultCount = ranking?.length ?? groups?.length ?? eligible;
    const scopeLimitation = "The result describes records in the imported layer.";
    const actualScope = saved ? "saved_population" : plan.scope;
    const trace = [{operation: saved ? "resolve_saved_population" : "resolve_scope", input_population: saved?.population ?? dataset.features.length,
      scope: actualScope, ...(saved ? {parent_result_id: bound.parent.id, group: bound.group} : {}),
      output_population: scoped.length, missing_policy: "Attribute availability does not affect scope.",
      method: selectionMethod, limitation: scopeLimitation,
      ...(metric ? {distance: spatial.distance, anchor_snapshot: context.anchor} : {}),
      ...(relation ? {relationship: spatial.relationship} : {})}];
    if (filter) trace.push({operation: "filter_eq", input_population: scoped.length, condition: filter,
      output_population: records.length, missing_filter_values: filterMissing,
      missing_policy: "Null and absent values never match.", limitation: "Exact type and case-sensitive equality on raw values."});
    trace.push({operation: plan.operation, input_population: records.length, field: plan.field,
      sort_direction: plan.sort_direction, limit: plan.limit, eligible_features: eligible,
      output_count: resultCount, output_unit: groups ? "categories" : "features", missing_policy: missingPolicy, limitation});
    return {total: records.length, scopeTotal: scoped.length, eligible, resultCount, missing, groups, ranking,
      spatialOverlay: metric || relation ? {ring: spatial.ring, matches: scoped} : null, evidence: {
      dataset_id: dataset.id, dataset_version: dataset.schema_version, mapping_revision: dataset.revision,
      source_sha256: dataset.provenance.fingerprint_sha256, layer: dataset.layer, source_crs: dataset.provenance.source_crs,
      scope: actualScope, snapshot: context.snapshot, selection_method: selectionMethod,
      operation: plan.operation, field: plan.field, observed_type: field?.type ?? null,
      features_in_scope: scoped.length, features_after_filter: records.length, eligible_features: eligible,
      result_count: resultCount, filter, missing_values: missing, missing_policy: missingPolicy, limitation, trace,
      ...(metric ? {distance: spatial.distance, anchor_snapshot: context.anchor} : {}),
      ...(relation ? {relationship: spatial.relationship} : {}),
    }};
  }

  function localPlan(question, context) {
    let input = question.trim();
    const rectangle = /\b(selected|rectangle|selection|drawn region)\b|框选|选区/i.test(input);
    const distances = [...input.matchAll(/(?<![A-Za-z0-9_.+-])([+-]?\d+(?:\.\d+)?)\s*(kilomet(?:re|er)s?\b|km\b|千米|公里|met(?:re|er)s?\b|m\b|米)/giu)];
    const metric = distances.length > 0 ||
      /\b(?:within\s*\d+|radius|distance|buffer|nearby|around (?:this|the) point)\b|\d\s*(?:ft\b|feet\b|miles?\b|mi\b|yards?\b|yd\b|英尺|英里)|周围|半径|距离|缓冲|米范围/i.test(input);
    let radius = null;
    if (metric) {
      if (rectangle) return abstain("clarification", "Choose either the rectangle or the distance from the analysis point.");
      if (!context.anchor) return abstain("clarification", "Use Set analysis point and click a point on the map.");
      if (distances.length !== 1) return abstain("clarification", "Specify one distance in metres or kilometres.");
      const [literal, number, unit] = distances[0];
      radius = Number(number) * (/^k|千米|公里/i.test(unit) ? 1000 : 1);
      if (!validRadius(radius)) return abstain("clarification", "Use a distance from 1 to 10,000 metres.");
      input = input.replace(literal, " ");
    }
    const relation = /\bintersect\w*\b|相交/i.test(input) && /\b(?:layers?|reference|CMAB|OSM)\b|图层|参考层/i.test(input);
    if (relation && (!context.referenceToken || rectangle || metric)) {
      return abstain("clarification", "Choose a reference layer and one spatial scope for an intersection.");
    }
    if (relation && /\bCMAB\b|\bOSM\b/i.test(input)) {
      const namedPrimary = input.match(/\b(?:CMAB|OSM)\b/i)?.[0].toLowerCase();
      if (!context.dataset.layer.toLowerCase().startsWith(namedPrimary + "_")) {
        return abstain("clarification", "Set the requested primary and reference layers first.");
      }
    }
    const compares = /\bcompar\w*\b|比较|对比/i.test(input);
    if (compares && !relation) return abstain("clarification", "Specify the intersecting and non-intersecting groups against a reference layer.");
    const scope = relation ? "intersects_layer" : metric ? "within_distance" : rectangle ? "selected_region" : "full_layer";
    if (/\b(join|overlay|average|mean|sum|median|nearest|delete|edit|routing|contains|touching only|overlaps?)\b|叠加|空间连接|平均|总和|路径规划|仅接触|包含关系/i.test(input)) {
      return abstain("unsupported", "This tool supports feature counts, category counts and numeric ranking.");
    }
    if (!input || /\b(county|versus|\band\b.+\b(then|rank|count)\b)\b/i.test(input)) {
      return abstain("clarification", "Ask one question about a count, category count or numeric ranking.");
    }
    if (scope === "selected_region" && context.selection === null) {
      return abstain("clarification", "Draw a rectangle with Select region, then try again.");
    }
    const fields = rawFields(context.dataset);
    const fieldPattern = name => "(?<![A-Za-z0-9_])" + name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "(?![A-Za-z0-9_])";
    const conditionPattern = String.raw`\s*(?:\bequals?\b|\bis\b|=|等于|为)\s*(?:"([^"]*)"|'([^']*)'|“([^”]*)”|([+-]?\d+(?:\.\d+)?)(?!\w|\.\d)|([A-Za-z_][A-Za-z0-9_-]*))`;
    const conditions = fields.flatMap(meta => [...input.matchAll(new RegExp(fieldPattern(meta.name) + conditionPattern, "giu"))]
      .map(match => ({meta, match})));
    if (conditions.length > 1 || /\b(?:not equal|greater than|less than|or)\b|!=|[<>]|大于|小于|不等于|或者/i.test(input)) {
      return abstain("unsupported", "Use one exact attribute equality condition.");
    }
    let filter = null;
    if (conditions.length) {
      const {meta, match} = conditions[0];
      const tail = input.slice(match.index + match[0].length);
      if (meta.type === "text" && match[5] !== undefined &&
          !/^\s*(?:$|[.,?!，。！？、;；]|的|且|并|按|按照|\b(?:and|then|sorted|ordered|rank|in|within)\b)/i.test(tail)) {
        return abstain("clarification", "Quote text values containing spaces.");
      }
      const literal = match[1] ?? match[2] ?? match[3] ?? match[4] ?? match[5];
      const value = meta.type === "number" && match[4] !== undefined ? Number(literal) :
        meta.type === "boolean" && /^(true|false)$/i.test(match[5] ?? "") ? literal.toLowerCase() === "true" : literal;
      if (!compatibleValue(meta.type, value)) return abstain("clarification", "Enter a filter value of the field's observed type.");
      filter = {field: meta.name, operator: "eq", value};
      input = input.slice(0, match.index).replace(/\b(?:where|with)\s*$/i, "") + " " + tail;
    }
    if (/=|等于|为\s*["'“A-Za-z0-9]|\bwhere\b\s+\w/i.test(input)) {
      return abstain("clarification", "Specify one existing field and an exact value. Quote text values containing spaces.");
    }
    const planned = (...args) => ({...ready(...args), filter, ...(metric ? {distance_m: radius} : {}), ...(relation ? {reference_layer: "reference"} : {})});
    const names = fields.filter(meta => new RegExp(fieldPattern(meta.name), "iu").test(input));
    const ordering = /\b(highest|largest|top|descending|lowest|smallest|bottom|ascending|rank)\b|最高|最低|最大|最小|排序|从高到低|从低到高/i.test(input);
    const grouping = /\b(group(?:ed)?|categor(?:y|ies)|each|breakdown)\b|类别|分类|分组|各类/i.test(input);
    const counting = /\b(count|how many|number of|total)\b|统计|数量|多少|计数/i.test(input);
    if (ordering && grouping || names.length > 1) return abstain("clarification", "Choose one operation and one original field.");
    const chosen = names[0];
    if (compares) {
      if (!groupTypes.includes(chosen?.type) || filter || ordering ||
          !/\b(?:non[- ]?intersect\w*|not intersect\w*)\b|不相交|未相交/i.test(input)) {
        return abstain("clarification", "Choose one categorical field and compare intersecting with non-intersecting polygons.");
      }
      return planned("compare_group_count", scope, chosen.name);
    }
    if (ordering) {
      const digits = input.match(/\b(\d{1,3})\b|[前后](\d{1,3})|\b(ten|five|three|one|two|four|six|seven|eight|nine)\b|([一二三四五六七八九十]+)(?:个|栋|项|名)/i);
      const numbers = {one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10,
        一: 1, 二: 2, 三: 3, 四: 4, 五: 5, 六: 6, 七: 7, 八: 8, 九: 9, 十: 10};
      const limit = digits && (Number(digits[1] ?? digits[2]) || numbers[digits[3]?.toLowerCase() ?? digits[4]]);
      const asc = /\b(lowest|smallest|bottom|ascending)\b|最低|最小|升序|从低到高/i.test(input);
      const desc = /\b(highest|largest|top|descending)\b|最高|最大|降序|从高到低/i.test(input);
      if (chosen?.type !== "number" || !limit || limit > 20 || asc === desc) {
        return abstain("clarification", "Specify one numeric field, highest or lowest, and a number from 1 to 20.");
      }
      return planned("rank_features", scope, chosen.name, asc ? "asc" : "desc", limit);
    }
    if (grouping || counting && chosen) {
      if (!groupTypes.includes(chosen?.type)) return abstain("clarification", "Specify an original text or boolean attribute for category counts.");
      if (!grouping) return abstain("clarification", "Specify whether to count all features or group by that attribute.");
      return planned("group_count", scope, chosen.name);
    }
    if (counting && /\b(buildings?|polygons?|features?|records?)\b|建筑|要素|多边形|记录/i.test(input)) return planned("count_features", scope);
    return abstain("clarification", "Specify the feature count, original category field or numeric ranking you want.");
  }

  function createPanel({current, api, format, highlight, spatialOverlay, inspect, featureLabel, referenceDrawing, openAssistant, sourceNeeded}) {
    const el = (id) => document.getElementById(id);
    const question = el("nl-question"), planBox = el("nl-plan"), result = el("nl-result");
    const approval = el("nl-approval"), allow = el("nl-consent"), send = el("nl-send");
    const dock = el("result-dock"), executeButton = el("nl-execute");
    let ticket = 0, pending = null, bound = null, expiryTimer, sending = false;
    const history = new Map(), historyPicker = el("nl-history"), parentPicker = el("nl-parent");
    const thread = conversation.start();
    const report = window.GISReport.createPanel({history, thread, currentPair: () => research.pairKey(current()),
      activeResult: () => historyPicker.value});
    let renderedThread = null;
    const widen = el("nl-widen");
    function setWide(expanded) {
      widen.closest(".workspace").classList.toggle("research-wide", expanded);
      widen.setAttribute("aria-pressed", String(expanded));
      widen.textContent = expanded ? "Narrow" : "Widen";
    }
    widen.onclick = () => setWide(widen.getAttribute("aria-pressed") !== "true");
    el("nl-ask-focus").onclick = () => {
      openAssistant();
      el("assistant-panel").open = true;
      question.closest(".workbench").scrollTop = 0;
      question.focus({preventScroll:true});
    };
    const expiredMessage = "Preview expired. Click Preview DeepSeek request again, then review and approve the fresh request.";
    const status = (message, phase = "") => {
      el("nl-status").textContent = message;
      el("research-stage").dataset.phase = /completed|Grounded/.test(phase) ? "verified" : /clarification|unavailable/.test(phase) ? "attention" : "ready";
      el("research-stage").textContent = phase || (current()?.dataset ? "Ready for research" :
        sourceNeeded() ? "Source data unavailable · saved results remain readable" : "No dataset loaded");
    };
    const text = (tag, content) => Object.assign(document.createElement(tag), {textContent: content});
    const cancel = (preview) => {
      if (preview) api(preview.parent ? "research/invalidate" : "analysis/invalidate",
        {token: preview.token, digest: preview.digest}).catch(() => {});
    };
    function openResult(id) {
      openAssistant();
      result.hidden = el("nl-clear-result").hidden = true;
      dock.open = true;
      historyPicker.value = id;
      showResearch();
      dock.querySelector(".dock-content").scrollTop = 0;
    }
    function resultLink(id, label) {
      const button = text("button", label ?? id);
      button.type = "button";
      button.className = "text-button";
      button.onclick = () => openResult(id);
      return button;
    }
    function renderLibrary() {
      const library = el("project-library");
      library.hidden = !history.size;
      el("header-report").disabled = !history.size;
      el("project-results").replaceChildren(...Array.from(history.values(),entry => {
        const {result} = entry;
        const row = text("li","");
        const button = resultLink(result.id, result.kind ? result.plan.field + " ranking" : result.field + " comparison");
        button.dataset.result = result.id;
        button.setAttribute("aria-current",String(result.id === historyPicker.value));
        const meta = text("small", result.id + (result.kind ? " · from " + result.lineage.parent_id : "") +
          (entry.pair !== research.pairKey(current()) ? " · Historical" : ""));
        row.append(button,meta);
        return row;
      }));
    }
    function renderThread() {
      const container = el("nl-turns");
      const turns = thread.list();
      const state = JSON.stringify([turns.length, research.pairKey(current())]);
      if (state === renderedThread) return;
      renderedThread = state;
      el("nl-thread").hidden = !turns.length;
      container.replaceChildren(...turns.map(turn => {
        const card = text("li", "");
        card.className = "panel-card";
        card.dataset.turn = turn.id;
        const prompt = text("p",turn.question);
        prompt.className = "turn-question";
        const provenance = text("p", turn.origin + " · " + turn.status);
        provenance.className = "turn-origin";
        provenance.dataset.origin = turn.origin.includes("DeepSeek") ? "provider" : /fixture/i.test(turn.origin) ? "fixture" : "local";
        card.append(prompt, provenance);
        const entry = history.get(turn.referenced_result_ids[0]);
        for (const id of turn.referenced_result_ids) card.append(resultLink(id, "Referenced result · " + id));
        if (turn.result_id) card.append(resultLink(turn.result_id, "Open " + turn.result_id));
        if (turn.message) card.append(text("p", turn.message));
        if (turn.answer) {
          if (entry.pair !== research.pairKey(current())) card.append(text("p", "Historical comparison · cited values remain available."));
          const pack = conversation.evidencePack(entry.result);
          for (const claim of turn.answer) {
            const answer = text("p", conversation.explanationText(claim, entry.result, turn.question));
            answer.className = claim.type === "unsupported_conclusion" ? "turn-answer turn-limitation" : "turn-answer";
            card.append(answer);
            const citations = text("details", "");
            citations.append(text("summary", "Evidence · " + claim.evidence_refs.length + " references"));
            const list = text("ul", "");
            for (const ref of claim.evidence_refs) {
              const evidence = pack.evidence.find(item => item.id === ref);
              list.append(text("li", evidence.type.replaceAll("_", " ") + " · " + evidence.detail));
            }
            citations.append(list);
            card.append(citations);
          }
          const diagnostics = text("details", "");
          diagnostics.append(text("summary", "Validated claims"), text("pre", JSON.stringify(turn, null, 2)));
          card.append(diagnostics);
        }
        return card;
      }));
    }
    function recordTurn(turn) {
      if (thread.full) throw new Error("This session has 32 research turns. Start a new browser session to continue.");
      thread.record(turn);
      renderThread();
    }
    function saveResult(item, context, outcome) {
      const parent = item.kind ? history.get(item.lineage.parent_id)?.result : item;
      let snapshot = null;
      try {
        snapshot = window.GISReport.capture(item, parent, context.dataset, referenceDrawing());
      } catch {
        // A rendering failure leaves the valid calculation available for a report without a map.
      }
      const identities = item.kind ? Object.freeze(outcome.ranking.map(({feature}) => feature.source_id ?? null)) : null;
      history.set(item.id, {result: item, snapshot, identities, pair: research.pairKey(context), mode: item.kind ? "ranked" : "both"});
      addResultOption(item);
      historyPicker.value = item.id;
      el("nl-reference-control").hidden = el("nl-research").hidden = false;
      dock.open = true;
    }
    function addResultOption(item) {
      const label = item.id + " · " + (item.kind ? "Derived " + item.plan.field : item.field);
      historyPicker.add(new Option(label + " · " + item.plan_origin, item.id));
      if (!item.kind) parentPicker.add(new Option(label, item.id));
    }
    function renderDerived(card, entry, context, stale) {
      const item = entry.result, {totals, lineage, plan} = item;
      const definition = entry.result.lineage.primary?.source_attribution?.field_definitions?.[plan.field];
      card.replaceChildren(text("h4", item.id + " · Derived ranking"),
        resultLink(lineage.parent_id, "Parent · " + lineage.parent_id),
        text("p", "Saved group " + lineage.selected_population + " · " + lineage.definition),
        text("p", format(totals.scope) + " in parent group · " + format(totals.filtered) + " after " +
          filterLabel(plan.filter) + " · " + format(totals.eligible) + " eligible · " + format(totals.missing) + " missing or excluded"),
        text("p", definition?.description ?? "Ranked by original " + plan.field + " values. " + item.evidence.limitation));
      const features = new Map(stale ? [] : context.dataset.features.map(feature => [feature.key, feature]));
      card.append(table(["Feature", plan.field + (definition?.unit ? " (" + definition.unit + ")" : "")], item.ranking.map(({key, value}) => {
        const feature = features.get(key);
        if (!feature) return [key, format(value)];
        const button = text("button", featureLabel(feature));
        button.type = "button";
        button.className = "text-button";
        button.dataset.key = key;
        button.onclick = () => inspect(feature, true);
        return [button, format(value)];
      })));
      if (stale) card.append(text("p", "Historical result · map highlights and feature inspection are unavailable."));
      else {
        const toggle = text("button", entry.mode === "ranked" ? "Clear ranked highlights" : "Highlight ranked features");
        toggle.type = "button";
        toggle.className = "text-button";
        toggle.onclick = () => { entry.mode = entry.mode === "ranked" ? "original" : "ranked"; showResearch(); };
        card.append(toggle);
      }
      const details = text("details", "");
      details.append(text("summary", "Lineage, evidence and method"), text("p", item.evidence.selection_method),
        text("p", item.evidence.missing_policy), text("pre", JSON.stringify(item, null, 2)));
      card.append(details);
      if (!stale && entry.mode === "ranked") highlight(item.ranking.map(({key}) => features.get(key)));
    }
    function historicalMap(card, entry) {
      if (!entry.snapshot) {
        card.append(text("p", "Map unavailable. No saved snapshot is available for this result."));
        return;
      }
      const figure = text("figure","");
      figure.className = "historical-map";
      const image = document.createElement("img");
      image.src = entry.snapshot.image;
      image.alt = "Saved map for " + entry.result.id;
      figure.append(image,text("figcaption","Saved map · " + entry.result.id + " · " + entry.snapshot.legend.join(" · ")));
      card.append(figure);
    }
    function showResearch() {
      renderLibrary();
      const entry = history.get(historyPicker.value);
      dock.hidden = !entry && result.hidden;
      el("nl-research").hidden = !entry;
      if (!entry) return;
      const context = current();
      const stale = entry.pair !== research.pairKey(context);
      el("dock-result-label").textContent = entry.result.id + (stale ? " · Historical" : " · Verified");
      highlight(null);
      if (entry.result.kind === "derived_ranking") {
        spatialOverlay(null);
        renderDerived(el("nl-research-result"), entry, context, stale);
        if (stale) historicalMap(el("nl-research-result"),entry);
        return;
      }
      research.render(el("nl-research-result"), entry.result, {format, table, stale, mode: entry.mode,
        apply(view) {
          entry.mode = view;
          showResearch();
        },
      });
      if (stale || entry.mode === "original") {
        if (stale) historicalMap(el("nl-research-result"),entry);
        spatialOverlay(null);
        return;
      }
      const mode = entry.mode, {A,B} = entry.result.populations;
      const byKeys = keys => {
        const scope = new Set(keys);
        return context.dataset.features.filter(feature => scope.has(feature.key));
      };
      spatialOverlay({comparison: true, matches: mode === "b" ? [] : byKeys(A.feature_keys),
        complement: mode === "a" ? [] : byKeys(B.feature_keys)});
    }
    historyPicker.onchange = () => openResult(historyPicker.value);
    parentPicker.onchange = () => clear();

    function clear(message = "") {
      ticket++;
      cancel(pending);
      clearTimeout(expiryTimer);
      pending = bound = null;
      allow.checked = false;
      approval.hidden = planBox.hidden = result.hidden = el("nl-clear-result").hidden = true;
      executeButton.disabled = executeButton.hidden = true;
      el("nl-preview").disabled = !current()?.dataset || sending;
      highlight(null);
      spatialOverlay(null);
      showResearch();
      renderThread();
      status(message);
    }
    function showPlan(plan, context, origin, derived = null) {
      bound = derived ?? bind(plan, context, origin);
      planBox.hidden = false;
      el("nl-plan-source").textContent = origin;
      el("nl-plan-json").textContent = JSON.stringify(derived ?
        {population: {parent_id: derived.parent.id, group: derived.group}, operation: plan} : plan, null, 2);
      const steps = el("nl-plan-steps");
      steps.replaceChildren();
      if (plan.status === "ready") {
        for (const [label, value] of [
          ["Scope", derived ? "Saved population · " + derived.parent.id + " · Group " + derived.group : scopeLabel(plan.scope)],
          ...(plan.scope === "intersects_layer" ? [
            ["Primary", context.dataset.layer], ["Reference", context.reference.layer], ["Predicate", "Intersects · includes boundary contact"],
            ...(plan.operation === "compare_group_count" ? [["Groups", "A intersects · B does not intersect"]] : []),
          ] : []),
          ...(plan.scope === "within_distance" ? [["Radius", format(plan.distance_m) + " m"]] : []), ["Filter", plan.filter ? filterLabel(plan.filter) : "All in scope"],
          ["Operation", operationLabels[plan.operation] + (plan.field ? " · " + plan.field : "")],
          ...(plan.limit ? [["Order and limit", (plan.sort_direction === "desc" ? "Highest first" : "Lowest first") + " · " + plan.limit]] : []),
        ]) steps.append(text("dt", label), text("dd", value));
      }
      executeButton.disabled = executeButton.hidden = plan.status !== "ready";
      status(plan.message ?? operationLabels[plan.operation] + " · " + (derived ? "Saved group " + derived.group : scopeLabel(plan.scope)) +
        (plan.field ? " · " + plan.field : ""), plan.status === "ready" ? "Validated plan ready" :
          plan.status === "clarification" ? "Awaiting clarification" : "Operation unavailable");
    }
    function table(headers, rows) {
      const grid = document.createElement("table");
      grid.className = "nl-table";
      const head = grid.createTHead().insertRow();
      headers.forEach((value) => head.append(text("th", value)));
      const body = grid.createTBody();
      for (const row of rows) {
        const tr = body.insertRow();
        for (const value of row) {
          const td = tr.insertCell();
          td.append(value instanceof Node ? value : document.createTextNode(value));
        }
      }
      return grid;
    }
    el("nl-execute").onclick = async () => {
      const proposed = bound, context = current(), request = ticket;
      if (!proposed || !context) return;
      el("nl-execute").disabled = true;
      status("", "Local calculation in progress");
      try {
        const metric = proposed.plan.scope === "within_distance", relation = proposed.plan.scope === "intersects_layer";
        const source = context.dataset.analysis_source;
        let computed = null;
        if (metric) computed = await api("analysis/distance", {source,
          anchor: context.anchor, distance_m: proposed.plan.distance_m});
        if (relation) computed = await api("analysis/intersection", {source, reference: context.referenceToken});
        if (request !== ticket || bindingKey(context) !== bindingKey(current())) return;
        const outcome = execute(proposed, current(), computed, {
          id: "research-" + (history.size + 1), question: question.value.trim(),
        });
        if (outcome.research || proposed.parent) {
          if (thread.full) throw new Error("This session has 32 research turns. Start a new browser session to continue.");
          const item = outcome.research ?? conversation.derived({
            id: "research-" + (history.size + 1), question: question.value.trim(),
            parent: proposed.parent, group: proposed.group, bound: proposed, outcome,
          });
          saveResult(item, context, outcome);
          recordTurn({question: item.question, intent: proposed.parent ? "derived_ranking" : "comparison",
            referenced_result_ids: proposed.parent ? [proposed.parent.id] : [], plan: item.plan,
            result_id: item.id, origin: item.plan_origin, status: "Completed",
            evidence_refs: proposed.parent ? [proposed.parent.id + ":v1:populations", item.id + ":v1:calculation"] :
              conversation.evidencePack(item).evidence.map(ref => ref.id)});
          result.hidden = el("nl-clear-result").hidden = true;
          showResearch();
          status((proposed.parent ? "Saved group " + proposed.group + " of " + proposed.parent.id :
            "Intersecting and non-intersecting populations") + " · " + item.id, "Local calculation completed");
          dock.querySelector(".dock-content").scrollTop = 0;
          return;
        }
        const previousResearch = history.get(historyPicker.value);
        if (previousResearch) { previousResearch.mode = "original"; showResearch(); }
        const {scopeTotal, total, eligible, resultCount, groups, ranking, missing, evidence} = outcome;
        result.replaceChildren(text("h4", "Locally verified calculation"),
          text("p", scopeLabel(evidence.scope) + " · " + format(scopeTotal) + " features in scope" +
            (metric ? " · " + format(evidence.distance.requested_metres) + " m" : "")));
        spatialOverlay(outcome.spatialOverlay);
        const comparison = evidence.relationship;
        if (comparison) {
          result.append(text("p", comparison.primary.layer + " × " + comparison.reference.layer + " · intersects"));
        }
        const coverage = document.createElement("dl");
        coverage.className = "detail-grid";
        for (const [label, value] of [
          ...(comparison ? [["Initial primary features", comparison.primary_population], ["Reference features", comparison.reference_population],
            ["Unique matched primary features", scopeTotal]] : [["In spatial scope", scopeTotal]]), ["After attribute filter", total],
          ["Eligible features", eligible], [groups ? "Result categories" : "Result features", resultCount],
          ["Missing or excluded from operation", missing ?? 0]]) coverage.append(text("dt", label), text("dd", format(value)));
        result.append(coverage);
        if (!resultCount) result.append(text("p", "No results match this plan."));
        if (relation) result.append(text("p", "Amber outlines mark intersecting primary features. Dashed blue outlines show the reference layer."));
        if (metric) result.append(text("p", "Amber outlines mark the distance matches." +
          (ranking ? " Dark teal outlines mark the ranked results." : "")));
        if (groups) result.append(table(["Category", "Features"], groups.map(({value, count}) => [format(value), format(count)])));
        if (ranking) {
          result.append(table(["Feature", evidence.field], ranking.map(({feature, value}) => {
            const button = text("button", featureLabel(feature));
            button.type = "button";
            button.className = "text-button";
            button.dataset.key = feature.key;
            button.onclick = () => inspect(feature, true);
            return [button, format(value)];
          })));
          highlight(ranking.map(({feature}) => feature));
        }
        const details = document.createElement("details");
        details.append(text("summary", "Evidence and method"), text("p", evidence.selection_method),
          ...(comparison ? [text("p", comparison.boundary_rule + " " + comparison.deduplication),
            text("p", comparison.limitation)] : []), text("p", evidence.missing_policy),
          text("p", evidence.limitation), text("pre", JSON.stringify(evidence, null, 2)));
        result.append(details);
        result.hidden = el("nl-clear-result").hidden = false;
        el("nl-research").hidden = true;
        dock.hidden = false;
        dock.open = true;
        el("dock-result-label").textContent = scopeLabel(evidence.scope);
        dock.querySelector(".dock-content").scrollTop = 0;
        status(scopeLabel(evidence.scope), "Local calculation completed");
      } catch (error) {
        if (request === ticket) clear(error.message);
      } finally {
        if (bound === proposed) el("nl-execute").disabled = false;
      }
    };
    el("nl-clear-result").onclick = () => clear("Analysis result cleared.");
    question.oninput = () => clear();
    el("nl-examples").onchange = (event) => {
      if (!event.target.value) return;
      question.value = event.target.value;
      event.target.selectedIndex = 0;
      clear();
      question.focus();
    };
    function recordAnswer(asked, entry, answer, origin, usage = null) {
      recordTurn({question: asked, intent: "explain_comparison", referenced_result_ids: [entry.result.id],
        answer, origin, status: "Completed", usage, evidence_refs: [...new Set(answer.flatMap(claim => claim.evidence_refs))]});
      el("nl-turns").lastElementChild.scrollIntoView({block: "nearest"});
    }
    function failedFollowup(asked, intent, entry, error, origin = "Local rules") {
      status(error.message, "Awaiting clarification");
      if (!thread.full) recordTurn({question: asked, intent, origin, status: "Needs attention",
        message: error.message, referenced_result_ids: entry ? [entry.result.id] : [], evidence_refs: []});
    }
    el("nl-local").onclick = () => {
      if (sending) return;
      clear();
      const context = current();
      const asked = question.value.trim();
      const intent = conversation.identify(asked);
      if (!intent) {
        if (context?.dataset) showPlan(localPlan(asked, context), context, "Local rules");
        else status("Import the original data to run a new calculation.");
        return;
      }
      let entry;
      try {
        if (thread.full) throw new Error("This session has 32 research turns. Start a new browser session to continue.");
        if (intent === "unsupported") throw new Error("Ask about the largest category-share difference or rank a raw category within one saved group.");
        entry = conversation.resolve(asked, parentPicker.value, history);
        if (intent === "explain") {
          recordAnswer(asked, entry, conversation.localExplanation(entry.result), "Local rules");
          status("Explanation completed from " + entry.result.id + ".", "Grounded local explanation");
        } else {
          const derivation = bindDerived(asked, entry, context);
          showPlan(derivation.plan, context, derivation.origin, derivation);
        }
      } catch (error) {
        failedFollowup(asked, intent, entry, error);
      }
    };
    el("nl-preview").onclick = async () => {
      if (sending) return;
      clear();
      const context = current(), request = ticket;
      const asked = question.value.trim();
      const intent = conversation.identify(asked);
      if (!context?.dataset || !asked) return status("Enter a question.");
      const source = context.dataset.analysis_source;
      let entry;
      try {
        if (intent) {
          if (thread.full) throw new Error("This session has 32 research turns. Start a new browser session to continue.");
          if (intent !== "explain") throw new Error("Use Plan locally for a derived ranking. External review is available for the designated explanation.");
          entry = conversation.resolve(asked, parentPicker.value, history);
          if (entry.pair !== research.pairKey(context)) throw new Error("Use Plan locally to explain this historical result.");
        }
        status("Preparing the exact " + (entry ? "aggregate explanation" : "planner") + " request…");
        const preview = entry ? await api("research/preview", {source, reference: context.referenceToken,
          evidence: conversation.outgoing(entry.result, asked)}) :
          await api("analysis/preview", {source, snapshot: context.snapshot, selection_exists: context.selection !== null,
            anchor: context.anchor ?? null, reference: context.referenceToken ?? null, question: asked});
        const reviewed = {...preview, parent: entry, question: asked, snapshot: context.snapshot, source, binding: bindingKey(context)};
        if (request !== ticket || bindingKey(current()) !== bindingKey(context)) {
          cancel(reviewed);
          return;
        }
        pending = reviewed;
        const live = preview.provider === "deepseek";
        el("nl-exact").open = false;
        const summary = el("nl-review-summary");
        summary.replaceChildren();
        for (const [label,value] of [
          ["Provider", "DeepSeek · " + (preview.provider_status?.model ?? "deepseek-flash")],
          ["Question", asked],
          ["Outbound body", new TextEncoder().encode(preview.body).length + " bytes"],
          ["Aggregate results", entry ? "Included · group totals, counts and shares" : "None"],
          ["Geometry, coordinates and raw records", "None from loaded sources. Review the text of your question."],
          ["Approval", live ? "Awaiting explicit confirmation" : "Disabled · local preview"],
        ]) summary.append(text("dt",label),text("dd",value));
        el("nl-outgoing").textContent = preview.body;
        el("nl-request-meta").textContent = preview.endpoint + " · " + new TextEncoder().encode(preview.body).length +
          " bytes · SHA-256 " + preview.body_sha256;
        el("nl-sharing-scope").textContent = entry ?
          "Shares the question, a temporary result alias, group totals and denominators, raw category labels with counts and shares, and their calculation limits. Geometry, feature IDs and history stay local." :
          "Questions and relevant field names and types can be sent after approval. Keep coordinates, identifiers and secrets out of the question.";
        el("nl-consent-text").textContent = entry ?
          " I approve sending these exact comparison aggregates and this question to DeepSeek." : context.referenceToken ?
          " I approve sending these exact bytes to DeepSeek. The displayed layers stay local." : context.anchor ?
          " I approve sending these exact bytes to DeepSeek and using the marked map point for local analysis." :
          " I approve sending these exact bytes to DeepSeek.";
        el("nl-consent-label").hidden = send.hidden = !live;
        send.disabled = true;
        approval.hidden = false;
        if (live) expiryTimer = setTimeout(() => clear(expiredMessage), preview.expires_in_seconds * 1000);
        status(live ? "DeepSeek Flash · Awaiting your approval. No request sent." :
          "DeepSeek Flash · Local preview only. External transmission is disabled or the key is unavailable.",
          live ? "Awaiting external approval" : "Local preview · sending disabled");
      } catch (error) {
        if (request === ticket) status(error.message);
      }
    };
    allow.onchange = () => { send.disabled = !allow.checked; };
    el("nl-cancel").onclick = () => clear("Preview discarded.");
    send.onclick = async () => {
      const context = current(), exact = pending;
      if (!allow.checked || !exact || !context || exact.binding !== bindingKey(context)) return clear("Generate a fresh preview.");
      pending = null;
      clearTimeout(expiryTimer);
      const request = ++ticket;
      approval.hidden = true;
      allow.checked = false;
      sending = el("nl-local").disabled = el("nl-preview").disabled = true;
      status("Waiting for one approved DeepSeek response…");
      try {
        const approval = {token: exact.token, digest: exact.digest, approved: true};
        const reply = exact.parent ? await api("research/submit", approval) :
          await api("analysis/submit", {...approval, source: exact.source, snapshot: exact.snapshot,
            anchor: context.anchor ?? null, reference: context.referenceToken ?? null});
        if (request !== ticket || exact.binding !== bindingKey(current())) return;
        if (reply.provider !== "deepseek") throw new Error("Unexpected DeepSeek provider.");
        if (exact.parent) {
          recordAnswer(exact.question, exact.parent, conversation.validateExplanation(reply.proposal, exact.parent.result),
            "DeepSeek Flash · Validated claims", reply.usage);
          status("Explanation completed from " + exact.parent.result.id + ".", "Grounded provider explanation");
        } else {
          showPlan(reply.proposal, current(), "DeepSeek Flash · Real provider plan");
        }
      } catch (error) {
        if (request === ticket) {
          if (exact.parent) failedFollowup(exact.question, "explain_comparison", exact.parent, error, "DeepSeek Flash");
          else status(/preview.*(?:changed|expired)|different layer or selection/i.test(error.message) ? expiredMessage : error.message);
        }
      } finally {
        sending = el("nl-local").disabled = false;
        el("nl-preview").disabled = !current()?.dataset;
      }
    };
    const freeze = value => {
      if (value && typeof value === "object" && !Object.isFrozen(value)) {
        Object.values(value).forEach(freeze);
        Object.freeze(value);
      }
      return value;
    };

    function projectState() {
      return {
        research: { entries: [...history.values()].map(({result,snapshot,identities,mode}) => ({result,snapshot,identities,mode})),
          turns:thread.list().map(({usage,...turn}) => turn), selected:historyPicker.value,
          wide:widen.getAttribute("aria-pressed") === "true" },
        report:report.preferences(),
      };
    }

    function restoreProject(saved, reportSettings) {
      history.clear();
      historyPicker.replaceChildren();
      parentPicker.replaceChildren(new Option("From the question or sole comparison",""));
      for (const entry of saved.entries) {
        const archived = freeze(structuredClone(entry));
        history.set(archived.result.id,{...archived,archived:true});
        addResultOption(archived.result);
      }
      historyPicker.value = saved.selected || saved.entries.at(-1)?.result.id || "";
      el("nl-reference-control").hidden = el("nl-research").hidden = !history.size;
      dock.open = el("assistant-panel").open = true;
      question.value = "";
      thread.restore(saved.turns);
      renderedThread = null;
      report.restore(reportSettings);
      setWide(saved.wide);
      clear();
    }

    function rebindProject() {
      const context = current();
      const pair = research.pairKey(context);
      if (!pair) return 0;
      const matches = (identity, layer) => identity.dataset_id === layer.id &&
        identity.source_sha256 === layer.provenance.fingerprint_sha256 && identity.layer === layer.layer &&
        identity.source_crs === layer.provenance.source_crs && identity.dataset_version === layer.schema_version;
      const features = new Map(context.dataset.features.map(feature => [feature.key,feature]));
      let count = 0;
      for (const entry of history.values()) {
        if (!entry.archived) continue;
        const item = entry.result;
        const {primary,reference} = window.GISProject.resultSources(item);
        if (!matches(primary,context.dataset) || !matches(reference,context.reference)) continue;
        if (item.kind) {
          const parent = history.get(item.lineage.parent_id);
          if (parent?.pair !== pair || !item.ranking.every(({key,value}, index) => {
            const row = features.get(key);
            return row && row.attributes[item.plan.field] === value &&
              row.attributes[item.plan.filter.field] === item.plan.filter.value &&
              (row.source_id ?? null) === entry.identities[index];
          })) continue;
        } else if (item.method.relationship.calculation_crs !== context.dataset.provenance.display_crs ||
          ![...item.populations.A.feature_keys,...item.populations.B.feature_keys].every(key => features.get(key)?.geometry_status === "valid")) continue;
        entry.pair = pair;
        count++;
      }
      clear();
      return count;
    }

    return {clear,projectState,restoreProject,rebindProject};
  }

  const implementation = {validate, bind, bindDerived, execute, localPlan, createPanel};
  if (typeof module === "object") module.exports = implementation;
  else window.NaturalAnalysis = implementation;
})();

"use strict";

(() => {
  const conversation = typeof module === "object" ? require("./research-conversation.js") : window.GISConversation;
  const version = "gis-research-project-v1";
  const maxBytes = 24 * 1024 * 1024;
  const maxResults = 32;
  const maxFeatures = 50000;
  const sha = /^[a-f0-9]{64}$/;
  const datasetId = /^[a-f0-9]{20}$/;
  const researchId = /^research-[1-9]\d?$/;
  const printable = value => typeof value === "string" && value.length > 0;
  const validCount = value => Number.isInteger(value) && value >= 0 && value <= maxFeatures;
  const object = value => value !== null && typeof value === "object" && !Array.isArray(value);
  const knownOrigins = new Set(["Local rules", "DeepSeek Flash · Real provider plan", "DeepSeek Flash · Validated claims",
    "DeepSeek Flash", "Synthetic validation fixture", "Synthetic fixture"]);

  function requireValid(condition, message = "A research project record is malformed.") {
    if (!condition) throw new Error(message);
  }

  function exact(value, required, optional = []) {
    return object(value) && required.every(key => Object.hasOwn(value,key)) &&
      Object.keys(value).every(key => required.includes(key) || optional.includes(key));
  }

  function describe(layer) {
    return {id:layer.id, name:layer.name, layer:layer.layer, format:layer.format, version:layer.schema_version,
      fingerprint:layer.provenance.fingerprint_sha256, source_crs:layer.provenance.source_crs,
      display_crs:layer.provenance.display_crs, count:layer.features.length};
  }

  function sameLayer(expected, actual) {
    return ["id","layer","format","version","fingerprint","source_crs","display_crs","count"]
      .every(key => expected[key] === actual[key]);
  }

  function resultSources(result) {
    const {primary, reference} = result.lineage ?? result.method.relationship;
    return {primary, reference};
  }

  function snapshot(value, id) {
    if (value === null) return;
    requireValid(exact(value,["result_id","format","image","captured_at","width","height","legend"]) &&
      value.result_id === id && value.format === "image/png" && value.width === 1080 && value.height === 650 &&
      printable(value.captured_at) && Number.isFinite(Date.parse(value.captured_at)) && Array.isArray(value.legend) &&
      value.legend.length === 3 && value.legend.every(printable), "A saved map snapshot has invalid metadata.");
    const prefix = "data:image/png;base64,";
    requireValid(typeof value.image === "string" && value.image.length < 2 * 1024 * 1024 &&
      /^data:image\/png;base64,[A-Za-z0-9+/]+={0,2}$/.test(value.image) && (value.image.length - prefix.length) % 4 === 0,
    "A saved map snapshot must be an embedded PNG.");
    const header = atob(value.image.slice(prefix.length,prefix.length+32));
    const binary = new DataView(Uint8Array.from(header, byte => byte.charCodeAt(0)).buffer);
    requireValid(header.startsWith("\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR") &&
      binary.getUint32(16) === value.width && binary.getUint32(20) === value.height, "A saved PNG has an invalid header.");
  }

  function guardTree(root) {
    const forbidden = /^(?:__proto__|constructor|prototype|api[_-]?key|authorization|headers?|bearer|credentials?|.*token.*|analysis_source|allow_external.*|external_transmission|approved|internal_reasoning|raw_request)$/i;
    let remaining = 1200000;
    function inspect(value, depth, field) {
      requireValid(depth <= 24 && --remaining >= 0, "The project exceeds its structural limits.");
      if (value === null || typeof value === "boolean" || Number.isFinite(value)) return;
      if (typeof value === "string") {
        requireValid((field === "image" || value.length <= 16000) &&
          !/(?:\bsk-(?:proj-)?[A-Za-z0-9_-]{24,}|\bAIza[A-Za-z0-9_-]{30,}|\bBearer[ \t]+[A-Za-z0-9._-]{16,})/.test(value) &&
          !/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/.test(value), "The project contains an unsupported or sensitive value.");
      } else if (Array.isArray(value)) {
        requireValid(value.length <= maxFeatures);
        for (const child of value) inspect(child,depth+1,field);
      } else {
        requireValid(object(value) && Object.keys(value).length <= 64);
        for (const [key, child] of Object.entries(value)) {
          requireValid(!forbidden.test(key), "The project contains a forbidden credential or session field.");
          inspect(child,depth+1,key);
        }
      }
    }
    inspect(root,0,"");
  }

  function descriptor(value) {
    requireValid(exact(value,["id","name","layer","format","version","fingerprint","source_crs","display_crs","count","visible"]) &&
      datasetId.test(value.id) && sha.test(value.fingerprint) && validCount(value.count) &&
      [value.name,value.layer,value.source_crs,value.display_crs].every(printable) &&
      !/[\\/]/.test(value.name) && ["GeoPackage","GeoJSON"].includes(value.format) &&
      value.version === "1.0" && typeof value.visible === "boolean", "An original dataset reference is invalid.");
  }

  function comparison(result, idPrefix) {
    requireValid(exact(result,["id","question","plan","plan_origin","field","method","populations","categories","summary","evidence","trace"]) &&
      result.plan.operation === "compare_group_count" && result.plan.scope === "intersects_layer" &&
      result.plan.reference_layer === "reference" && result.plan.field === result.field &&
      result.plan.filter == null && result.plan.sort_direction === null && result.plan.limit === null &&
      printable(result.field) && Array.isArray(result.evidence) && Array.isArray(result.trace));
    const {relationship, denominator, definition_status, limitations} = result.method;
    requireValid([denominator,definition_status,limitations,relationship.method,relationship.boundary_rule,
      relationship.invalid_geometry_policy,relationship.deduplication,relationship.limitation,relationship.calculation_crs].every(printable));
    const {A,B,eligible} = result.populations;
    const seen = new Set();
    const counts = [A,B].map(group => {
      requireValid(exact(group,["definition","population","valid","missing","feature_keys","categories"]) &&
        printable(group.definition) && [group.population,group.valid,group.missing].every(validCount) &&
        group.population === group.valid + group.missing &&
        Array.isArray(group.feature_keys) && group.feature_keys.length === group.population && Array.isArray(group.categories));
      for (const key of group.feature_keys) {
        requireValid(printable(key) && key.startsWith(idPrefix) && !seen.has(key), "Saved groups contain invalid or duplicate feature keys.");
        seen.add(key);
      }
      const map = new Map();
      for (const row of group.categories) {
        requireValid(["boolean","string"].includes(typeof row.value) && validCount(row.count) &&
          row.count > 0 && !map.has(row.value));
        map.set(row.value,row.count);
      }
      requireValid([...map.values()].reduce((sum,n)=>sum+n,0) === group.valid);
      return map;
    });
    requireValid(eligible === seen.size && relationship.primary_eligible_population === eligible &&
      relationship.matched_population === A.population && Array.isArray(result.categories));
    const labels = new Set([...counts[0].keys(),...counts[1].keys()]);
    let largest = null;
    for (const row of result.categories) {
      requireValid(labels.delete(row.category));
      const a = counts[0].get(row.category) ?? 0, b = counts[1].get(row.category) ?? 0;
      const ap = A.valid ? 100 * a / A.valid : null, bp = B.valid ? 100 * b / B.valid : null;
      requireValid(row.a_count === a && row.b_count === b && row.a_percent === ap && row.b_percent === bp &&
        row.difference_pp === (ap === null || bp === null ? null : ap - bp), "Saved counts or category shares are inconsistent.");
      if (row.difference_pp !== null && (!largest || Math.abs(row.difference_pp) > Math.abs(largest.difference_pp))) largest = row;
    }
    requireValid(labels.size === 0 && JSON.stringify(largest) === JSON.stringify(result.summary.largest_difference));
    return {A:new Set(A.feature_keys),B:new Set(B.feature_keys)};
  }

  function ranking(result, parent, memberships, identities) {
    requireValid(exact(result,["id","question","plan","plan_origin","kind","lineage","totals","ranking","evidence"]) &&
      result.kind === "derived_ranking" && parent?.populations && ["A","B"].includes(result.lineage.selected_population));
    const group = result.lineage.selected_population;
    const {plan, totals, ranking:rows} = result;
    requireValid(JSON.stringify(resultSources(result)) === JSON.stringify(resultSources(parent)) &&
      result.lineage.definition === parent.populations[group].definition && result.plan.operation === "rank_features" &&
      plan.scope === "full_layer" && printable(plan.field) && ["asc","desc"].includes(plan.sort_direction) &&
      Number.isInteger(plan.limit) && plan.limit >= 1 && plan.limit <= 20 && plan.filter?.operator === "eq" &&
      plan.filter.field === parent.field && parent.categories.some(row => row.category === plan.filter.value) &&
      totals.scope === parent.populations[group].population && [totals.filtered,totals.eligible,totals.missing].every(validCount) &&
      totals.filtered <= totals.scope && totals.filtered === totals.eligible + totals.missing &&
      result.evidence.id === result.id + ":v1:calculation" && Array.isArray(result.evidence.trace) &&
      [result.evidence.missing_policy,result.evidence.selection_method,result.evidence.limitation].every(printable) &&
      Array.isArray(rows) && rows.length === Math.min(totals.eligible,plan.limit) &&
      Array.isArray(identities) && identities.length === rows.length &&
      identities.every(id => id === null || typeof id === "string" || Number.isFinite(id)));
    const keys = new Set();
    let previous = null;
    for (const row of rows) {
      requireValid(exact(row,["key","value"]) && memberships[group].has(row.key) && !keys.has(row.key) &&
        Number.isFinite(row.value) && (previous === null || (plan.sort_direction === "desc" ?
          previous >= row.value : previous <= row.value)), "A ranked row is outside its saved population or ordering.");
      keys.add(row.key);
      previous = row.value;
    }
  }

  function validate(payload) {
    guardTree(payload);
    requireValid(exact(payload,["title","saved_at","layers","primary","reference","research","report"]) &&
      printable(payload.title) && payload.title.length <= 160 && Number.isFinite(Date.parse(payload.saved_at)) &&
      Array.isArray(payload.layers) && payload.layers.length <= 2, "Project metadata is invalid.");
    for (const layer of payload.layers) descriptor(layer);
    const layerIds = new Set(payload.layers.map(layer => layer.id));
    requireValid(layerIds.size === payload.layers.length && (payload.primary !== null ? layerIds.has(payload.primary) : !layerIds.size) &&
      (payload.reference === null || (layerIds.has(payload.reference) && payload.reference !== payload.primary)),
    "Saved primary or reference roles are invalid.");
    const {entries, turns, selected, wide} = payload.research;
    requireValid(exact(payload.research,["entries","turns","selected","wide"]) && Array.isArray(entries) &&
      Array.isArray(turns) && entries.length <= maxResults && turns.length <= maxResults && typeof wide === "boolean");
    const results = new Map(), membership = new Map(), references = new Set();
    for (const [index,entry] of entries.entries()) {
      requireValid(exact(entry,["result","snapshot","identities","mode"]) && object(entry.result));
      const {result} = entry;
      requireValid(result.id === "research-"+(index+1) && printable(result.question) && result.question.length <= 500 &&
        knownOrigins.has(result.plan_origin) && object(result.plan) && result.plan.status === "ready" && result.plan.message === null);
      const links = resultSources(result);
      for (const identity of Object.values(links)) requireValid(exact(identity,
        ["dataset_id","source_sha256","dataset_version","layer","source_crs","source_attribution"]) &&
        datasetId.test(identity.dataset_id) && sha.test(identity.source_sha256) &&
        identity.dataset_version === "1.0" && printable(identity.layer) && printable(identity.source_crs) &&
        (identity.source_attribution === null || object(identity.source_attribution)));
      requireValid(links.primary.dataset_id !== links.reference.dataset_id);
      snapshot(entry.snapshot,result.id);
      if (result.kind) {
        requireValid(["ranked","original"].includes(entry.mode) && researchId.test(result.lineage.parent_id));
        ranking(result,results.get(result.lineage.parent_id),membership.get(result.lineage.parent_id),entry.identities);
        references.add(result.evidence.id);
      } else {
        requireValid(entry.identities === null && ["both","a","b","original"].includes(entry.mode));
        membership.set(result.id,comparison(result,links.primary.dataset_id+":"));
        for (const item of conversation.evidencePack(result).evidence) references.add(item.id);
      }
      results.set(result.id,result);
    }
    requireValid(selected === "" || results.has(selected));
    const answered = new Set(), completed = new Set();
    for (const [index,turn] of turns.entries()) {
      requireValid(exact(turn,["id","question","intent","origin","status","referenced_result_ids","evidence_refs"],
        ["result_id","plan","answer","message"]) && turn.id === "turn-"+(index+1) && printable(turn.question) &&
        turn.question.length <= 500 && printable(turn.intent) && knownOrigins.has(turn.origin) &&
        Array.isArray(turn.referenced_result_ids) && turn.referenced_result_ids.length <= 1 &&
        turn.referenced_result_ids.every(id => results.has(id)) && Array.isArray(turn.evidence_refs) &&
        turn.evidence_refs.every(id => references.has(id)));
      if (turn.status === "Completed" && turn.answer) {
        const parent = results.get(turn.referenced_result_ids[0]);
        requireValid(parent?.populations && turn.intent === "explain_comparison" && !turn.result_id && !turn.plan);
        const claims = conversation.validateStoredExplanation(turn.answer,parent);
        requireValid(JSON.stringify(claims) === JSON.stringify(turn.answer) &&
          JSON.stringify([...new Set(claims.flatMap(claim => claim.evidence_refs))]) === JSON.stringify(turn.evidence_refs),
        "A saved explanation cites unsupported evidence.");
        answered.add(turn.id);
      } else if (turn.status === "Completed") {
        const result = results.get(turn.result_id);
        requireValid(result && !completed.has(result.id) && turn.question === result.question &&
          turn.origin === result.plan_origin && JSON.stringify(turn.plan) === JSON.stringify(result.plan) &&
          (result.kind ? turn.referenced_result_ids[0] === result.lineage.parent_id : !turn.referenced_result_ids.length));
        completed.add(result.id);
      } else requireValid(turn.status === "Needs attention" && printable(turn.message) && !turn.answer && !turn.result_id && !turn.plan);
    }
    requireValid(completed.size === entries.length);
    const report = payload.report;
    requireValid(exact(report,["title","maps","technical","results","explanations"]) &&
      typeof report.title === "string" && report.title.length <= 160 &&
      typeof report.maps === "boolean" && typeof report.technical === "boolean" &&
      Array.isArray(report.results) && report.results.every(id => results.has(id)) &&
      Array.isArray(report.explanations) && report.explanations.every(id => answered.has(id)), "Saved report settings are invalid.");
    return payload;
  }

  async function digest(text) {
    const buffer = await crypto.subtle.digest("SHA-256",new TextEncoder().encode(text));
    return Array.from(new Uint8Array(buffer),byte => byte.toString(16).padStart(2,"0")).join("");
  }

  async function save(payload) {
    validate(payload);
    const checksum = await digest(JSON.stringify(payload));
    const data = new Blob([JSON.stringify({format:version, sha256:checksum, payload},null,2)+"\n"], {type:"application/json"});
    requireValid(data.size <= maxBytes,"The project exceeds the 24 MiB export limit.");
    const url = URL.createObjectURL(data);
    const link = Object.assign(document.createElement("a"),{href:url,download:"research-project.gis-project.json"});
    link.click();
    setTimeout(() => URL.revokeObjectURL(url),30000);
  }

  async function read(file) {
    requireValid(file && file.size > 0 && file.size <= maxBytes,"Choose a project file smaller than 24 MiB.");
    let envelope;
    try { envelope=JSON.parse(await file.text()); } catch {
      throw new Error("The project file is not valid JSON.");
    }
    requireValid(exact(envelope,["format","sha256","payload"]) && envelope.format === version && sha.test(envelope.sha256),
      "Unsupported project format. Choose a GIS research project v1 file.");
    let checked;
    try { checked = validate(envelope.payload); } catch (error) {
      if (error instanceof TypeError || error instanceof RangeError) throw new Error("The project contains an invalid research record.");
      throw error;
    }
    requireValid(await digest(JSON.stringify(checked)) === envelope.sha256, "The project file failed its integrity check.");
    return checked;
  }

  const implementation = {describe,sameLayer,resultSources,save,read,validate};
  if (typeof module === "object") module.exports = implementation;
  else window.GISProject = implementation;
})();

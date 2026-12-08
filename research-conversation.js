"use strict";

(() => {
  const aliases = {distribution: "r1:distribution", populations: "r1:populations", method: "r1:method", limitation: "r1:limitation"};
  const largest = "largest_category_share_difference";
  const unsupported = "unsupported_conclusion";
  const limitation = "These results describe the imported layers and their raw labels. They cannot establish reference coverage, missing real-world features, feature identity, verified category semantics, causality, statistical significance or representativeness.";
  const exactQuestion = "刚才哪一类差异最大？这是不是说明 OSM 遗漏了很多住宅建筑？";
  const limit = 32;
  const freeze = value => {
    if (value && typeof value === "object" && !Object.isFrozen(value)) {
      Object.values(value).forEach(freeze);
      Object.freeze(value);
    }
    return value;
  };
  const exactKeys = (value, keys) => value && typeof value === "object" && !Array.isArray(value) &&
    Object.keys(value).length === keys.length && keys.every(key => Object.hasOwn(value, key));

  function start() {
    const turns = [];
    return {
      get full() { return turns.length >= limit; },
      list: () => turns.slice(),
      restore(saved) { turns.splice(0, turns.length, ...saved.map(turn => freeze(structuredClone(turn)))); },
      record(turn) {
        if (turns.length >= limit) throw new Error("This session has 32 research turns. Start a new browser session to continue.");
        const saved = freeze(structuredClone({id: "turn-" + (turns.length + 1), ...turn}));
        turns.push(saved);
        return saved;
      },
    };
  }

  function identify(question) {
    const group = /\bgroup\s+[ab]\b|\b(?:non[- ]?)?intersecting group\b|相交组|未相交组/i;
    const referring = /\bresearch-\d+\b|\b(?:previous|earlier|last) (?:research )?result\b|刚才|上一个|前一个|上一结果/i;
    const explain = /差异最大|largest (?:observed )?(?:category[- ]share )?difference/i;
    if (!group.test(question) && !referring.test(question) && !explain.test(question)) return null;
    const ranking = /最高|最低|排序|\b(?:top|bottom|rank|highest|lowest)\b/i.test(question);
    if (ranking && !explain.test(question)) return "derive";
    if (explain.test(question) && !ranking) return "explain";
    return "unsupported";
  }

  function resolve(question, selected, history) {
    const named = [...new Set((question.match(/\bresearch-\d+\b/gi) ?? []).map(value => value.toLowerCase()))];
    if (named.length > 1 || (named.length && selected && named[0] !== selected)) {
      throw new Error("Choose one previous comparison. The result references conflict.");
    }
    const explicit = named[0] ?? selected;
    if (explicit) {
      const entry = history.get(explicit);
      if (!entry?.result.populations) throw new Error("Choose a completed comparison result from this session.");
      return entry;
    }
    const candidates = [...history.values()].filter(entry => entry.result.populations);
    if (candidates.length > 1) throw new Error("More than one comparison is available. Choose the referenced result.");
    if (!candidates.length) throw new Error("Run a comparison before asking a research follow-up.");
    return candidates[0];
  }

  function groupOf(question) {
    const remaining = question.replace(/\b(?:non[- ]?intersecting group|non[- ]intersecting)\b|不相交组|未相交组/gi, " group B ");
    const a = /\b(?:group\s+a|intersecting group)\b|相交组/i.test(remaining);
    const b = /\bgroup\s+b\b/i.test(remaining);
    if (a === b) throw new Error("Choose exactly one saved population, group A (intersecting) or group B (non-intersecting).");
    return a ? "A" : "B";
  }

  function rankingQuestion(question, item) {
    const clean = question.replace(/\bresearch-\d+\b/gi, "");
    if (/\b(?:or|average|mean|sum|delete|edit|coverage|identity)\b|或者|平均|总和|覆盖|遗漏|删除/i.test(clean)) {
      throw new Error("A derived question supports one raw category and one numeric ranking.");
    }
    const matches = item.categories.map(row => row.category).filter(value => typeof value === "string" &&
      new RegExp("(?<![A-Za-z0-9_])" + value.replace(/[.*+?^\x24{}()|[\]\\]/g, "\\$&") + "(?![A-Za-z0-9_])", "u").test(clean));
    if (matches.length !== 1 || !/^[A-Za-z_][A-Za-z0-9_]*$/.test(item.field)) {
      throw new Error("Specify one exact category from the parent result and a numeric field to rank.");
    }
    const value = matches[0];
    const location = clean.indexOf(value);
    if (/["\\\r\n]/.test(value)) throw new Error("Choose a category with a supported exact filter value.");
    const field = new RegExp("(?<![A-Za-z0-9_])" + item.field + "(?![A-Za-z0-9_])", "gi");
    const ranking = (clean.slice(0, location) + " " + clean.slice(location + value.length))
      .replace(/\b(?:group\s+[ab]|(?:non[- ]?)?intersecting group)\b/gi, " ")
      .replace(field, " ").replace(/\bwhere\b|等于|为|=|["'“”]/gi, " ");
    return ranking + " " + item.field + ' = "' + value + '"';
  }

  function evidencePack(item) {
    const ref = (name, type, detail) => ({id: item.id + ":v1:" + name, alias: aliases[name], type, detail});
    return freeze({
      version: "research-evidence-v1", result_id: item.id,
      evidence: [
        ref("distribution", "verified_observation", "Original category counts, valid denominators, shares and observed differences."),
        ref("populations", "population_definition", item.populations.A.definition + " " + item.populations.B.definition),
        ref("method", "calculation_method", item.method.denominator + " " + item.method.relationship.method),
        ref("limitation", "methodological_limitation", limitation + " " + item.method.definition_status),
      ],
      // The pack indexes observations. Numerical rendering reads the frozen result.
      observation_path: "categories",
    });
  }

  function outgoing(item, question) {
    const groups = {};
    for (const key of ["A","B"]) {
      const {population, valid, missing} = item.populations[key];
      groups[key] = {population, valid, missing};
    }
    return {question, result: "r1", groups, categories: item.categories.map(row => ({...row}))};
  }

  function validateExplanation(proposal, item) {
    const row = item.summary.largest_difference;
    if (!row || !exactKeys(proposal, ["result", "claims"]) || proposal.result !== "r1" ||
        !Array.isArray(proposal.claims) || proposal.claims.length !== 2) throw new Error("The explanation does not reference the reviewed comparison.");
    const pack = evidencePack(item);
    const direction = row.difference_pp > 0 ? "A_gt_B" : row.difference_pp < 0 ? "B_gt_A" : "equal";
    const required = {[largest]: [aliases.distribution, aliases.populations, aliases.method],
      [unsupported]: [aliases.populations, aliases.limitation]};
    const seen = new Set();
    return freeze(proposal.claims.map(claim => {
      if (!exactKeys(claim, ["type", "category", "direction", "references"]) || !Object.hasOwn(required, claim.type) ||
          seen.has(claim.type) || !Array.isArray(claim.references) ||
          new Set(claim.references).size !== claim.references.length ||
          claim.references.length !== required[claim.type].length ||
          !required[claim.type].every(ref => claim.references.includes(ref))) {
        throw new Error("The explanation has an unsupported claim, value or evidence reference.");
      }
      seen.add(claim.type);
      if (claim.type === largest ? claim.category !== row.category || claim.direction !== direction :
          claim.category !== null || claim.direction !== null) {
        throw new Error("The proposed category or comparison direction is unsupported.");
      }
      return {type: claim.type, category: claim.category, direction: claim.direction,
        evidence_refs: claim.references.map(alias => pack.evidence.find(entry => entry.alias === alias).id)};
    }));
  }

  function validateStoredExplanation(claims, item) {
    const pack = evidencePack(item);
    return validateExplanation({result: "r1", claims: claims.map(claim => ({
      type: claim.type, category: claim.category, direction: claim.direction,
      references: claim.evidence_refs.map(id => pack.evidence.find(entry => entry.id === id)?.alias),
    }))}, item);
  }

  function localExplanation(item) {
    const row = item.summary.largest_difference;
    if (!row) throw new Error("The saved groups do not have enough valid category values for a share comparison.");
    return validateExplanation({result: "r1", claims: [
      {type: largest, category: row.category, direction: row.difference_pp > 0 ? "A_gt_B" : row.difference_pp < 0 ? "B_gt_A" : "equal",
        references: [aliases.distribution, aliases.populations, aliases.method]},
      {type: unsupported, category: null, direction: null, references: [aliases.populations, aliases.limitation]},
    ]}, item);
  }

  function explanationText(claim, item, question) {
    const a = item.populations.A.valid, b = item.populations.B.valid;
    const row = item.categories.find(value => value.category === claim.category);
    const zh = /[\u3400-\u9fff]/u.test(question);
    if (claim.type === unsupported) {
      const asksOSM = /\bOSM\b/i.test(question) && item.method.relationship.reference.source_attribution?.label === "OSM";
      if (!zh) return limitation;
      const conclusion = asksOSM ? "这项比较无法判断 OSM 是否遗漏住宅建筑" : "这项比较无法判断参考图层的覆盖范围或现实中是否存在遗漏";
      return conclusion + "，也无法确定两层要素的实体对应、类别语义或代表性。结果是描述性差异，无法据此推断因果或统计显著性。";
    }
    const aShare = row.a_count + "/" + a + " (" + row.a_percent.toFixed(2) + "%)";
    const bShare = row.b_count + "/" + b + " (" + row.b_percent.toFixed(2) + "%)";
    const diff = (row.difference_pp > 0 ? "+" : "") + row.difference_pp.toFixed(2);
    const tied = item.categories.filter(value => value.difference_pp !== null &&
      Math.abs(value.difference_pp) === Math.abs(row.difference_pp)).map(value => value.category);
    const label = tied.join(zh ? "、" : ", ");
    if (tied.length > 1 && row.difference_pp !== 0) {
      return zh ? "最大绝对差异并列：" + label + "。其中 " + row.category + " 的 A 组为 " + aShare +
        "，B 组为 " + bShare + "（A − B：" + diff + " 个百分点）。" :
        "Largest absolute difference is tied across " + label + ". For " + row.category + ", A is " + aShare +
        " and B is " + bShare + " (A − B: " + diff + " percentage points).";
    }
    return zh ? row.category + " 的观测占比差异最大。A 相交组 " + aShare + "，B 不相交组 " + bShare +
      "。A − B 为 " + diff + " 个百分点（使用 " + item.field + " 原始类别）。" :
      row.category + " has the largest observed share difference. A (intersecting) " + aShare +
      ", B (non-intersecting) " + bShare + ". A − B is " + diff + " percentage points using the original category labels.";
  }

  function derived({id, question, parent, group, bound, outcome}) {
    return freeze(structuredClone({id, question, kind: "derived_ranking", plan: bound.plan, plan_origin: bound.origin,
      lineage: {parent_id: parent.id, selected_population: group,
        definition: parent.populations[group].definition,
        primary: parent.method.relationship.primary, reference: parent.method.relationship.reference},
      totals: {scope: outcome.scopeTotal, filtered: outcome.total, eligible: outcome.eligible, missing: outcome.missing},
      ranking: outcome.ranking.map(({feature, value}) => ({key: feature.key, value})),
      evidence: {...outcome.evidence, id: id + ":v1:calculation"},
    }));
  }

  const implementation = {start, identify, resolve, groupOf, rankingQuestion, evidencePack, outgoing, validateExplanation,
    localExplanation, validateStoredExplanation, explanationText, derived, exactQuestion};
  if (typeof module === "object") module.exports = implementation;
  else window.GISConversation = implementation;
})();

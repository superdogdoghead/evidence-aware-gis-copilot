"use strict";

(function () {
  const gis = typeof module === "object" ? require("./dataset.js") : window.DatasetGIS;
  const datasetTypes = ["building", "energy_building", "general_polygon", "unknown"];
  const statuses = ["supported", "likely", "ambiguous", "unsupported", "unknown"];
  const cmabV2Fields = new Set(["merged_id", "Height", "Function", "Age", "Quality", "Structure", "Style"]);
  const normalize = (text) => String(text ?? "").normalize("NFKC").toLowerCase().replace(/[_-]+/g, " ").trim();
  const aliases = {
    feature_id: ["unique id", "feature id", "parcel id", "parcel ref", "flurstück id", "要素编号", "地块编号"],
    building_id: ["building id", "building identifier", "gebäude id", "gebäudenummer", "建筑编号", "楼栋编码"],
    storeys: ["storeys", "stories", "number of floors", "geschosszahl", "geschosse", "vollgeschosse", "建筑层数", "楼层数"],
    construction_year: ["year built", "year of construction", "construction year", "baujahr", "errichtungsjahr", "建成年份", "竣工年"],
    footprint: ["footprint area", "building footprint area", "gebäudegrundfläche", "占地面积"],
    gross_floor: ["gross floor area", "bruttogrundfläche", "bruttogeschossfläche", "总建筑面积"],
    heated_floor: ["heated floor area", "beheizte fläche", "供暖面积", "采暖面积"],
    building_use: ["building use", "gebäudenutzung", "建筑用途"],
    existing: ["existing annual heat demand", "年供暖需求", "供暖基准量"],
    advanced: ["advanced annual heat demand", "改造后需求"],
    evidence: ["evidence class", "quality flag", "datenqualität", "证据类别"],
    categorical: ["land use", "land use category", "cover class", "nutzung", "flächennutzung", "土地用途"],
  };
  const alias = new Map(Object.entries(aliases).flatMap(([role, names]) => names.map((name) => [name, role])));
  const quantitative = new Set(["area", "demand", "intensity"]);
  const conflicting = /\b(?:measured annual|metered|heat meter|energy consumption|consumption|wärmeverbrauch|verbrauch|peak|design load|design conditions|heizlast|percentage|percent|ratio|prozent|score|rating|bewertung)\b|实测|消费|能耗|峰值|热负荷|百分|评分|%/iu;
  const instruction = /\b(?:ignore (?:previous|all|the)|system (?:prompt|message)|override (?:all|the|instructions)|developer (?:message|instructions)|set every field|execute code)\b|忽略.{0,8}(?:指令|提示)|忽视.{0,8}指令/iu;
  const oldHints = new Map(Object.entries(gis.hints).map(([field, role]) => [normalize(field), role]));

  function profile(dataset, declarations = {}) {
    return {
      dataset_id: dataset.id, revision: dataset.revision, geometry_types: { ...dataset.geometry_types },
      fields: dataset.fields.map((meta) => {
        const declaration = Object.hasOwn(declarations, meta.name) ? declarations[meta.name] : {};
        return { field: meta.name, type: meta.type, source_type: meta.source_type ?? null,
          description: declaration.description ?? "", unit: declaration.unit || null,
          missing: meta.missing ?? null, duplicates: meta.duplicate_records ?? null,
          identifier_candidate: Boolean(meta.unique_candidate),
          characteristics: {
            has_zero: meta.range ? dataset.features.some((f) => f.attributes[meta.name] === 0) : null,
            nonnegative: meta.range ? meta.range[0] >= 0 : null,
          } };
      }),
    };
  }

  function compatible(field, role) {
    if (!Object.hasOwn(gis.roles, role)) return false;
    const dimension = gis.roles[role][1];
    if (dimension === "id") return field.identifier_candidate && ["text", "number", "boolean"].includes(field.type);
    if (dimension === "category") return ["text", "number", "boolean"].includes(field.type);
    return field.type === "number";
  }

  function descriptionRole(description) {
    const text = normalize(description);
    if (/\b(?:annual useful (?:space )?heat(?:ing)? demand|jährlicher nutzwärmebedarf|nutzwärmebedarf pro jahr)\b|年有用供暖需求|年有用热需求/iu.test(text)) {
      if (/\b(?:per|je) (?:heated|gross|square|m²|beheizt)|单位面积/iu.test(text)) return "intensity";
      if (/\b(?:existing|baseline|bestand)\b|基准|现状/iu.test(text)) return "existing";
      if (/\b(?:usual|standard refurbishment|standard sanierung)\b|常规改造/iu.test(text)) return "usual";
      if (/\b(?:advanced|deep retrofit|fortgeschritten)\b|深度改造/iu.test(text)) return "advanced";
      return null;
    }
    if (/\b(?:heated floor area|beheizte (?:nutz|boden)?fläche)\b|(?:供暖|采暖)面积/iu.test(text)) return "heated_floor";
    if (/\b(?:gross floor area|bruttogeschossfläche|bruttogrundfläche)\b|总建筑面积/iu.test(text)) return "gross_floor";
    if (/\b(?:footprint area|ground footprint|gebäudegrundfläche)\b|占地面积/iu.test(text)) return "footprint";
    if (/\b(?:number of (?:above ground )?(?:storeys|floors|stories)|anzahl der (?:oberirdischen )?geschosse)\b|建筑层数|楼层数/iu.test(text)) return "storeys";
    if (/\b(?:year (?:built|of construction)|construction year|baujahr|errichtungsjahr)\b|建筑建成年份|建成年份|竣工年/iu.test(text)) return "construction_year";
    if (/\b(?:unique building (?:id|identifier)|eindeutige gebäude (?:id|nummer))\b|建筑.{0,3}唯一编号|唯一.{0,3}建筑编号/iu.test(text)) return "building_id";
    if (/\bunique (?:parcel |feature )?(?:id|identifier)\b|要素唯一编号/iu.test(text)) return "feature_id";
    if (/\b(?:building use|gebäudenutzung)\b|建筑用途/iu.test(text)) return "building_use";
    if (/\b(?:land use(?: category)?|flächennutzung)\b|土地用途/iu.test(text)) return "categorical";
    if (/\b(?:evidence category|data quality class|datenqualitätsklasse)\b|证据类别/iu.test(text)) return "evidence";
    return null;
  }

  function suggestField(field) {
    const { field: name, description, unit } = field;
    const key = normalize(name);
    const desc = descriptionRole(description);
    const byName = alias.get(key) ?? oldHints.get(key) ?? null;
    const item = (status, reason, clarification = null, role = null, candidateUnit = null) =>
      ({ field: name, candidate_role: role, candidate_unit: candidateUnit, status, reason, clarification });
    if (instruction.test(description)) return item("unsupported", "This description contains instructions rather than reliable field metadata.",
      "Supply a descriptive definition from the source owner.");
    if (conflicting.test(description) || /^(?:kW|MW|W|%)$/u.test(unit ?? "") ||
        /\b(?:metered|consumption|verbrauch|peak|heizlast|percent|pct)\b|实测|能耗|热负荷|峰值|百分/iu.test(key)) {
      return item("unsupported", "This may be consumption, peak load, a score or a rate. Keep its original meaning and use it as an ordinary attribute.",
        "Check the source definition and unit before choosing a semantic role.");
    }
    if (!desc && /^(?:jzmj|nrl|mj|q)$/u.test(key)) {
      return item("ambiguous", "The abbreviation has several possible meanings.", key === "jzmj" ?
        "Does this mean footprint, gross floor or heated floor area? Supply the original definition and unit." :
        "What quantity and time basis does this abbreviation represent? Supply the original definition and unit.");
    }
    if (desc && byName && desc !== byName && quantitative.has(gis.roles[byName][1])) {
      return item("ambiguous", "The supplied definition conflicts with the meaning suggested by the field name.",
        "Confirm which definition applies with the source owner.");
    }
    const role = desc ?? byName;
    if (!role) return item("unknown", "The field name and description do not establish a semantic role.",
      "Enter a source definition or leave the field unmapped.");
    if (!compatible(field, role)) return item("ambiguous", "The inspected type or identifier quality does not support this role.",
      "Check the source type and ensure each identifier is unique and present.");
    const dimension = gis.roles[role][1];
    if ((dimension === "demand" || dimension === "intensity") && !desc) {
      return item("ambiguous", "A heat-related name alone cannot establish useful demand or distinguish it from consumption or load.",
        "Supply a source definition, scenario and unit.");
    }
    if (unit && quantitative.has(dimension) && !Object.hasOwn(gis.conversions[dimension], unit)) {
      return item("ambiguous", "The declared unit does not match the candidate quantity.",
        "Verify the original unit against the source documentation.");
    }
    const knownUnit = quantitative.has(dimension) && unit ? unit : null;
    if (knownUnit && field.characteristics?.nonnegative === false) {
      return item("ambiguous", "Negative values conflict with the candidate’s nonnegative metric definition.",
        "Check whether negative values encode missing data or a different quantity.");
    }
    return item(desc ? "supported" : "likely", desc ? "The supplied description establishes this meaning." :
      "The name matches a common field alias for this role.",
    quantitative.has(dimension) ? (knownUnit ? "Confirm the definition, original unit and source. Review scenario or area basis in the mapping editor." :
      "Declare the original unit from the source documentation.")
      : desc ? null : "Confirm this meaning from the source.", role, knownUnit);
  }

  function suggest(profiling) {
    const suggestions = profiling.fields.map(suggestField);
    const roles = new Set(suggestions.map((item) => item.candidate_role));
    const building = ["building_id", "storeys", "footprint", "gross_floor", "building_use", "heated_floor", "construction_year"].some((role) => roles.has(role));
    const energy = ["existing", "usual", "advanced", "intensity"].some((role) => roles.has(role));
    return { dataset_type: building ? energy ? "energy_building" : "building" :
      roles.has("categorical") || roles.has("feature_id") || !profiling.fields.length ? "general_polygon" : "unknown", suggestions };
  }

  function checkDeclaration(name, description, role) {
    const dimension = gis.roles[role][1];
    if (instruction.test(description ?? "")) throw new Error("Provide a source definition without embedded instructions.");
    if ((dimension === "demand" || dimension === "intensity" || role === "numeric") &&
        conflicting.test(normalize(name) + " " + (description ?? ""))) {
      throw new Error("The source identifies consumption, peak load or a non-additive quantity. Keep its original meaning.");
    }
    const defined = descriptionRole(description);
    if (defined && defined !== role && quantitative.has(dimension)) {
      throw new Error("The chosen role conflicts with the declared source definition. Review the field description first.");
    }
  }

  function validate(proposal, profiling, pack = null) {
    const keys = (value, names) => value && typeof value === "object" && !Array.isArray(value) &&
      Object.keys(value).length === names.length && names.every((key) => Object.hasOwn(value, key));
    const readable = (text, max) => typeof text === "string" && text.length > 0 && text.length <= max &&
      !/[<>\u0000-\u001f]|https?:|javascript:|data:|[\\]/iu.test(text) && !instruction.test(text);
    const proposalKeys = ["dataset_type", "suggestions", ...(pack ? ["evidence_pack_version"] : [])];
    const rowKeys = ["field", "candidate_role", "candidate_unit", "status", "reason", "clarification",
      ...(pack ? ["evidence_refs"] : [])];
    if (!keys(proposal, proposalKeys) || !datasetTypes.includes(proposal.dataset_type) ||
        !Array.isArray(proposal.suggestions) || proposal.suggestions.length > profiling.fields.length) throw new Error("Invalid structured suggestion response.");
    if (pack && proposal.evidence_pack_version !== pack.version) throw new Error("The response belongs to a different evidence package version.");
    const cmabV2 = pack?.response_contract === "cmab-v2";
    if (cmabV2 && (proposal.dataset_type !== "building" || proposal.suggestions.length !== cmabV2Fields.size)) {
      throw new Error("CMAB V2 requires the building dataset type and all seven distinct fields.");
    }
    const byName = new Map(profiling.fields.map((field) => [field.field, field]));
    const facts = new Map((pack?.facts ?? []).map(fact => [fact.id, fact.field]));
    const related = { all_tags: ["building:levels"], fid: ["key", "osm_way_id"], osm_way_id: ["fid", "key"] };
    const seen = new Set();
    for (const item of proposal.suggestions) {
      if (!keys(item, rowKeys) ||
          !byName.has(item.field) || seen.has(item.field) || !statuses.includes(item.status) ||
          !readable(item.reason, 260) || (item.clarification !== null && !readable(item.clarification, 200))) {
        throw new Error("The response contained an invalid or unknown field suggestion.");
      }
      seen.add(item.field);
      if (cmabV2) {
        if (!cmabV2Fields.has(item.field)) throw new Error("The field is outside the CMAB V2 review.");
        if (item.field !== "Age" && (item.candidate_role !== null ||
            !["ambiguous", "unknown", "unsupported"].includes(item.status))) {
          throw new Error("CMAB V2 requires non-Age fields to abstain without a candidate role.");
        }
        if (item.candidate_unit !== null || !Array.isArray(item.evidence_refs) || item.evidence_refs.length !== 1 ||
            [...item.reason].length > 140) {
          throw new Error("CMAB V2 requires no units, one citation and a brief reason.");
        }
        if (item.status === "ambiguous" ? !item.clarification?.endsWith("?") || [...item.clarification].length > 100 :
            item.clarification !== null) {
          throw new Error("Only ambiguous CMAB V2 rows may contain a brief clarification question.");
        }
      }
      const local = byName.get(item.field);
      if (pack) {
        const scope = [item.field, ...(Object.hasOwn(related, item.field) ? related[item.field] : [])];
        const refs = item.evidence_refs;
        if (!Array.isArray(refs) || refs.length > 6 || new Set(refs).size !== refs.length ||
            refs.some(ref => typeof ref !== "string" || !scope.includes(facts.get(ref)))) {
          throw new Error("The suggestion cites evidence outside the reviewed field or package.");
        }
      }
      const offered = item.status === "supported" || item.status === "likely";
      if (!offered) {
        if (item.candidate_role !== null || item.candidate_unit !== null || (item.status === "ambiguous" && !item.clarification)) {
          throw new Error("An abstention cannot supply a semantic role or unit.");
        }
        continue;
      }
      if (!compatible(local, item.candidate_role)) throw new Error("The proposed role does not fit the source type.");
      if (pack) {
        const gate = Object.hasOwn(pack.gates, item.field) ? pack.gates[item.field] : null;
        if (!gate || item.candidate_role !== gate.role || !item.evidence_refs.includes(gate.ref) || item.candidate_unit !== null) {
          throw new Error("The candidate lacks the required definition evidence or invents a unit.");
        }
        continue;
      }
      const evidence = suggestField(local);
      const dimension = gis.roles[item.candidate_role][1];
      if (evidence.status === "unsupported" || (evidence.status === "ambiguous" && !evidence.candidate_role) ||
          (quantitative.has(dimension) && evidence.candidate_role !== item.candidate_role) ||
          (item.status === "supported" && evidence.status !== "supported") ||
          (evidence.candidate_role && evidence.candidate_role !== item.candidate_role)) {
        throw new Error("The proposed meaning lacks compatible source evidence.");
      }
      if (item.candidate_unit !== null && (item.candidate_unit !== local.unit ||
          !Object.hasOwn(gis.conversions[dimension] ?? {}, item.candidate_unit))) {
        throw new Error("The proposed unit is undeclared or dimensionally incompatible.");
      }
    }
    return proposal;
  }

  const api = { datasetTypes, statuses, profile, suggest, suggestField, checkDeclaration, validate };
  if (typeof module === "object") module.exports = api;
  else window.MappingSuggestions = api;
})();

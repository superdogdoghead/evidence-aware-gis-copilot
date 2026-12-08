"use strict";

(function () {
  const analysis = typeof module === "object" ? require("./analysis.js") : window.HeatDemandAnalysis;
  const roles = {
    feature_id: ["Feature identifier", "id"], building_id: ["Building identifier", "id"],
    footprint: ["Building footprint area", "area"], gross_floor: ["Gross floor area", "area"], heated_floor: ["Heated floor area", "area"],
    storeys: ["Building storeys", "number"], construction_year: ["Construction year", "number"], building_use: ["Building use or category", "category"],
    existing: ["Existing annual heat demand", "demand"], usual: ["Usual annual heat demand", "demand"], advanced: ["Advanced annual heat demand", "demand"],
    intensity: ["Heat-demand intensity", "intensity"], evidence: ["Evidence or quality category", "category"],
    numeric: ["General numeric attribute", "number"], categorical: ["General categorical attribute", "category"],
  };
  const conversions = {
    area: { "m²": ["m²", 1], "ha": ["m²", 10000], "km²": ["m²", 1000000], "ft²": ["m²", .09290304] },
    demand: { "kWh/a": ["MWh/a", .001], "MWh/a": ["MWh/a", 1], "GWh/a": ["MWh/a", 1000] },
    intensity: { "kWh/(m²·a)": ["kWh/(m²·a)", 1], "MWh/(m²·a)": ["kWh/(m²·a)", 1000] },
  };
  const definitions = {
    footprint: "Horizontal ground footprint area",
    gross_floor: "Gross floor area across storeys",
    heated_floor: "Heated or conditioned floor area",
    existing: "Annual useful space-heating demand, Existing scenario",
    usual: "Annual useful space-heating demand, Usual scenario",
    advanced: "Annual useful space-heating demand, Advanced scenario",
    intensity: "Annual useful space-heating demand per explicitly declared area basis",
  };
  const hints = {
    fid: "feature_id", id: "feature_id", "建筑编号": "building_id", floors_est: "storeys", "建筑层数": "storeys",
    Baujahr: "construction_year", "建成年份": "construction_year", "占地面积": "footprint", "建筑用途": "building_use",
    "年供暖需求": "existing", "改造后需求": "advanced", "Fläche_ha": "numeric", Nutzung: "categorical",
  };
  const missing = (value) => value === undefined || value === null;
  const scalar = (value) => ["string", "boolean", "number"].includes(typeof value);

  function mapped(dataset, field, draft) {
    const meta = dataset.fields.find((item) => item.name === field);
    if (!meta || !Object.hasOwn(roles, draft.role)) throw new Error("Choose a field and semantic role.");
    const [, dimension] = roles[draft.role];
    if (["number", "area", "demand", "intensity"].includes(dimension) && meta.type !== "number") {
      throw new Error("This role requires an inspected numeric field.");
    }
    if (dimension === "id" && !meta.unique_candidate) throw new Error("An identifier needs a unique non-missing value for each feature.");
    if (dimension === "category" && !["text", "boolean", "number"].includes(meta.type)) throw new Error("This role requires a scalar field.");
    if (draft.role !== "numeric" && draft.role !== "categorical" &&
        Object.entries(dataset.mappings).some(([key, mapping]) => key !== field && mapping.role === draft.role)) {
      throw new Error("This semantic role already has a confirmed field.");
    }
    const method = ["measured", "estimated", "modelled", "unknown"].includes(draft.method) ? draft.method : "unknown";
    const source = String(draft.source ?? "").trim();
    const basis = String(draft.basis ?? "").trim();
    if (Object.hasOwn(conversions, dimension)) {
      const conversion = conversions[dimension][draft.unit];
      if (!conversion || !source || !draft.confirmed) throw new Error("Confirm the definition, supported original unit and source.");
      if (meta.range[0] < 0) throw new Error("This metric requires nonnegative source values.");
      if (dimension === "demand" && method === "measured") throw new Error("Measured consumption cannot be mapped as useful heat demand.");
      if (dimension === "intensity" && !basis) throw new Error("Declare the intensity denominator.");
      if (!Number.isFinite(meta.range[1] * conversion[1])) throw new Error("The converted values exceed the supported numeric range.");
      return { role: draft.role, definition: definitions[draft.role], source, method, basis, original_unit: draft.unit,
        unit: conversion[0], factor: conversion[1], rule: draft.unit + " × " + conversion[1] + " → " + conversion[0],
        additive: dimension === "demand" };
    }
    const definition = String(draft.definition ?? "").trim();
    if (draft.additive && (draft.role !== "numeric" || !definition || !source || !draft.unit
        || /(?:\bid\b|identif|%|percent|ratio|intensity|评分|编号|强度|bewertung|kennung)/i.test(field + " " + definition + " " + draft.unit))) {
      throw new Error("Declare a named additive quantity with unit and source. Identifiers, scores, rates, percentages and intensities are ineligible.");
    }
    return { role: draft.role, definition: definition || roles[draft.role][0], source: source || "User-confirmed field assignment",
      method, basis: "", original_unit: draft.unit || null, unit: draft.unit || null, factor: 1, rule: "Identity", additive: Boolean(draft.additive) };
  }

  function valueOf(feature, field, dataset) {
    if (field === null) return null;
    if (field.kind === "area") return feature.area_m2;
    const value = Object.hasOwn(feature.attributes, field.name) ? feature.attributes[field.name] : null;
    return !missing(value) && typeof value === "number" && Object.hasOwn(dataset.mappings, field.name) ? value * dataset.mappings[field.name].factor : value;
  }

  function fields(dataset) {
    return [
      { key: "area", name: "Geometry area", type: "number", kind: "area", unit: "m²", additive: false },
      ...dataset.fields.filter(({ type }) => ["number", "text", "boolean"].includes(type)).map((meta, i) => {
        const mapping = Object.hasOwn(dataset.mappings, meta.name) ? dataset.mappings[meta.name] : null;
        const categorical = mapping && roles[mapping.role][1] === "category";
        return { key: "field-" + i, name: meta.name, type: categorical ? "text" : meta.type, unit: mapping?.unit ?? null,
          additive: mapping?.additive ?? false, kind: "attribute", mapping };
      }),
    ];
  }

  function capabilities(dataset) {
    const byRole = new Map(fields(dataset).filter((f) => f.mapping).map((f) => [f.mapping.role, f]));
    const heat = ["existing", "usual", "advanced"].map((r) => byRole.get(r)).filter(Boolean);
    const baseline = byRole.get("existing");
    const alternatives = heat.filter((f) => f !== baseline);
    const compatible = baseline ? alternatives.filter((f) => baseline.mapping.basis &&
        baseline.mapping.basis === f.mapping.basis && baseline.mapping.method !== "unknown" &&
        baseline.mapping.method === f.mapping.method) : [];
    const comparisons = compatible.filter((f) => dataset.features.some((feature) =>
      Number.isFinite(valueOf(feature, baseline, dataset)) && Number.isFinite(valueOf(feature, f, dataset))));
    const areas = ["gross_floor", "heated_floor"].map((r) => byRole.get(r)).filter(Boolean);
    const areaPairs = heat.some((demand) => areas.some((area) => dataset.features.some((feature) =>
      Number.isFinite(valueOf(feature, demand, dataset)) && valueOf(feature, area, dataset) > 0)));
    const comparisonPrerequisite = !baseline ? "Confirm an Existing annual useful heat-demand field." :
      !alternatives.length ? "Confirm a Usual or Advanced annual useful heat-demand field." :
      !compatible.length ? "Existing and alternative need the same declared comparison basis and known production method." :
      "At least one feature needs both estimates.";
    const intensityPrerequisite = !heat.length ? "Confirm an annual useful heat-demand field." :
      !areas.length ? "Confirm gross or heated floor area and its original unit." :
      "At least one feature needs both a demand value and positive floor area.";
    return { byRole, heat, comparisons, areas, report: [
      ["Map and feature inspection", true, "Original attributes and geometry diagnostics", "inspect_features"],
      ["Spatial selection and geometric area", dataset.quality.valid > 0, dataset.quality.valid > 0 ? "Geometry area uses the local equal-area CRS." : "Open a layer with at least one valid polygon.", "select_region"],
      ["Annual heat-demand analysis", Boolean(heat.length), heat.length ? "Annual demand maps, ranking and regional totals are available in Building energy." :
        "Confirm at least one annual useful heat-demand field and unit.", "annual_heat_demand"],
      ["Scenario comparison and savings", Boolean(comparisons.length), comparisons.length ? "The confirmed pair shares a basis and method. Results use paired records." :
        comparisonPrerequisite, "compare_heat_scenarios"],
      ["Heat-demand intensity", areaPairs, areaPairs ? "Choose an eligible gross or heated floor-area denominator." : intensityPrerequisite, "heat_demand_intensity"],
    ] };
  }

  function stats(inventory, field, dataset, sum = false) {
    if (sum && !field?.additive) throw new Error("This attribute has no confirmed additive definition.");
    const values = field ? inventory.map((feature) => valueOf(feature, field, dataset)) : [];
    const present = values.filter((value) => !missing(value));
    const result = { total: inventory.length, valid: field ? present.length : null, missing: field ? values.length - present.length : null };
    if (field?.type !== "number" || !present.length) return { ...result, min: null, max: null, mean: null, sum: null };
    let min = Infinity, max = -Infinity, total = 0;
    for (const n of present) { min = Math.min(min, n); max = Math.max(max, n); total += n; }
    return { ...result, min, max, mean: Number.isFinite(total) ? total / present.length : null, sum: sum && Number.isFinite(total) ? total : null };
  }

  function categoryCounts(inventory, field, dataset) {
    const categories = new Map();
    for (const feature of inventory) {
      const value = valueOf(feature, field, dataset);
      if (scalar(value) && !missing(value)) categories.set(value, (categories.get(value) ?? 0) + 1);
    }
    return [...categories].sort(([first], [second]) => String(first).localeCompare(String(second), "en"))
      .map(([value, count]) => ({value, count}));
  }

  function filter(inventory, field, dataset, { min, max, category, availability }) {
    return inventory.filter((feature) => {
      const value = valueOf(feature, field, dataset);
      if (availability === "missing") return missing(value) && min === null && max === null && category === null;
      if (missing(value)) return availability !== "valid" && min === null && max === null && category === null;
      return (min === null || value >= min) && (max === null || value <= max) && (category === null || value === category);
    });
  }

  function rank(inventory, field, dataset, direction) {
    if (field?.type !== "number") throw new Error("Choose a numeric field to rank features.");
    return inventory.map((feature) => ({ feature, value: valueOf(feature, field, dataset) }))
      .filter(({ value }) => Number.isFinite(value))
      .sort((a, b) => direction * (a.value - b.value) || (a.feature.key < b.feature.key ? -1 : Number(a.feature.key !== b.feature.key)));
  }

  function region(features, extent) {
    return analysis.select_region(features.filter((f) => f.geometry_status === "valid"), extent, [0, 0]);
  }

  function compare(inventory, dataset, alternative) {
    const caps = capabilities(dataset);
    if (!caps.comparisons.some((f) => f.key === alternative?.key)) throw new Error("Confirm a compatible scenario pair.");
    const base = caps.byRole.get("existing");
    const records = inventory.map((feature) => ({ heat: [valueOf(feature, base, dataset), null, valueOf(feature, alternative, dataset)] }));
    return analysis.compare_scenarios(records, "existing", "advanced");
  }

  function intensity(inventory, dataset, demand, area) {
    const caps = capabilities(dataset);
    if (!caps.heat.some((f) => f.key === demand?.key) || !caps.areas.some((f) => f.key === area?.key)) throw new Error("Choose a confirmed demand field and floor-area definition.");
    const data = inventory.map((feature) => ({ heat: [valueOf(feature, demand, dataset), null, null], gfa: valueOf(feature, area, dataset) }));
    const result = analysis.summarize_region(data).scenarios.existing;
    return { value: result.intensity_kwh_m2_a, eligible: result.intensity_buildings };
  }

  const api = { roles, conversions, definitions, hints, mapped, fields, valueOf, capabilities, stats, categoryCounts, filter, rank, region, compare, intensity, missing, scalar };
  if (typeof module === "object") module.exports = api;
  else window.DatasetGIS = api;
})();

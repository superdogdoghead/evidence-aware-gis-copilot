"use strict";

(function () {
  const scenarios = ["existing", "usual", "advanced"];
  const valid = (value) => Number.isFinite(value);

  function bounds_of(rings) {
    const bounds = [Infinity, Infinity, -Infinity, -Infinity];
    for (const ring of rings) {
      for (let i = 0; i < ring.length; i += 2) {
        bounds[0] = Math.min(bounds[0], ring[i]);
        bounds[1] = Math.min(bounds[1], ring[i + 1]);
        bounds[2] = Math.max(bounds[2], ring[i]);
        bounds[3] = Math.max(bounds[3], ring[i + 1]);
      }
    }
    return bounds;
  }

  function decode_buildings(rows) {
    return rows.map((row) => {
      const [key, officialId, existing, usual, advanced, footprint, gfa, floors, floorSource, match, route, confidence, proxy, rings] = row;
      return { key, officialId, heat: [existing, usual, advanced], footprint, gfa, floors, floorSource, match, route, confidence, proxy, rings, bounds: bounds_of(rings) };
    });
  }

  function contains_point(rings, e, n) {
    let inside = false;
    for (const ring of rings) {
      for (let i = 0, j = ring.length - 2; i < ring.length; j = i, i += 2) {
        const northI = ring[i + 1];
        const northJ = ring[j + 1];
        if ((northI > n) !== (northJ > n) && e < (ring[j] - ring[i]) * (n - northI) / (northJ - northI) + ring[i]) {
          inside = !inside;
        }
      }
    }
    return inside;
  }

  function segment_intersects(x, y, endX, endY, rectangle) {
    // Clip the segment's parameter interval against the two closed coordinate ranges.
    const [left, bottom, right, top] = rectangle;
    let lower = 0;
    let upper = 1;
    for (const [start, end, min, max] of [[x, endX, left, right], [y, endY, bottom, top]]) {
      if (start === end) {
        if (start < min || start > max) return false;
      } else {
        const a = (min - start) / (end - start);
        const b = (max - start) / (end - start);
        lower = Math.max(lower, Math.min(a, b));
        upper = Math.min(upper, Math.max(a, b));
        if (lower > upper) return false;
      }
    }
    return true;
  }

  function intersects(building, rectangle) {
    const [left, bottom, right, top] = rectangle;
    const [minX, minY, maxX, maxY] = building.bounds;
    if (maxX < left || minX > right || maxY < bottom || minY > top) return false;
    if (left <= minX && right >= maxX && bottom <= minY && top >= maxY) return true;
    for (const ring of building.rings) {
      for (let i = 0, j = ring.length - 2; i < ring.length; j = i, i += 2) {
        if (segment_intersects(ring[i], ring[i + 1], ring[j], ring[j + 1], rectangle)) return true;
      }
    }
    // When no edge meets the rectangle, a corner test detects a rectangle wholly inside a footprint.
    return contains_point(building.rings, left, bottom);
  }

  function select_region(buildings, extent, origin) {
    const { minE, minN, maxE, maxN } = extent;
    if (![minE, minN, maxE, maxN, ...origin].every(valid) || minE > maxE || minN > maxN) {
      throw new RangeError("Expected ordered finite EPSG:25832 bounds and a coordinate origin.");
    }
    const [e, n] = origin;
    const rectangle = [minE - e, minN - n, maxE - e, maxN - n];
    return buildings.filter((building) => intersects(building, rectangle));
  }

  function summarize_region(buildings) {
    const totals = scenarios.map(() => ({ sum: 0, count: 0, area: 0, areaHeat: 0, areaCount: 0 }));
    let complete = 0;
    for (const { heat, gfa } of buildings) {
      if (heat.every(valid)) complete++;
      for (let i = 0; i < scenarios.length; i++) {
        if (!valid(heat[i])) continue;
        const total = totals[i];
        total.sum += heat[i];
        total.count++;
        if (valid(gfa) && gfa > 0) {
          total.area += gfa;
          total.areaHeat += heat[i];
          total.areaCount++;
        }
      }
    }
    return {
      total_buildings: buildings.length,
      valid_buildings: complete,
      missing_buildings: buildings.length - complete,
      scenarios: Object.fromEntries(totals.map(({ sum, count, area, areaHeat, areaCount }, i) => [scenarios[i], {
        valid_buildings: count,
        missing_buildings: buildings.length - count,
        total_gwh_a: count ? sum / 1000 : null,
        intensity_kwh_m2_a: areaCount ? 1000 * areaHeat / area : null,
        intensity_buildings: areaCount,
      }])),
    };
  }

  function scenario_index(scenario) {
    const index = scenarios.indexOf(scenario);
    if (index === -1) throw new RangeError("Unknown B0 scenario: " + scenario);
    return index;
  }

  function compare_scenarios(buildings, baseline, comparison) {
    const from = scenario_index(baseline);
    const to = scenario_index(comparison);
    let eligible = 0;
    let baselineHeat = 0;
    let comparisonHeat = 0;
    for (const { heat } of buildings) {
      if (!valid(heat[from]) || !valid(heat[to])) continue;
      baselineHeat += heat[from];
      comparisonHeat += heat[to];
      eligible++;
    }
    const savings = baselineHeat - comparisonHeat;
    return {
      baseline,
      comparison,
      eligible_buildings: eligible,
      baseline_gwh_a: eligible ? baselineHeat / 1000 : null,
      comparison_gwh_a: eligible ? comparisonHeat / 1000 : null,
      savings_gwh_a: eligible ? savings / 1000 : null,
      savings_percent: eligible && baselineHeat !== 0 ? 100 * savings / baselineHeat : null,
    };
  }

  function filter_buildings(buildings, { scenario, min_mwh_a = null, max_mwh_a = null, route = null, result = "all" }) {
    const index = scenario_index(scenario);
    if (![min_mwh_a, max_mwh_a].every((n) => n === null || valid(n))
        || (min_mwh_a !== null && max_mwh_a !== null && min_mwh_a > max_mwh_a)
        || !["all", "valid", "missing"].includes(result)) {
      throw new RangeError("Expected an ordered numeric demand range and a valid result filter.");
    }
    const hasRange = min_mwh_a !== null || max_mwh_a !== null;
    return buildings.filter((building) => {
      const value = building.heat[index];
      const available = valid(value);
      if (route !== null && building.route !== route) return false;
      if (result === "missing") return !hasRange && !available;
      if (!available) return result === "all" && !hasRange;
      return (min_mwh_a === null || value >= min_mwh_a) && (max_mwh_a === null || value <= max_mwh_a);
    });
  }

  function rank_buildings(buildings, { metric, scenario, baseline = "existing", limit = 10 }) {
    const index = scenario_index(scenario);
    const from = scenario_index(baseline);
    if (!["demand", "savings"].includes(metric) || !Number.isInteger(limit) || limit < 0) {
      throw new RangeError("Expected a demand or savings ranking and a nonnegative limit.");
    }
    const scores = [];
    for (const { key, heat } of buildings) {
      if (!valid(heat[index])) continue;
      if (metric === "demand") {
        scores.push({ key, value_mwh_a: heat[index] });
      } else if (valid(heat[from])) {
        scores.push({ key, value_mwh_a: heat[from] - heat[index] });
      }
    }
    scores.sort((a, b) => b.value_mwh_a - a.value_mwh_a || (a.key < b.key ? -1 : Number(a.key !== b.key)));
    return scores.slice(0, limit);
  }

  const api = { scenarios, bounds_of, contains_point, decode_buildings, select_region, summarize_region, rank_buildings, filter_buildings, compare_scenarios };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else window.HeatDemandAnalysis = api;
})();

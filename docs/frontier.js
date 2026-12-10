(() => {
  "use strict";

  const data = window.SCFRONTIER_STUDY;
  const { meta, scenarios, diagnostics } = data;
  const study = scenarios[meta.default_scenario];
  const defaultIndex = study.frontier.findIndex(point => Math.abs(point.slack - meta.default_slack) < 1e-10);
  const initial = study.frontier[defaultIndex];
  const get = id => document.getElementById(id);
  const set = (id, value) => { get(id).textContent = value; };
  const slider = get("slack");
  const select = get("scenario");
  const chart = get("chart");
  const chartContent = get("chart-content");
  const svgNamespace = "http://www.w3.org/2000/svg";
  const blue = "#006699";
  const maxSpillover = Math.max(1, ...Object.values(scenarios).flatMap(scenario =>
    scenario.frontier.map(point => point.radius ?? 0)
  ));
  const yStep = gridStep(maxSpillover);
  const yMax = Math.ceil(maxSpillover / yStep) * yStep;

  const descriptions = {
    victoria_down: "Victoria is the sole potentially exposed donor. Its observed price index may be below its no-tax level.",
    victoria_up: "Victoria is the sole potentially exposed donor. Its observed price index may be above its no-tax level, as under buyer substitution.",
    victoria_both: "Victoria is the sole potentially exposed donor. Its observed price index may be above or below its no-tax level.",
    victoria_excluded: "The model is refitted with Victoria removed and with zero spillover for every remaining donor.",
    west_down: "Victoria, Calgary, Edmonton, and Saskatoon may each fall by up to the same cap. This is a preset regional stress test.",
    mixed: "Victoria may fall and Calgary and Edmonton may rise by up to the same cap. Shifts within those bounds vary independently.",
    base_2007: "Only Victoria may fall. The analysis uses the published 2007-base log indexes in place of cumulative changes from January 2012.",
    base_2013: "Only Victoria may fall. Log changes are measured from the alternative January 2013 anchor.",
  };

  function magnitude(value, decimals, preserveSmall = false) {
    const absolute = Math.abs(value);
    const fixed = absolute.toFixed(decimals);
    return preserveSmall && absolute > 0 && Number(fixed) === 0 ? absolute.toPrecision(2) : fixed;
  }

  function signed(value, decimals = 3, preserveSmall = false) {
    const number = magnitude(value, decimals, preserveSmall);
    if (Number(number) === 0) return number;
    return `${value < 0 ? "−" : "+"}${number}`;
  }

  function sufficientCap(radius) {
    if (radius === 0) return "0";
    const decimals = Math.min(12, Math.max(3, 2 - Math.floor(Math.log10(radius))));
    const factor = 10 ** decimals;
    const steps = Math.ceil(radius * factor);
    const cap = (steps / factor).toFixed(decimals);
    return Number(cap) >= radius ? cap : ((steps + 1) / factor).toFixed(decimals);
  }

  function approximate(value, display) {
    return value === 0 ? "0" : `≈${display}`;
  }

  function element(name, attributes, label) {
    const node = document.createElementNS(svgNamespace, name);
    for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
    if (label !== undefined) node.textContent = label;
    chartContent.append(node);
    return node;
  }

  function gridStep(highest) {
    const raw = highest / 5;
    const order = 10 ** Math.floor(Math.log10(raw));
    const scale = [1, 2, 2.5, 5, 10].find(step => step * order >= raw);
    return scale * order;
  }

  function draw(scenario, selected) {
    chartContent.replaceChildren();
    const width = Math.max(280, chart.clientWidth);
    const height = width < 500 ? 258 : 310;
    chart.setAttribute("viewBox", `0 0 ${width} ${height}`);
    chart.setAttribute("height", height);
    chart.setAttribute("data-y-max", yMax);
    const left = width < 500 ? 36 : 43;
    const right = width - 13;
    const top = 31;
    const bottom = height - 48;
    const lastSlack = scenario.frontier.at(-1).slack;
    const x = allowance => left + allowance / lastSlack * (right - left);
    const y = radius => bottom - radius / yMax * (bottom - top);

    element("text", { x: left, y: 16, "font-weight": 600 }, "Required spillover cap (log points)");
    for (let index = 0; index <= Math.round(yMax / yStep); index += 1) {
      const tick = index * yStep;
      element("line", { x1: left, x2: right, y1: y(tick), y2: y(tick), stroke: index === 0 ? "#6e7781" : "#e5e5e5" });
      element("text", { x: left - 8, y: y(tick) + 4, "text-anchor": "end" }, +tick.toPrecision(3));
    }
    const xTicks = width < 500 ? 3 : 6;
    for (let index = 0; index <= xTicks; index += 1) {
      const tick = lastSlack * index / xTicks;
      element("text", { x: x(tick), y: bottom + 18, "text-anchor": "middle" }, tick.toFixed(1));
    }
    element("text", { x: (left + right) / 2, y: height - 6, "text-anchor": "middle" }, "Extra pre-tax fit error (log points)");

    const zero = scenario.zero_slack;
    const zeroVisible = zero !== null && zero > 0 && zero <= lastSlack;
    const points = [...scenario.frontier];
    if (zeroVisible) points.push({ slack: zero, radius: 0 });
    points.sort((a, b) => a.slack - b.slack);
    if (points.every(point => point.radius === null)) {
      element("text", { x: (left + right) / 2, y: (top + bottom) / 2, "text-anchor": "middle" }, "No finite threshold in this range");
    } else {
      let path = "";
      let started = false;
      for (const point of points) {
        if (point.radius === null) {
          started = false;
          continue;
        }
        path += `${started ? "L" : "M"}${x(point.slack)},${y(point.radius)} `;
        started = true;
      }
      element("path", { d: path, fill: "none", stroke: blue, "stroke-width": 2.4, "stroke-linejoin": "round" });
    }

    if (zeroVisible) {
      const markerX = x(zero);
      const roomToRight = markerX < right - 132;
      const labelX = roomToRight ? markerX + 8 : right - 2;
      const anchor = roomToRight ? "start" : "end";
      element("line", { x1: markerX, x2: markerX, y1: bottom, y2: bottom - 29, stroke: "#9b9b9b" });
      element("circle", { cx: markerX, cy: bottom, r: 3, fill: "#5a5a5a" });
      element("text", { x: labelX, y: bottom - 48, "text-anchor": anchor }, "Zero with no spillover");
      element("text", { x: labelX, y: bottom - 32, "text-anchor": anchor }, `≈${zero.toFixed(3)} extra fit error`);
    }
    if (selected.radius !== null) {
      const X = x(selected.slack);
      const Y = y(selected.radius);
      element("line", { x1: X, x2: X, y1: Y, y2: bottom, stroke: blue, "stroke-dasharray": "3 3" });
      element("circle", { id: "selected-point", cx: X, cy: Y, r: 5, fill: blue, stroke: "white", "stroke-width": 1.5, "data-radius": selected.radius });
      if (selected.radius > 0) {
        // The value sits above the point, and moves to its left near the zero-crossing note.
        const nearNote = zeroVisible && X > x(zero) - 150;
        element("text", { x: nearNote ? X - 9 : X + 9, y: Y - 9, "text-anchor": nearNote ? "end" : "start", style: `fill: ${blue}; font-weight: 600` }, selected.radius.toFixed(2));
      }
    }
  }

  function tableRow(body, cells) {
    const row = body.insertRow();
    for (const value of cells) row.insertCell().textContent = value;
  }

  function showCommonFit(scenarioId) {
    const comparison = data.comparisons.common_fit_cap;
    if (!comparison) return;
    const row = comparison.rows.find(candidate => candidate.scenario === scenarioId);
    const cap = comparison.cap.toFixed(3);
    const atCap = `At the common pre-tax fit cap (about ${cap} log points),`;
    let message;
    if (row.status === "different_anchor") {
      message = `The common ${cap}-log-point fit cap applies to January 2012 anchor scenarios. This scenario changes the index anchor.`;
    } else if (row.status === "infeasible_fit") {
      message = `${atCap} no weights fit this donor pool. Its best error is ${row.fit_error.toFixed(3)}.`;
    } else {
      const gap = `the no-spillover gap is [${signed(row.lower)}, ${signed(row.upper)}]`;
      const threshold = row.radius === null
        ? "no finite cap makes it zero."
        : `a cap of ${sufficientCap(row.radius)} log points is sufficient for zero.`;
      message = `${atCap} ${gap} and ${threshold}`;
    }
    set("common-fit", message);
    get("common-fit").hidden = false;
  }

  function update() {
    const scenario = scenarios[select.value];
    const point = scenario.frontier[slider.valueAsNumber];
    const allowance = `+${point.slack.toFixed(2)}`;
    set("slack-value", allowance);
    slider.setAttribute("aria-valuetext", `${point.slack.toFixed(2)} log points of extra pre-tax error`);
    set("scenario-description", descriptions[select.value]);
    set("baseline", `The best pre-tax fit error is ${scenario.fit_error.toFixed(3)} log points. Its post-tax gap without spillover is ${signed(scenario.fit_gap)}.`);
    set("observed-range", `At ${allowance} extra fit error, the pre-tax fit cap is ${point.tolerance.toFixed(3)} and the no-spillover gap is [${signed(point.lower)}, ${signed(point.upper)}] log points.`);
    showCommonFit(select.value);
    draw(scenario, point);

    const isAttainable = point.radius !== null;
    get("witness").hidden = !isAttainable;
    get("unattainable").hidden = isAttainable;
    if (!isAttainable) {
      get("weights").replaceChildren();
      const reason = point.status === "wrong_direction"
        ? "The allowed spillover direction cannot move the observed gap toward zero."
        : select.value === "victoria_excluded"
          ? "All remaining donors are assigned zero spillover in this scenario."
          : "All admissible weights put zero mass on donors that could move the gap toward zero.";
      set("readout", `At ${allowance}, no finite spillover cap admits a zero gap.`);
      set("unattainable", reason);
      set("chart-description", `At ${allowance} extra fit error, zero is unreachable under the selected restrictions.`);
      return;
    }

    const shift = point.spillover.Victoria ?? 0;
    const individual = ["victoria_down", "victoria_up", "victoria_both", "base_2007", "base_2013"].includes(select.value);
    const cap = sufficientCap(point.radius);
    const statement = point.radius === 0
      ? `At ${allowance}, a zero gap is attainable with zero spillover.`
      : individual
        ? `At ${allowance}, allowing Victoria to ${shift < 0 ? "decline" : "rise"} by up to ${cap} log points admits zero.`
        : `At ${allowance}, allowing up to ${cap} log points of spillover per exposed donor admits zero.`;
    set("readout", statement);
    set("chart-description", statement);
    set("equation", `${signed(point.gap, 3, true)} observed gap ${point.correction < 0 ? "−" : "+"} ${magnitude(point.correction, 3, true)} spillover correction ≈ 0 log points.`);
    set("witness-fit", `One zero-gap solution. Maximum pre-tax error ≈${point.pre_error.toFixed(3)} log points.`);
    const weights = get("weights");
    weights.replaceChildren();
    for (const [donor, weight] of Object.entries(point.weights).sort((a, b) => b[1] - a[1])) {
      if (weight <= 1e-10) continue;
      const change = point.spillover[donor] ?? 0;
      tableRow(weights, [donor, `${approximate(weight, magnitude(weight * 100, 2, true))}%`, approximate(change, signed(change, 6, true))]);
    }
  }

  function renderStudySummary() {
    const drop = magnitude(initial.radius, 3, true);
    const delta = initial.slack.toFixed(2);
    const lead = get("study-finding");
    const finding = document.createElement("strong");
    finding.textContent = `a decline of about ${initial.radius.toFixed(2)} log points in Victoria can erase the gap`;
    lead.replaceChildren("In the default scenario with a January 2012 baseline, ", finding, ` with +${delta} extra log points of pre-tax fit error, assuming zero counterfactual prediction error for Vancouver. The decline is relative to Victoria’s no-tax price.`);
    const errors = diagnostics.counterfactual_error;
    const threshold = sufficientCap(errors.zero_spillover_budget);
    set("budget-summary", `At the default +${delta} fit allowance, allowing up to ${threshold} log points of counterfactual error makes zero possible without spillover.`);
    set("budget-caption", `Default Victoria-decline scenario with a January 2012 baseline and +${delta} extra fit error. Values are in log points.`);
    for (const row of errors.rows.slice(0, 3)) {
      tableRow(get("budget-rows"), [approximate(row.budget, magnitude(row.budget, 3, true)), approximate(row.radius, magnitude(row.radius, 3, true))]);
    }

    const placebos = diagnostics.placebos;
    const volatility = diagnostics.victoria_volatility;
    const base = scenarios.base_2007.frontier[defaultIndex];
    const rows = [
      ["Last pre-tax year, held-out maximum error", `${diagnostics.holdout.holdout_max_error.toFixed(2)} log points`],
      ["Placebo best-fit gaps as large as the actual gap", `${placebos.fit_gaps_at_least_actual} of ${placebos.count}`],
      ["Placebo zeros with no spillover at the default fit allowance", `${placebos.zero_no_spillover_at_default} of ${placebos.count}`],
      ["Victoria threshold using published 2007-base indexes", base.radius === null ? "No finite threshold" : `${approximate(base.radius, magnitude(base.radius, 3, true))} log points`],
      ["Finite downward placebo thresholds as large as the actual threshold", `${placebos.finite_downward_above_actual} of ${placebos.finite_downward}`],
    ];
    const holdout = diagnostics.holdout.two_month;
    if (holdout) {
      rows.splice(1, 0, [
        "Held-out two-month gaps as large as the actual gap",
        `${holdout.at_least_actual_gap} of ${holdout.count}. Observed range [${signed(holdout.min)}, ${signed(holdout.max)}] log points.`,
      ]);
      set("extrapolation", `The rolling pre-tax two-month forecasts had a median absolute gap of ${placebos.fit_gap_abs_median.toFixed(3)} log points. The gaps give a descriptive scale for extrapolation error.`);
      get("extrapolation").hidden = false;
    }
    const block = diagnostics.blocked_calibration;
    if (block) {
      rows.push([
        "Later equal-length forecasts inside the frozen pre-tax prediction allowance",
        `${block.backtest_covered} of ${block.backtest_count}, with a ${block.error_budget.toFixed(3)}-log-point allowance.`,
      ]);
    }
    const monthly = diagnostics.monthly_policy_window?.rows;
    if (monthly) {
      const monthName = new Intl.DateTimeFormat("en", { month: "long", timeZone: "UTC" });
      rows.push([
        "Victoria threshold using one outcome month at a time",
        monthly.map(row => `${monthName.format(new Date(`${row.month}-01`))} ${approximate(row.radius, magnitude(row.radius, 3))}`).join(" and ") + " log points at the default fit allowance.",
      ]);
    }
    const spatial = diagnostics.spatial_calibration;
    if (spatial) {
      rows.push([
        "Late market windows within the largest early budget from other markets",
        `${spatial.leave_city_out_covered} of ${spatial.backtest_count} across ${spatial.market_count} comparison markets.`,
      ]);
      if (spatial.dominant_budget_market) {
        const dominant = spatial.dominant_budget_market;
        const budget = spatial.markets.find(row => row.market === dominant).own_budget;
        const frozen = spatial.fixed_anchor_p90;
        set("spatial-calibration", [
          `${dominant} supplied the ${budget.toFixed(3)}-log-point budget for ${spatial.dominant_budget_peer_count} of ${spatial.market_count} comparison markets.`,
          `Excluding its budget leaves ${spatial.leave_city_out_excluding_dominant_covered} of ${spatial.backtest_count} covered.`,
          `Vancouver’s own early budget covered ${block.backtest_covered} of ${block.backtest_count}.`,
          `With a fixed January 2012 anchor and a 90th-percentile budget that excludes the target market from early fits, coverage is ${frozen.covered} of ${frozen.count} in the comparison markets and ${frozen.vancouver_covered} of ${frozen.vancouver_count} in Vancouver.`,
          `The resulting ${frozen.vancouver_budget.toFixed(3)}-log-point Vancouver budget admits both signs at the default fit allowance.`,
        ].join(" "));
        get("spatial-calibration").hidden = false;
      }
    }
    for (const row of rows) tableRow(get("validation-rows"), row);

    if (data.stress_simulation) {
      const simulation = data.stress_simulation;
      const stress = simulation.rows.find(row => row.scenario === "combined_negative" && row.method === "joint");
      const simulationRows = [[
        "Joint wrong-sign rate for a small negative effect under combined stress",
        `${(100 * stress.incorrect_sign).toFixed(1)}% across ${simulation.repetitions_per_scenario} runs`,
      ]];
      const stable = simulation.rows.find(row => row.scenario === "stable_positive" && row.method === "joint");
      if (stable.abstain_count !== undefined) {
        simulationRows.push([
          "Joint range abstentions for a small positive effect under stable conditions",
          `${stable.abstain_count} of ${simulation.repetitions_per_scenario}`,
        ]);
      }
      const crossed = simulation.crossed_grid_rows?.filter(row => row.true_effect === -0.10 && row.drift_share === 0.12 && row.assumed_radius === 0.35 && row.method === "joint");
      if (crossed?.length) {
        const victoria = crossed.find(row => row.drift_target === "Victoria");
        const toronto = crossed.find(row => row.drift_target === "Toronto and Oshawa");
        simulationRows.push([
          "Joint decisions at −0.10 true effect, 12% weight drift and a 0.35-log-point cap",
          `${victoria.correct_sign_count} correct with drift toward Victoria. ${toronto.incorrect_sign_count} wrong with drift toward Toronto and Oshawa.`,
        ]);
      }
      const heldout = simulation.risk_coverage_rows?.find(row =>
        row.assumed_radius === 0.35 && row.target_coverage === 0.50 && row.method === "joint"
      );
      if (heldout) {
        const coverage = (100 * heldout.evaluation_coverage).toFixed(1);
        const risk = heldout.wrong_given_call === null ? "" : ` ${(100 * heldout.wrong_given_call).toFixed(1)}% of calls had the wrong sign.`;
        simulationRows.push([
          "Joint sign decisions after setting cutoffs on separate simulations",
          `At a 50% target and a 0.35-log-point cap, the method called a sign in ${coverage}% of held-out cases.${risk}`,
        ]);
      }
      for (const row of simulationRows) tableRow(get("simulation-rows"), row);
    }
    const comparison = data.comparisons;
    set("joint-comparison", `At the default fit allowance and boundary cap, the lowest gap is ${signed(comparison.fixed_weight.lower)} log points when only spillover varies and ${signed(comparison.weights_only.lower)} when only weights vary. Varying both brings it to ${signed(comparison.joint.lower)}.`);
    set("calibration", `Across ${volatility.count} overlapping two-month pre-tax changes in Victoria’s index, the median absolute change was ${volatility.median.toFixed(2)} log points. ${volatility.at_least_default} of ${volatility.count} reached the ${drop}-log-point threshold in either direction, and ${volatility.at_most_negative_default} of ${volatility.count} were declines of that size.`);
  }

  for (const [id, scenario] of Object.entries(scenarios)) {
    const option = document.createElement("option");
    option.value = id;
    option.textContent = scenario.label;
    select.append(option);
  }
  select.value = meta.default_scenario;
  slider.max = study.frontier.length - 1;
  slider.value = defaultIndex;
  select.addEventListener("change", update);
  slider.addEventListener("input", update);
  window.addEventListener("resize", update);
  renderStudySummary();
  update();
})();

"use strict";

const DONE_GATE = new Set(["PASS", "PASS WITH CONDITIONS", "N/A"]);
const PHASE_TITLES = ["Orchestrator", "Phase 1 (parallel)", "Phase 2 (serial)", "Phase 3 (optimization/integration)", "Phase 4 (verification)"];
const KIND_LABELS = { measured: "measured", derived: "derived", estimated: "estimated" };
const STAGE_LABELS = { prefill: "Prefill", decode_30: "Decode #30" };
const STAGE_DESC = { baseline: "baseline", impl: "implementation", final: "final" };
const stageText = (s) => STAGE_DESC[s] || s;
const SVG_NS = "http://www.w3.org/2000/svg";

let refreshMs = 3000;
let clockSkewMs = 0;
let selectedKernelLabel = "";
let userPickedLabel = false;

function el(tag, props = {}, children = []) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "text") node.textContent = value;
    else if (key === "className") node.className = value;
    else node.setAttribute(key, value);
  }
  for (const child of [].concat(children)) {
    if (child !== null && child !== undefined) node.append(child);
  }
  return node;
}

function svg(tag, attrs = {}) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  return node;
}

function statusClass(status) {
  switch (status) {
    case "PASS": case "DONE": return "pass";
    case "PASS WITH CONDITIONS": return "cond";
    case "BLOCKED": return "blocked";
    case "FAILED": return "failed";
    case "RUNNING": return "running";
    case "IN PROGRESS": return "progress";
    case "N/A": return "na";
    default: return "idle";
  }
}

function badge(status) {
  return el("span", { className: `badge s-${statusClass(status)}`, text: status || "—" });
}

function fmtTime(iso) {
  if (!iso) return "";
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : date.toLocaleString();
}

function fmtDuration(start, end) {
  if (!start) return "";
  const ms = (end ? new Date(end) : new Date(Date.now() + clockSkewMs)) - new Date(start);
  if (!(ms >= 0)) return "";
  const minutes = Math.floor(ms / 60000);
  if (minutes < 1) return `${Math.floor(ms / 1000)}s`;
  if (minutes < 60) return `${minutes}m`;
  return `${Math.floor(minutes / 60)}h${minutes % 60}m`;
}

function fmtNumber(value) {
  if (typeof value !== "number" || !Number.isFinite(value)) return String(value);
  const abs = Math.abs(value);
  if (abs >= 1000) return value.toFixed(0);
  if (abs >= 100) return value.toFixed(1);
  return value.toFixed(abs >= 1 ? 2 : 3);
}

function fmtTokens(value) {
  if (value >= 1e9) return `${(value / 1e9).toFixed(2)}B`;
  if (value >= 1e6) return `${(value / 1e6).toFixed(2)}M`;
  if (value >= 1e3) return `${(value / 1e3).toFixed(1)}K`;
  return String(value);
}

// USD from usage.jsonl `cost_usd` (exact usage x list price, written by scripts/usage_ingest.py).
// Records without a price (cost_usd null / missing) are counted in `unpriced`, never estimated.
function fmtUsd(value) {
  if (value === null || value === undefined) return "—";
  if (value >= 1) return `$${value.toFixed(2)}`;
  if (value >= 0.01) return `$${value.toFixed(3)}`;
  return `$${value.toFixed(4)}`;
}

function aggregateTokens(usage) {
  const byAgent = new Map();
  const byModel = new Map();
  const totals = { input: 0, output: 0, cached: 0, total: 0, estimated: 0, records: 0, cost: 0, unpriced: 0 };
  const add = (map, key, record) => {
    const entry = map.get(key) || { input: 0, output: 0, cached: 0, total: 0, estimated: 0, records: 0, cost: 0, unpriced: 0, models: new Set() };
    entry.input += record.input; entry.output += record.output; entry.cached += record.cached; entry.total += record.total;
    entry.records += 1;
    if (record.kind === "estimated") entry.estimated += record.total;
    if (typeof record.cost_usd === "number") entry.cost += record.cost_usd; else entry.unpriced += 1;
    if (record.model) entry.models.add(record.model);
    map.set(key, entry);
  };
  for (const record of usage) {
    if (typeof record.total !== "number") continue;
    add(byAgent, record.agent, record);
    add(byModel, record.model || "unlabeled", record);
    totals.input += record.input; totals.output += record.output; totals.cached += record.cached; totals.total += record.total;
    totals.records += 1;
    if (record.kind === "estimated") totals.estimated += record.total;
    if (typeof record.cost_usd === "number") totals.cost += record.cost_usd; else totals.unpriced += 1;
  }
  return { byAgent, byModel, totals };
}

function shareCell(value, max, total) {
  const bar = el("div", { className: "share-bar" });
  bar.style.width = `${Math.max(4, (value / Math.max(max, 1)) * 80)}px`;
  const pct = total ? (value / total) * 100 : 0;
  return el("td", { className: "num" }, el("div", { className: "share" }, [bar, el("span", { text: `${pct.toFixed(1)}%` })]));
}

function tokenTable(headers, rows) {
  return el("table", {}, [
    el("thead", {}, el("tr", {}, headers.map((h) => el("th", { text: h })))),
    el("tbody", {}, rows),
  ]);
}

function tokenChart(state, usage) {
  const records = usage.filter((r) => typeof r.total === "number").sort((a, b) => String(a.ts).localeCompare(String(b.ts)));
  if (records.length < 2) return null;
  const width = 360, height = 160, left = 48, right = 24, top = 12, bottom = 24;
  let sum = 0;
  const points = records.map((r) => ({ r, cum: (sum += r.total) }));
  // Plot by record order: parallel agents report in bursts, so wall-clock spacing is unreadable.
  const x = (i) => left + (i * (width - left - right)) / records.length;
  const y = (v) => top + ((sum - v) / Math.max(sum, 1)) * (height - top - bottom);
  const root = svg("svg", { viewBox: `0 0 ${width} ${height}`, role: "img" });
  root.append(svg("line", { class: "axis", x1: left, y1: top, x2: left, y2: height - bottom }));
  root.append(svg("line", { class: "axis", x1: left, y1: height - bottom, x2: width - right, y2: height - bottom }));
  for (const [v, anchorY] of [[sum, y(sum) + 3], [0, y(0) + 3]]) {
    const label = svg("text", { class: "grid-label", x: left - 4, y: anchorY, "text-anchor": "end" });
    label.textContent = fmtTokens(v);
    root.append(label);
  }
  const line = [`${x(0)},${y(0)}`, ...points.map((p, i) => `${x(i + 1)},${y(p.cum)}`)];
  root.append(svg("polyline", { class: "line", points: line.join(" ") }));
  points.forEach((p, i) => {
    const reported = p.r.kind === "reported";
    const dot = svg("circle", { cx: x(i + 1), cy: y(p.cum), r: 3, fill: reported ? "#6aa8ff" : "#182031", stroke: reported ? "#6aa8ff" : "#8b97ad", "stroke-width": 2 });
    const tip = svg("title");
    const agent = state.agents[p.r.agent];
    tip.textContent = `${agent ? agent.label : p.r.agent}\n+${fmtTokens(p.r.total)} (${p.r.kind})\ncumulative ${fmtTokens(p.cum)}\n${fmtTime(p.r.ts)}`;
    dot.append(tip);
    root.append(dot);
  });
  const first = new Date(records[0].ts).toLocaleTimeString();
  const last = new Date(records[records.length - 1].ts).toLocaleTimeString();
  for (const [text, pos, anchor] of first === last ? [[last, width - right, "end"]] : [[first, left, "start"], [last, width - right, "end"]]) {
    const label = svg("text", { class: "grid-label", x: pos, y: height - bottom + 14, "text-anchor": anchor });
    label.textContent = text;
    root.append(label);
  }
  return el("div", { className: "chart" }, [el("div", { className: "metric-title", text: `Cumulative token usage (in record order, ${records.length} records)` }), root]);
}

function renderTokens(state, usage, tokens) {
  const { byAgent, byModel, totals } = tokens;
  const stat = (label, value) => el("span", { text: label }, el("b", { text: value }));
  const cacheRate = totals.input ? `${((totals.cached / totals.input) * 100).toFixed(1)}%` : "—";
  const estRate = totals.total ? `${((totals.estimated / totals.total) * 100).toFixed(1)}%` : "—";
  replace("token-stats", [
    stat("Total", fmtTokens(totals.total)),
    stat("Input", fmtTokens(totals.input)),
    stat("Output", fmtTokens(totals.output)),
    stat("Cache hit", cacheRate),
    stat("Estimated share", estRate),
    stat("Cost (USD)", fmtUsd(totals.cost)),
    stat("Records", String(totals.records)),
    totals.unpriced ? stat("Unpriced records", String(totals.unpriced)) : null,
  ].filter(Boolean));

  const budget = Number((state.task || {}).token_budget);
  if (budget > 0) {
    const pct = (totals.total / budget) * 100;
    const fill = el("div", { className: `progress-fill${pct > 100 ? " over" : ""}` });
    fill.style.width = `${Math.min(pct, 100)}%`;
    replace("token-budget", el("div", { className: "budget-row" }, [
      el("span", { className: "muted", text: "Budget" }),
      el("div", { className: "progress" }, fill),
      el("span", { text: `${pct.toFixed(1)}% of ${fmtTokens(budget)}` }),
    ]));
  } else {
    replace("token-budget", []);
  }

  if (!totals.records) {
    replace("token-agents", el("div", { className: "empty", text: "No token records yet" }));
    replace("token-models", []);
    replace("token-chart", []);
    return;
  }
  const agentRows = [...byAgent.entries()].sort((a, b) => b[1].total - a[1].total);
  const maxAgent = agentRows[0][1].total;
  replace("token-agents", tokenTable(
    ["Agent", "Model", "Calls", "Input", "Output", "Cached", "Total", "Cost", "Share"],
    agentRows.map(([name, t]) => {
      const agent = state.agents[name];
      const nameCell = el("td", { className: "kname", text: agent ? agent.label : name });
      if (t.estimated) nameCell.append(el("span", { className: "tag-est", text: t.estimated === t.total ? "estimated" : "partly estimated" }));
      return el("tr", {}, [
        nameCell,
        el("td", { className: "kname", text: [...t.models].join(", ") || "—" }),
        el("td", { className: "num", text: String(t.records) }),
        el("td", { className: "num", text: fmtTokens(t.input) }),
        el("td", { className: "num", text: fmtTokens(t.output) }),
        el("td", { className: "num", text: fmtTokens(t.cached) }),
        el("td", { className: "num", text: fmtTokens(t.total) }),
        el("td", { className: "num", text: t.unpriced === t.records ? "—" : fmtUsd(t.cost) }),
        shareCell(t.total, maxAgent, totals.total),
      ]);
    }),
  ));
  const modelRows = [...byModel.entries()].sort((a, b) => b[1].total - a[1].total);
  replace("token-models", tokenTable(
    ["Model", "Input", "Output", "Total", "Cost", "Share"],
    modelRows.map(([model, t]) => el("tr", {}, [
      el("td", { className: "kname", text: model }),
      el("td", { className: "num", text: fmtTokens(t.input) }),
      el("td", { className: "num", text: fmtTokens(t.output) }),
      el("td", { className: "num", text: fmtTokens(t.total) }),
      el("td", { className: "num", text: t.unpriced === t.records ? "—" : fmtUsd(t.cost) }),
      shareCell(t.total, modelRows[0][1].total, totals.total),
    ])),
  ));
  replace("token-chart", tokenChart(state, usage) || []);
}

function replace(id, children) {
  document.getElementById(id).replaceChildren(...[].concat(children));
}

function overallStatus(state) {
  if (state.final && state.final.status) return state.final.status;
  const gates = Object.values(state.gates);
  const agents = Object.values(state.agents);
  if (gates.some((g) => g.status === "BLOCKED") || agents.some((a) => a.status === "BLOCKED" || a.status === "FAILED")) {
    return "BLOCKED";
  }
  if (gates.every((g) => DONE_GATE.has(g.status))) return "PASS";
  return "IN PROGRESS";
}

function renderHeader(state) {
  const task = state.task || {};
  document.getElementById("task-name").textContent = task.name || "OpenVINO GPU Plugin Task";
  document.title = `${task.name || "Task"} · Dashboard`;
  const meta = [task.remote_host && `Remote: ${task.remote_host}`, task.model && `Model: ${task.model}`, task.created_at && `Created: ${fmtTime(task.created_at)}`];
  document.getElementById("task-meta").textContent = meta.filter(Boolean).join("  ·  ");
  const status = overallStatus(state);
  const node = document.getElementById("overall-status");
  node.textContent = status;
  node.className = `badge s-${statusClass(status)}`;
  document.getElementById("updated-at").textContent = `Updated ${fmtTime(state.updated_at)}`;
}

function renderProgress(state, tokenTotals) {
  const gateIds = Object.keys(state.gates);
  const gates = gateIds.map((id) => state.gates[id]);
  const done = gates.filter((g) => DONE_GATE.has(g.status)).length;
  const inProgress = gates.filter((g) => g.status === "IN PROGRESS").length;
  const pct = Math.round(((done + inProgress * 0.5) / gates.length) * 100);
  document.getElementById("progress-fill").style.width = `${pct}%`;
  document.getElementById("progress-text").textContent = `${pct}%`;

  const agents = Object.values(state.agents);
  const count = (status) => agents.filter((a) => a.status === status).length;
  const currentIndex = gates.findIndex((g) => !DONE_GATE.has(g.status));
  const current = currentIndex >= 0 ? `${gateIds[currentIndex]} ${gates[currentIndex].name}` : "All done";
  const stat = (label, value) => el("span", { text: label }, el("b", { text: String(value) }));
  replace("progress-stats", [
    stat("Current gate", current),
    stat("Gates done", `${done}/${gates.length}`),
    stat("Agents running", count("RUNNING")),
    stat("Agents done", `${count("DONE")}/${agents.length}`),
    stat("Blocked/failed", count("BLOCKED") + count("FAILED") + gates.filter((g) => g.status === "BLOCKED").length),
    stat("Optimization round", (state.task && state.task.loop_round) || 0),
    stat("Tokens used", fmtTokens(tokenTotals.total)),
  ]);

  replace("gates", gateIds.map((id, index) => {
    const gate = state.gates[id];
    const item = el("li", { className: `gate b-${statusClass(gate.status)}${index === currentIndex ? " current" : ""}` }, [
      el("div", { className: "gid", text: id }),
      el("div", { className: "gname", text: gate.name }),
      badge(gate.status),
      gate.note ? el("div", { className: "gnote", text: gate.note }) : null,
    ]);
    item.title = [gate.evidence && `Evidence: ${gate.evidence}`, gate.updated_at && `Updated: ${fmtTime(gate.updated_at)}`].filter(Boolean).join("\n");
    return item;
  }));
}

function renderFinal(state) {
  const final = state.final || {};
  if (!final.status) {
    replace("final", el("div", { className: "empty", text: "Workflow not finished yet" }));
  } else {
    replace("final", [
      badge(final.status),
      el("p", { className: "final-summary", text: final.summary }),
      final.report ? el("div", { className: "muted", text: `Report: ${final.report}` }) : null,
      final.commit ? el("div", { className: "muted", text: `Remote commit: ${final.commit}${final.remote_host ? ` · ${final.remote_host}` : ""}` }) : null,
      el("div", { className: "muted", text: fmtTime(final.updated_at) }),
    ]);
  }
  const rows = Object.entries(state.task || {}).filter(([key]) => key !== "name");
  replace("task-info", rows.flatMap(([key, value]) => [el("dt", { text: key }), el("dd", { text: String(value) })]));
}

function renderAgents(state, tokensByAgent) {
  const phases = PHASE_TITLES.map((title, phase) => {
    const cards = Object.entries(state.agents)
      .filter(([, agent]) => agent.phase === phase)
      .map(([name, agent]) => {
        const used = tokensByAgent.get(name);
        const meta = [
          agent.runs ? `${agent.runs} run${agent.runs === 1 ? "" : "s"}` : "",
          agent.started_at ? `elapsed ${fmtDuration(agent.started_at, agent.status === "RUNNING" ? "" : agent.ended_at)}` : "",
          used ? `tokens ${fmtTokens(used.total)}${used.estimated ? " (partly estimated)" : ""}` : "",
          used && used.unpriced < used.records ? `cost ${fmtUsd(used.cost)}` : "",
        ].filter(Boolean).join(" · ");
        const card = el("div", { className: `agent b-${statusClass(agent.status)}` }, [
          el("div", { className: "agent-head" }, [el("span", { className: "agent-name", text: agent.label }), badge(agent.status)]),
          meta ? el("div", { className: "agent-meta", text: meta }) : null,
          agent.model ? el("div", { className: "agent-meta", text: `Model: ${agent.model} (${agent.model_tier || ""})` }) : null,
          agent.output ? el("div", { className: "agent-meta", text: `Output: ${agent.output}` }) : null,
          agent.note ? el("div", { className: "agent-meta", text: agent.note }) : null,
        ]);
        card.title = name;
        return card;
      });
    return el("div", { className: "phase" }, [el("h3", { text: title }), ...cards]);
  });
  replace("agents", phases);
}

// Stages like "opt-1-off" are same-binary A/B control arms, not optimization steps.
const isControlStage = (stage) => /-off$/.test(String(stage || ""));

function groupMetrics(metrics) {
  const groups = new Map();
  for (const m of metrics) {
    if (typeof m.value !== "number" || isControlStage(m.stage)) continue;
    // Different sources (e.g. plugin trace vs driver fdinfo) are not comparable.
    const key = `${m.name}|${m.scenario || ""}|${m.unit}|${m.source || ""}`;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(m);
  }
  for (const samples of groups.values()) samples.sort((a, b) => String(a.ts).localeCompare(String(b.ts)));
  return groups;
}

function title(sample) {
  const base = sample.scenario ? `${sample.name} · ${sample.scenario}` : sample.name;
  return sample.source ? `${base} · ${sample.source}` : base;
}

function metricCard(samples) {
  const measured = samples.filter((s) => s.kind === "measured");
  const pool = measured.length ? measured : samples;
  const latest = pool[pool.length - 1];
  const baseline = pool.find((s) => s.stage === "baseline") || pool[0];
  const reference = [...samples].reverse().find((s) => s.kind !== "measured");
  let delta = null;
  if (baseline !== latest && baseline.value !== 0) {
    const pct = ((latest.value - baseline.value) / Math.abs(baseline.value)) * 100;
    const good = latest.better === "lower" ? pct < 0 : pct > 0;
    delta = el("span", { className: `delta ${good ? "good" : "bad"}`, text: `${pct > 0 ? "+" : ""}${pct.toFixed(1)}% vs ${baseline.stage}` });
  }
  return el("div", { className: "metric" }, [
    el("div", { className: "metric-title", text: title(latest) }),
    el("div", { className: "metric-value", text: fmtNumber(latest.value) }, el("small", { text: latest.unit })),
    el("div", { className: "muted" }, [
      el("span", { text: `${latest.stage} · ${KIND_LABELS[latest.kind] || latest.kind}${latest.source ? ` · ${latest.source}` : ""}  ` }),
      delta,
    ]),
    reference && measured.length
      ? el("div", { className: "muted", text: `Reference ${reference.stage}: ${fmtNumber(reference.value)} ${reference.unit} (${KIND_LABELS[reference.kind] || reference.kind})` })
      : null,
  ]);
}

function metricChart(samples) {
  const width = 360, height = 180, left = 44, right = 24, top = 12, bottom = 28;
  const values = samples.map((s) => s.value);
  let min = Math.min(...values), max = Math.max(...values);
  if (min === max) { min -= Math.abs(min) * 0.1 || 1; max += Math.abs(max) * 0.1 || 1; }
  const pad = (max - min) * 0.1;
  min -= pad; max += pad;
  const x = (i) => left + (samples.length === 1 ? (width - left - right) / 2 : (i * (width - left - right)) / (samples.length - 1));
  const y = (v) => top + ((max - v) * (height - top - bottom)) / (max - min);

  const root = svg("svg", { viewBox: `0 0 ${width} ${height}`, role: "img" });
  root.append(svg("line", { class: "axis", x1: left, y1: top, x2: left, y2: height - bottom }));
  root.append(svg("line", { class: "axis", x1: left, y1: height - bottom, x2: width - right, y2: height - bottom }));
  for (const v of [max - pad, min + pad]) {
    const label = svg("text", { class: "grid-label", x: left - 4, y: y(v) + 3, "text-anchor": "end" });
    label.textContent = fmtNumber(v);
    root.append(label);
  }
  const trend = samples.map((s, i) => [s, i]).filter(([s]) => s.kind === "measured");
  if (trend.length > 1) {
    root.append(svg("polyline", { class: "line", points: trend.map(([s, i]) => `${x(i)},${y(s.value)}`).join(" ") }));
  }
  const step = Math.ceil(samples.length / 8);
  samples.forEach((s, i) => {
    const measured = s.kind === "measured";
    const point = svg("circle", {
      cx: x(i), cy: y(s.value), r: 4,
      fill: measured ? "#6aa8ff" : "#182031",
      stroke: s.kind === "derived" ? "#c7a43a" : measured ? "#6aa8ff" : "#8b97ad",
      "stroke-width": 2,
      "stroke-dasharray": s.kind === "estimated" ? "2 2" : "",
    });
    const tip = svg("title");
    tip.textContent = `${fmtNumber(s.value)} ${s.unit}\n${s.stage} · ${KIND_LABELS[s.kind] || s.kind}\n${fmtTime(s.ts)}${s.note ? `\n${s.note}` : ""}`;
    point.append(tip);
    root.append(point);
    if (i % step === 0 || i === samples.length - 1) {
      const last = i === samples.length - 1 && samples.length > 1;
      const label = svg("text", { class: "grid-label", x: x(i), y: height - bottom + 14, "text-anchor": last ? "end" : "middle" });
      label.textContent = s.stage;
      root.append(label);
    }
  });
  return el("div", { className: "chart" }, [el("div", { className: "metric-title", text: `${title(samples[0])} (${samples[0].unit})` }), root]);
}

function renderMetrics(metrics) {
  const groups = [...groupMetrics(metrics).values()];
  if (!groups.length) {
    replace("metric-cards", el("div", { className: "empty", text: "No performance metrics yet" }));
    replace("charts", []);
    return;
  }
  replace("metric-cards", groups.map(metricCard));
  replace("charts", groups.filter((g) => g.length > 1).map(metricChart));
}


// ---- Stage-vs-baseline comparison (graphical) ----
function stageOrder(metrics) {
  const order = [];
  for (const m of [...metrics].sort((a, b) => String(a.ts).localeCompare(String(b.ts)))) {
    if (!order.includes(m.stage)) order.push(m.stage);
  }
  return order;
}

function comparisonGroups(metrics) {
  // key: name + scenario + unit; keep the latest measured value per stage.
  const groups = new Map();
  for (const m of metrics) {
    if (typeof m.value !== "number" || m.kind !== "measured" || !m.stage || isControlStage(m.stage)) continue;
    if (/throughput/i.test(m.name)) continue; // redundant with latency
    const key = `${m.name}|${m.scenario || ""}|${m.unit}|${m.source || ""}`;
    if (!groups.has(key)) groups.set(key, { name: m.name, scenario: m.scenario || "", source: m.source || "", unit: m.unit, better: m.better || "lower", stages: new Map() });
    groups.get(key).stages.set(m.stage, m);
  }
  const globalOrder = stageOrder(metrics);
  const result = [];
  for (const g of groups.values()) {
    if (g.stages.size < 2) continue;
    const stages = [...g.stages.keys()].sort((a, b) => globalOrder.indexOf(a) - globalOrder.indexOf(b));
    const baseStage = g.stages.has("baseline") ? "baseline" : stages[0];
    const base = g.stages.get(baseStage).value;
    if (!base) continue;
    g.items = stages.map((s) => {
      const value = g.stages.get(s).value;
      const pct = ((value - base) / Math.abs(base)) * 100;
      const improve = g.better === "lower" ? -pct : pct;
      return { stage: s, value, pct, improve, isBase: s === baseStage };
    });
    g.baseStage = baseStage;
    result.push(g);
  }
  return result;
}

function improveColor(item) {
  if (item.isBase) return "#8b97ad";
  return item.improve >= 0 ? "#2fb170" : "#e0525a";
}

function overviewChart(groups) {
  const rowH = 26, left = 360, right = 70, top = 8, width = 900;
  const rows = groups.map((g) => ({ g, last: g.items[g.items.length - 1] })).filter((r) => !r.last.isBase);
  if (!rows.length) return null;
  const maxAbs = Math.max(5, ...rows.map((r) => Math.abs(r.last.improve)));
  const height = top * 2 + rows.length * rowH;
  const mid = left + (width - left - right) / 2;
  const scale = (width - left - right) / 2 / maxAbs;
  const root = svg("svg", { viewBox: `0 0 ${width} ${height}`, role: "img", class: "overview-svg" });
  root.append(svg("line", { class: "axis", x1: mid, y1: top, x2: mid, y2: height - top }));
  rows.forEach((r, i) => {
    const y = top + i * rowH;
    const label = svg("text", { class: "grid-label", x: left - 8, y: y + 16, "text-anchor": "end" });
    const text = `${r.g.name}${r.g.scenario ? " · " + r.g.scenario : ""}${r.g.source ? " · " + r.g.source : ""}`;
    label.textContent = text.length > 62 ? text.slice(0, 61) + "…" : text;
    root.append(label);
    const w = Math.abs(r.last.improve) * scale;
    const x = r.last.improve >= 0 ? mid : mid - w;
    root.append(svg("rect", { x, y: y + 4, width: Math.max(w, 1), height: rowH - 10, rx: 3, fill: improveColor(r.last) }));
    const val = svg("text", { class: "bar-label", x: r.last.improve >= 0 ? mid + w + 4 : mid - w - 4, y: y + 16, "text-anchor": r.last.improve >= 0 ? "start" : "end" });
    val.textContent = `${r.last.improve >= 0 ? "+" : ""}${r.last.improve.toFixed(1)}%`;
    root.append(val);
    const tip = svg("title");
    tip.textContent = `${text}\n${r.g.baseStage}: ${fmtNumber(r.g.items[0].value)} ${r.g.unit} -> ${r.last.stage}: ${fmtNumber(r.last.value)} ${r.g.unit}`;
    root.append(tip);
  });
  const head = el("div", { className: "metric-title", text: "Latest stage vs baseline (right = better, left = regression)" });
  return el("div", { className: "chart overview" }, [head, root]);
}

function groupedBarChart(g) {
  const n = g.items.length;
  const trend = n >= 3;
  const width = trend ? 1100 : 360, height = 200, left = 46, right = 12, top = 22, bottom = 34;
  const max = Math.max(...g.items.map((i) => i.value)) * 1.15;
  const slot = (width - left - right) / n;
  const bw = Math.min(54, slot * 0.6);
  const y = (v) => top + (1 - v / max) * (height - top - bottom);
  const root = svg("svg", { viewBox: `0 0 ${width} ${height}`, role: "img" });
  root.append(svg("line", { class: "axis", x1: left, y1: top, x2: left, y2: height - bottom }));
  root.append(svg("line", { class: "axis", x1: left, y1: height - bottom, x2: width - right, y2: height - bottom }));
  for (const frac of [0, 0.5, 1]) {
    const v = (max / 1.15) * frac;
    const t = svg("text", { class: "grid-label", x: left - 4, y: y(v) + 3, "text-anchor": "end" });
    t.textContent = fmtNumber(v);
    root.append(t);
  }
  if (trend) {
    root.append(svg("polyline", { class: "line", points: g.items.map((it, i) => `${left + slot * i + slot / 2},${y(it.value)}`).join(" ") }));
  }
  g.items.forEach((it, i) => {
    const cx = left + slot * i + slot / 2;
    root.append(svg("rect", { x: cx - bw / 2, y: y(it.value), width: bw, height: Math.max(1, height - bottom - y(it.value)), rx: 3, fill: improveColor(it) }));
    const v = svg("text", { class: "bar-label", x: cx, y: y(it.value) - 12, "text-anchor": "middle" });
    v.textContent = fmtNumber(it.value);
    root.append(v);
    if (!it.isBase) {
      const d = svg("text", { class: "bar-delta", x: cx, y: y(it.value) - 2, "text-anchor": "middle", fill: improveColor(it) });
      d.textContent = `${it.improve >= 0 ? "▲" : "▼"}${Math.abs(it.improve).toFixed(1)}%`;
      root.append(d);
    }
    const s = svg("text", { class: "grid-label", x: cx, y: height - bottom + 14, "text-anchor": "middle" });
    s.textContent = stageText(it.stage);
    root.append(s);
  });
  const t = `${g.name}${g.scenario ? " · " + g.scenario : ""}${g.source ? " · " + g.source : ""} (${g.unit}, ${g.better === "lower" ? "lower is better" : "higher is better"})`;
  return el("div", { className: trend ? "chart trend" : "chart" }, [el("div", { className: "metric-title", text: t + (trend ? " — multi-step optimization trend" : "") }), root]);
}

function renderComparison(metrics) {
  const groups = comparisonGroups(metrics);
  if (!groups.length) {
    replace("compare", el("div", { className: "empty", text: "No comparable stage data yet (needs measured values of the same metric in at least two stages)" }));
    return;
  }
  const overview = overviewChart(groups);
  const ordered = [...groups.filter((g) => g.items.length >= 3), ...groups.filter((g) => g.items.length < 3)];
  replace("compare", [overview, el("div", { className: "charts" }, ordered.map(groupedBarChart))].filter(Boolean));
}

function latestKernelLabel(kernels) {
  let best = "", bestTs = "";
  for (const [label, stages] of Object.entries(kernels)) {
    for (const stage of Object.values(stages)) {
      if (String(stage.updated_at) >= bestTs) { best = label; bestTs = String(stage.updated_at); }
    }
  }
  return best;
}

function kernelTable(stageName, stage) {
  const head = el("h3", { text: `${STAGE_LABELS[stageName]}${stage && stage.source ? ` · ${stage.source}` : ""}` });
  if (!stage || !stage.entries.length) return el("div", {}, [head, el("div", { className: "empty", text: "No data" })]);
  const maxShare = Math.max(...stage.entries.map((e) => e.share_pct), 1);
  const rows = stage.entries.map((e) => {
    const bar = el("div", { className: "share-bar" });
    // CSSOM assignment is allowed by the CSP; style attributes are not.
    bar.style.width = `${Math.max(4, (e.share_pct / maxShare) * 80)}px`;
    return el("tr", { className: e.share_pct > 10 ? "hot" : "" }, [
      el("td", { className: "num", text: String(e.rank) }),
      el("td", { className: "kname", text: e.name }),
      el("td", { className: "num", text: String(e.calls) }),
      el("td", { className: "num", text: fmtNumber(e.total_ms) }),
      el("td", { className: "num" }, el("div", { className: "share" }, [bar, el("span", { text: `${fmtNumber(e.share_pct)}%` })])),
      el("td", { className: "knote", text: e.note || (e.share_pct > 10 ? "to analyze" : "—") }),
    ]);
  });
  const table = el("table", {}, [
    el("thead", {}, el("tr", {}, ["#", "Kernel", "Calls", "Total (ms)", "Stage share", "Headroom (required above 10%)"].map((t) => el("th", { text: t })))),
    el("tbody", {}, rows),
  ]);
  return el("div", {}, [head, table, el("div", { className: "muted", text: `Updated ${fmtTime(stage.updated_at)}` })]);
}

function renderKernels(kernels) {
  const labels = Object.keys(kernels);
  const select = document.getElementById("kernel-label");
  if (!userPickedLabel || !labels.includes(selectedKernelLabel)) selectedKernelLabel = latestKernelLabel(kernels);
  select.replaceChildren(...labels.map((label) => {
    const option = el("option", { value: label, text: label });
    option.selected = label === selectedKernelLabel;
    return option;
  }));
  if (!labels.length) {
    replace("kernels", el("div", { className: "empty", text: "No kernel profiling data yet" }));
    return;
  }
  const stages = kernels[selectedKernelLabel] || {};
  replace("kernels", Object.keys(STAGE_LABELS).map((name) => kernelTable(name, stages[name])));
}

function renderEvents(events) {
  const items = [...events].reverse().slice(0, 200).map((e) => el("li", {}, [
    el("span", { className: "ts", text: fmtTime(e.ts) }),
    el("span", { className: e.level, text: e.message }),
  ]));
  replace("events", items.length ? items : el("li", { className: "empty", text: "No events yet" }));
}

function setConnection(ok, message) {
  const node = document.getElementById("conn");
  node.className = `conn ${ok ? "live" : "down"}`;
  node.textContent = message;
}

let lastData = null;

function render(data) {
  const { state, metrics } = data;
  const usage = data.usage || [];
  const tokens = aggregateTokens(usage);
  renderHeader(state);
  renderProgress(state, tokens.totals);
  renderFinal(state);
  renderAgents(state, tokens.byAgent);
  renderTokens(state, usage, tokens);
  renderComparison(metrics || []);
  renderKernels(state.kernels || {});
  renderEvents(state.events || []);
}


// ---- Final report (minimal safe markdown renderer; DOM only, no innerHTML) ----
function inlineMd(text) {
  const nodes = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`)/g;
  let last = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > last) nodes.push(document.createTextNode(text.slice(last, m.index)));
    const tok = m[0];
    nodes.push(tok.startsWith("**") ? el("b", { text: tok.slice(2, -2) }) : el("code", { text: tok.slice(1, -1) }));
    last = m.index + tok.length;
  }
  if (last < text.length) nodes.push(document.createTextNode(text.slice(last)));
  return nodes;
}

function renderMarkdown(md) {
  const root = el("div", { className: "md" });
  const lines = md.split("\n");
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    let m;
    if (!line.trim()) { i++; continue; }
    if ((m = line.match(/^(#{1,4})\s+(.*)$/))) {
      root.append(el("h" + Math.min(m[1].length + 2, 6), {}, inlineMd(m[2])));
      i++;
    } else if (line.startsWith("|")) {
      const rows = [];
      while (i < lines.length && lines[i].startsWith("|")) { rows.push(lines[i]); i++; }
      const cells = (r) => r.replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
      const head = cells(rows[0]);
      const body = rows.slice(2).map(cells);
      root.append(el("table", {}, [
        el("thead", {}, el("tr", {}, head.map((c) => el("th", {}, inlineMd(c))))),
        el("tbody", {}, body.map((r) => el("tr", {}, r.map((c) => el("td", {}, inlineMd(c)))))),
      ]));
    } else if (/^\s*[-*]\s+/.test(line)) {
      const items = [];
      while (i < lines.length && /^\s*[-*]\s+/.test(lines[i])) { items.push(lines[i].replace(/^\s*[-*]\s+/, "")); i++; }
      root.append(el("ul", {}, items.map((t) => el("li", {}, inlineMd(t)))));
    } else {
      const para = [];
      while (i < lines.length && lines[i].trim() && !/^(#{1,4}\s|\||\s*[-*]\s)/.test(lines[i])) { para.push(lines[i]); i++; }
      root.append(el("p", {}, inlineMd(para.join(" "))));
    }
  }
  return root;
}

let reportSignature = "";
async function loadReports() {
  try {
    const response = await fetch("/api/report", { cache: "no-store" });
    const data = await response.json();
    const signature = JSON.stringify((data.reports || []).map((r) => [r.name, r.markdown.length]));
    if (signature === reportSignature) return;
    reportSignature = signature;
    const reports = data.reports || [];
    replace("reports", reports.length
      ? reports.map((r) => el("details", r.name === "design-summary.md" ? { open: "" } : {}, [el("summary", { text: r.name }), renderMarkdown(r.markdown)]))
      : el("div", { className: "empty", text: "No final report yet (report/design-summary.md, report/workflow-report.md)" }));
  } catch (error) { /* retried on next poll */ }
}

async function poll() {
  try {
    const response = await fetch("/api/state", { cache: "no-store" });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || response.statusText);
    refreshMs = data.refresh_ms || refreshMs;
    if (data.server_time) clockSkewMs = new Date(data.server_time) - Date.now();
    lastData = data;
    render(data);
    loadReports();
    setConnection(true, "Live");
  } catch (error) {
    setConnection(false, `Disconnected: ${error.message}`);
  } finally {
    setTimeout(poll, refreshMs);
  }
}

document.getElementById("kernel-label").addEventListener("change", (event) => {
  selectedKernelLabel = event.target.value;
  userPickedLabel = true;
  if (lastData) renderKernels(lastData.state.kernels || {});
});

poll();

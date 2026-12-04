/* 变奏鸣钟编排工具 —— 原生 JS 前端（无框架、无构建） */
"use strict";

/* ================= 工具 ================= */
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

const BELL_HUES = [42, 18, 350, 152, 198, 268, 96, 214, 322, 24];
const bellHue = (k) => BELL_HUES[(k - 1) % BELL_HUES.length];
const CALL_LABEL = { bob: "Bob", single: "Single", plain: "平原" };

async function api(path, payload) {
  const opts = payload === undefined
    ? { method: "GET" }
    : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) };
  const resp = await fetch(path, opts);
  let data = null;
  try { data = await resp.json(); } catch (_) { /* 非 JSON */ }
  if (!resp.ok || (data && data.ok === false)) {
    throw new Error((data && data.error) || `HTTP ${resp.status}`);
  }
  return data;
}

function setHealth(ok, text) {
  const badge = $("#healthBadge");
  badge.classList.toggle("ok", !!ok);
  badge.classList.toggle("err", ok === false);
  $("#healthText").textContent = text || (ok ? "后端已连接" : "后端未连接");
}

/* ================= 状态 ================= */
const state = {
  bells: 5,
  methods: [],
  method: null,
  methodId: "plain-bob-doubles",
  rowsCount: 36,
  calls: [{ pos: 11, type: "bob" }, { pos: 23, type: "bob" }],
  forbidden: new Set(),
  adjPairs: new Set(),
  minGap: 1,
  endCall: "",
  endRowPreset: "",
  composition: null,   // /api/verify 响应
  searchResult: null,
  verifySeq: 0,
};

/* ================= 音频：多泛音合成钟 ================= */
const audio = { ctx: null, master: null };
const BELL_PARTIALS = [
  { ratio: 0.5, gain: 0.20, decay: 2.8 },
  { ratio: 1.0, gain: 1.00, decay: 2.2 },
  { ratio: 1.19, gain: 0.30, decay: 1.5 },  // tierce 小三度泛音
  { ratio: 1.5, gain: 0.36, decay: 1.7 },  // quint
  { ratio: 2.0, gain: 0.22, decay: 1.2 },    // nominal
  { ratio: 2.76, gain: 0.07, decay: 0.7 },
];
// 1 号高音钟起，沿 C 大调音阶下行（半音偏移）
const DESC_SEMITONES = [0, -1, -3, -5, -7, -8, -10, -12, -13, -15];

function ensureAudio() {
  if (!audio.ctx) {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return null;
    audio.ctx = new AC();
    audio.master = audio.ctx.createGain();
    audio.master.gain.value = 0.85;
    audio.master.connect(audio.ctx.destination);
  }
  if (audio.ctx.state === "suspended") audio.ctx.resume().catch(() => {});
  return audio.ctx;
}

function bellFrequency(bellId) {
  const midi = 72 + (DESC_SEMITONES[bellId - 1] ?? -15); // C6 起
  return 440 * Math.pow(2, (midi - 69) / 12);
}

function playBell(bellId, delaySec = 0, volume = 1) {
  const ctx = ensureAudio();
  if (!ctx) return;
  const t0 = ctx.currentTime + delaySec;
  const f = bellFrequency(bellId);
  for (const p of BELL_PARTIALS) {
    const osc = ctx.createOscillator();
    const g = ctx.createGain();
    osc.type = "sine";
    osc.frequency.value = f * p.ratio;
    const peak = p.gain * volume * 0.26;
    g.gain.setValueAtTime(0.0001, t0);
    g.gain.exponentialRampToValueAtTime(Math.max(peak, 0.0002), t0 + 0.006);
    g.gain.exponentialRampToValueAtTime(0.0001, t0 + p.decay);
    osc.connect(g);
    g.connect(audio.master);
    osc.start(t0);
    osc.stop(t0 + p.decay + 0.05);
  }
}

/* 序列播放器（按行调度） */
const player = { timers: [], playing: false, row: 0, source: null };

function clearRowHighlight() {
  $$("#rowsBody tr.row.playing-row").forEach((tr) => tr.classList.remove("playing-row"));
}
function highlightRow(i) {
  clearRowHighlight();
  const tr = $(`#rowsBody tr.row[data-idx="${i}"]`);
  if (tr) {
    tr.classList.add("playing-row");
    tr.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }
}
function stopPlayback(reset = true) {
  player.playing = false;
  player.timers.forEach((t) => clearTimeout(t));
  player.timers = [];
  clearRowHighlight();
  $("#playBtn").textContent = "▶ 播放";
  if (reset) player.row = 0;
}
function scheduleRow(i) {
  if (!player.playing) return;
  const rows = player.source;
  if (!rows || i >= rows.length) {
    if ($("#loopCheck").checked && rows && rows.length) {
      scheduleRow(0);
      return;
    }
    stopPlayback(true);
    return;
  }
  player.row = i;
  highlightRow(i);
  const strikeMs = +$("#tempoRange").value;
  const strike = strikeMs / 1000;
  const row = rows[i];
  for (let j = 0; j < row.length; j++) playBell(row[j], j * strike, 0.95);
  const rowDurMs = (row.length * strike + strike * 0.9) * 1000;
  const t = setTimeout(() => {
    player.timers = player.timers.filter((x) => x !== t);
    scheduleRow(i + 1);
  }, rowDurMs);
  player.timers.push(t);
}
function playSequence(rows, startRow = 0) {
  ensureAudio();
  stopPlayback(true);
  player.source = rows;
  player.row = startRow;
  player.playing = true;
  $("#playBtn").textContent = "⏸ 暂停";
  scheduleRow(startRow);
}
function auditionRow(i) {
  const comp = state.composition;
  if (!comp) return;
  stopPlayback(true);
  ensureAudio();
  const row = comp.rows[i];
  const strike = +$("#tempoRange").value / 1000;
  // 只调度这一行的钟，不启动整段序列链
  row.forEach((bell, j) => playBell(bell, j * strike, 0.95));
  highlightRow(i);
  const dur = (row.length * strike + 0.5) * 1000;
  const t = setTimeout(() => clearRowHighlight(), dur);
  player.timers.push(t);
}

/* ================= 渲染：方法区 ================= */
function renderBellsOptions() {
  const sel = $("#bellsSelect");
  if (sel.options.length === 0) {
    for (let n = 3; n <= 10; n++) {
      const opt = document.createElement("option");
      opt.value = String(n);
      opt.textContent = `${n} 钟${n === 5 ? "（Doubles）" : n === 6 ? "（Minor）" : n === 7 ? "（Triples）" : n === 8 ? "（Major）" : ""}`;
      sel.appendChild(opt);
    }
  }
  sel.value = String(state.bells);
}

function renderMethodOptions() {
  const sel = $("#methodSelect");
  sel.innerHTML = "";
  for (const m of state.methods) {
    const opt = document.createElement("option");
    opt.value = m.id;
    opt.textContent = `${m.name}${m.plain_period ? `（平原周期 ${m.plain_period} 步）` : ""}`;
    sel.appendChild(opt);
  }
  if (!state.methods.some((m) => m.id === state.methodId)) {
    const preferred = state.methods.find((m) => m.id !== "plain-hunt") || state.methods[0];
    state.methodId = preferred ? preferred.id : "plain-hunt";
  }
  sel.value = state.methodId;
  state.method = state.methods.find((m) => m.id === state.methodId) || null;
  renderMethodMeta();
}

function renderMethodMeta() {
  const m = state.method;
  if (!m) return;
  $("#methodMeta").innerHTML =
    `<span class="family-tag">${m.family}</span>` +
    `Lead 长度 <b>${m.lead_length}</b> 变化 ｜ 平原真周期 <b>${m.plain_period ?? "—"}</b> 步` +
    `<div style="margin-top:6px">${m.description}</div>`;
  $("#methodTokens").innerHTML = m.tokens
    .map((t) => `<span class="tok" title="place notation ${t}">${t}</span>`).join("");
  $("#callTokens").innerHTML = Object.entries(m.call_tokens)
    .map(([k, t]) => `<span class="tok call-${k}" title="${CALL_LABEL[k]} 替换记号">${k}: ${t}</span>`)
    .join("");
  renderCallPosOptions();
  renderForbidRuler();
  renderLegend();
}

function renderLegend() {
  const n = state.bells;
  $("#bellLegend").innerHTML = Array.from({ length: n }, (_, i) => {
    const k = i + 1;
    return `<span class="bell-chip ${k === 1 ? "lead-bell" : ""}" style="--hue:${bellHue(k)}" title="${k} 号钟${k === 1 ? "（领奏高音钟）" : ""}">${k}</span>`;
  }).join("");
}

/* ================= 渲染：叫法编辑 ================= */
function stepCount() { return Math.max(0, state.rowsCount - 1); }

function renderCallPosOptions() {
  const sel = $("#callPosSelect");
  const prev = sel.value;
  const S = stepCount();
  const L = state.method ? state.method.lead_length : 12;
  let html = "";
  for (let p = 0; p < S; p++) {
    const isLead = (p + 1) % L === 0;
    html += `<option value="${p}">第 ${p + 1} 步 · 行${p + 1}→行${p + 2}${isLead ? "　★lead末端" : ""}</option>`;
  }
  sel.innerHTML = html || `<option value="0">（行数不足）</option>`;
  if (prev && [...sel.options].some((o) => o.value === prev)) sel.value = prev;
}

function renderCallList() {
  const box = $("#callList");
  if (state.calls.length === 0) {
    box.innerHTML = `<div class="call-empty">尚未插入叫法 —— 选择步位与 Bob/Single 后点击“插入”。</div>`;
    return;
  }
  const sorted = [...state.calls].sort((a, b) => a.pos - b.pos);
  box.innerHTML = sorted.map((c) => `
    <div class="call-item">
      <span class="call-badge ${c.type}">${CALL_LABEL[c.type]}</span>
      <span class="call-pos">第 ${c.pos + 1} 步（行 ${c.pos + 1} → 行 ${c.pos + 2}）</span>
      <button class="btn small" type="button" data-del-call="${c.pos}" title="删除该叫法">删除</button>
    </div>`).join("");
}

function renderForbidRuler() {
  const box = $("#forbidRuler");
  const S = stepCount();
  const L = state.method ? state.method.lead_length : 12;
  // 清理越界禁叫位
  for (const p of [...state.forbidden]) if (p >= S) state.forbidden.delete(p);
  box.innerHTML = Array.from({ length: S }, (_, p) => {
    const lead = (p + 1) % L === 0;
    const on = state.forbidden.has(p) ? " on" : "";
    return `<button type="button" class="forbid-chip${lead ? " lead" : ""}${on}" data-forbid="${p}"
      title="第 ${p + 1} 步${lead ? "（lead 末端）" : ""}：点击切换禁叫">${p + 1}</button>`;
  }).join("");
}

function syncAdjMatrix() {
  $$("#adjMatrix input[type=checkbox]").forEach((cb) => {
    cb.checked = state.adjPairs.has(cb.dataset.pair);
  });
}

/* ================= 渲染：行表与证明 ================= */
function renderRows(data) {
  const body = $("#rowsBody");
  const proof = data.proof;
  const dupIdx = new Set();
  for (const g of proof.duplicate_groups) for (const idx of g.step_indices) dupIdx.add(idx);

  const callsAt = new Map();
  for (const c of data.calls) {
    if (!callsAt.has(c.pos)) callsAt.set(c.pos, []);
    callsAt.get(c.pos).push(c.type);
  }

  let html = "";
  data.rows.forEach((row, i) => {
    const classes = ["row"];
    if (dupIdx.has(i)) classes.push("dup");
    const endpoint = i === 0 ? '<span class="endpoint-tag">起始</span>'
      : (i === data.rows.length - 1 && proof.closed ? '<span class="endpoint-tag">回到起始</span>' : "");
    const chips = row.map((bell) =>
      `<button type="button" class="bell-chip ${bell === 1 ? "lead-bell" : ""}" ` +
      `style="--hue:${bellHue(bell)}" data-bell="${bell}" title="${bell} 号钟，点击试听">${bell}</button>`
    ).join("");
    html += `<tr class="${classes.join(" ")}" data-idx="${i}">
      <td class="col-line"><div class="row-line">${i + 1}${endpoint}</div></td>
      <td><div class="row-chips">${chips}</div></td>
    </tr>`;
    const types = callsAt.get(i);
    if (types) {
      const badges = types.map((t) =>
        `<span class="call-badge ${t}">${CALL_LABEL[t]} 叫法</span>`).join("");
      html += `<tr class="call-sep" data-call-sep="${i}"><td colspan="2">
        <div class="call-sep-inner">第 ${i + 1} 步 · ${badges}
        <button class="btn small" type="button" data-del-call="${i}">移除</button></div></td></tr>`;
    }
  });
  body.innerHTML = html;
}

function renderProof(proof) {
  const banner = $("#proofBanner");
  banner.hidden = false;
  const badge = $("#verdictBadge");
  banner.classList.remove("verdict-true-closed", "verdict-true-open", "verdict-false");
  if (proof.is_true && proof.closed) {
    banner.classList.add("verdict-true-closed");
    badge.className = "verdict ok";
    badge.textContent = "✓ 证明通过：真且闭合";
  } else if (proof.is_true) {
    banner.classList.add("verdict-true-open");
    badge.className = "verdict warn";
    badge.textContent = "○ 编排为真 · 尚未闭合";
  } else {
    banner.classList.add("verdict-false");
    badge.className = "verdict bad";
    badge.textContent = "✗ 证明未通过";
  }
  $("#proofSummary").textContent = proof.summary;
  $("#checkList").innerHTML = proof.checks.map((c) => `
    <li class="${c.passed ? "pass" : "fail"}">
      <span class="mark">${c.passed ? "✓" : "✗"}</span>
      <span><b>${c.name}</b><br><span style="color:var(--muted)">${c.detail}</span></span>
    </li>`).join("");
  $("#certText").textContent = proof.certificate;
}

/* ================= 后端交互 ================= */
let verifyTimer = null;
function scheduleVerify() {
  clearTimeout(verifyTimer);
  verifyTimer = setTimeout(refreshComposition, 120);
}

async function refreshComposition() {
  const seq = ++state.verifySeq;
  const payload = {
    bells: state.bells,
    method: state.methodId,
    rows_count: state.rowsCount,
    calls: state.calls,
  };
  try {
    const data = await api("/api/verify", payload);
    if (seq !== state.verifySeq) return; // 已有更新的请求
    state.composition = data;
    renderRows(data);
    renderProof(data.proof);
    setHealth(true);
  } catch (err) {
    if (seq !== state.verifySeq) return;
    setHealth(false, "验证失败");
    $("#rowsBody").innerHTML =
      `<tr><td colspan="2" class="loading-cell">编排加载失败：${escapeHtml(err.message)}<br>请确认后端服务已启动（python3 server.py）。</td></tr>`;
  }
}

async function loadMethodsForBells() {
  const data = await api(`/api/methods?bells=${state.bells}`);
  state.methods = data.methods;
  renderMethodOptions();
}

/* ================= 搜索 ================= */
function currentEndingRow() {
  const preset = state.endRowPreset;
  const n = state.bells;
  if (!preset || preset === "") return null;
  if (preset === "custom") {
    const raw = $("#customEndRow").value.trim();
    if (!raw) return null;
    const arr = raw.split(/[\s,，、]+/).filter(Boolean).map((x) => parseInt(x, 10));
    if (arr.length === n && arr.every((v) => Number.isInteger(v) && v >= 1 && v <= n)
        && new Set(arr).size === n) {
      return arr;
    }
    return "__INVALID__";
  }
  if (preset === "reverse") return Array.from({ length: n }, (_, i) => n - i);
  if (preset === "queens") {
    const odds = Array.from({ length: n }, (_, i) => 2 * i + 1).filter((v) => v <= n);
    const evens = Array.from({ length: n }, (_, i) => 2 * i + 2).filter((v) => v <= n);
    return [...odds, ...evens];
  }
  if (preset === "tittums") {
    const out = [];
    let lo = 1, hi = n;
    while (lo <= hi) { out.push(lo++); if (lo <= hi) out.push(hi--); }
    return out;
  }
  return null;
}

function candidateCallsHtml(c) {
  if (!c.calls || c.calls.length === 0) {
    return `<span class="cand-meta">全部使用平原调度（无叫法）</span>`;
  }
  return c.calls.map((cc) =>
    `<span class="call-badge ${cc.type}">${CALL_LABEL[cc.type]} @ 第${cc.pos + 1}步</span>`).join("");
}

function candidateRowLinesHtml(c) {
  return `<details class="cand-rows-details"><summary>查看逐行（${c.row_count} 行）</summary>
    <div class="cand-rows">${c.rows.map((r) => `<span class="cand-rowline">${r.join("")}</span>`).join("")}</div></details>`;
}

function renderSearchResult(res) {
  state.searchResult = res;
  $("#searchCard").hidden = false;
  $("#searchNote").textContent = res.note;
  const sol = $("#solutionList");
  if (res.solutions.length) {
    sol.innerHTML = res.solutions.map((c, i) => `
      <div class="candidate is-solution">
        <div class="cand-head">
          <span class="cand-title">解 #${i + 1} · 真且闭合</span>
          <span class="cand-meta">${c.row_count} 行 / ${c.steps} 步 ｜ 评分 ${c.cost}</span>
          <span class="verdict ok" style="font-size:12px;padding:3px 10px">证明 ${c.proof.certificate_short}</span>
          <span class="cand-actions">
            <button class="btn primary small" type="button" data-load-sol="${i}">载入编辑器</button>
            <button class="btn small" type="button" data-audition-sol="${i}">▶ 试听</button>
          </span>
        </div>
        <div class="cand-calls">${candidateCallsHtml(c)}</div>
        ${candidateRowLinesHtml(c)}
      </div>`).join("");
  } else {
    sol.innerHTML = `<div class="candidate"><div class="cand-head"><span class="cand-title">没有找到完全满足约束的组合</span></div></div>`;
  }
  const closeWrap = $("#closestWrap");
  if (res.closest.length) {
    closeWrap.hidden = false;
    $("#closestList").innerHTML = res.closest.map((c, i) => `
      <div class="candidate is-close">
        <div class="cand-head">
          <span class="cand-title">最近候选 #${i + 1}</span>
          <span class="cand-meta">${c.row_count} 行 / ${c.steps} 步 ｜ 代价 ${c.cost}</span>
          <span class="cand-actions">
            <button class="btn primary small" type="button" data-load-close="${i}">载入编辑器</button>
            <button class="btn small" type="button" data-audition-close="${i}">▶ 试听</button>
          </span>
        </div>
        <div class="cand-calls">${candidateCallsHtml(c)}</div>
        <ul class="cand-defects">${c.defects.map((d) => `<li>${escapeHtml(d)}</li>`).join("")}</ul>
        ${candidateRowLinesHtml(c)}
      </div>`).join("");
  } else {
    closeWrap.hidden = true;
  }
  $("#searchCard").scrollIntoView({ behavior: "smooth", block: "start" });
}

async function runSearch() {
  const status = $("#searchStatus");
  const btn = $("#searchBtn");
  const endingRow = currentEndingRow();
  if (endingRow === "__INVALID__") {
    status.className = "search-status";
    status.textContent = "⚠ 自定义结尾钟序不是 1..n 的合法排列，请检查。";
    $("#customEndRow").focus();
    return;
  }
  const payload = {
    bells: state.bells,
    method: state.methodId,
    rows_min: +$("#rangeMinInput").value || 12,
    rows_max: +$("#rangeMaxInput").value || 60,
    target_rows: $("#targetRowsInput").value ? +$("#targetRowsInput").value : null,
    fixed_calls: $("#keepCallsCheck").checked ? state.calls : [],
    forbidden_positions: [...state.forbidden],
    forbidden_adjacent_pairs: [...state.adjPairs].map((p) => p.split("-")),
    min_call_gap: state.minGap,
    ending_call: state.endCall || null,
    ending_row: endingRow,
    max_solutions: 10,
    max_candidates: 8,
  };
  btn.disabled = true;
  status.className = "search-status busy";
  status.textContent = "正在回溯搜索并逐行做真值剪枝…";
  try {
    const res = await api("/api/search", payload);
    renderSearchResult(res);
    setHealth(true);
    status.className = "search-status";
    status.textContent = res.note;
  } catch (err) {
    status.className = "search-status";
    status.innerHTML = `搜索失败：${escapeHtml(err.message)}`;
    setHealth(false, "搜索失败");
  } finally {
    btn.disabled = false;
  }
}

function loadCandidate(c, autoplay) {
  stopPlayback(true);
  state.rowsCount = c.row_count;
  $("#rowsCountInput").value = c.row_count;
  state.calls = (c.calls || []).map((cc) => ({ pos: cc.pos, type: cc.type }));
  renderCallPosOptions();
  renderCallList();
  renderForbidRuler();
  refreshComposition().then(() => {
    const tableCard = $("#rowsTable").closest(".table-card");
    tableCard.scrollIntoView({ behavior: "smooth", block: "start" });
    if (autoplay && state.composition) playSequence(state.composition.rows, 0);
  });
}

/* ================= 杂项 ================= */
function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (ch) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));
}

/* ================= 事件绑定 ================= */
function bindEvents() {
  $("#bellsSelect").addEventListener("change", async (e) => {
    state.bells = +e.target.value;
    state.calls = [];
    state.forbidden.clear();
    await loadMethodsForBells();
    // 切换钟数/方法后展示该方法的完整平原真周期
    const m = state.method;
    state.rowsCount = (m && m.plain_period) ? m.plain_period + 1 : (m ? m.lead_length + 1 : 13);
    $("#rowsCountInput").value = state.rowsCount;
    $("#rangeMinInput").value = 12;
    $("#rangeMaxInput").value = Math.min(96, ((m && m.plain_period) || 36) + 24);
    renderCallList();
    renderCallPosOptions();
    renderForbidRuler();
    refreshComposition();
  });

  $("#methodSelect").addEventListener("change", (e) => {
    state.methodId = e.target.value;
    state.method = state.methods.find((m) => m.id === state.methodId) || null;
    state.calls = [];
    state.forbidden.clear();
    renderMethodMeta();
    renderCallList();
    const m = state.method;
    state.rowsCount = (m && m.plain_period) ? m.plain_period + 1 : (m ? m.lead_length + 1 : 13);
    $("#rowsCountInput").value = state.rowsCount;
    $("#rangeMinInput").value = 12;
    $("#rangeMaxInput").value = Math.min(96, ((m && m.plain_period) || 36) + 24);
    refreshComposition();
  });

  $("#rowsCountInput").addEventListener("input", (e) => {
    let v = parseInt(e.target.value, 10);
    if (Number.isNaN(v)) return;
    v = Math.max(2, Math.min(401, v));
    state.rowsCount = v;
    const S = stepCount();
    state.calls = state.calls.filter((c) => c.pos < S);
    renderCallPosOptions();
    renderCallList();
    renderForbidRuler();
    scheduleVerify();
  });

  $("#addCallBtn").addEventListener("click", () => {
    const pos = +$("#callPosSelect").value;
    const type = $("#callTypeSelect").value;
    if (Number.isNaN(pos) || pos < 0) return;
    const existing = state.calls.find((c) => c.pos === pos);
    if (existing) existing.type = type;
    else state.calls.push({ pos, type });
    state.calls.sort((a, b) => a.pos - b.pos);
    renderCallList();
    scheduleVerify();
  });

  // 行表事件委托：删除叫法 / 试听行 / 单听钟
  $("#rowsBody").addEventListener("click", (e) => {
    const delBtn = e.target.closest("[data-del-call]");
    if (delBtn) {
      e.stopPropagation();
      const pos = +delBtn.dataset.delCall;
      state.calls = state.calls.filter((c) => c.pos !== pos);
      renderCallList();
      scheduleVerify();
      return;
    }
    const chip = e.target.closest(".bell-chip");
    if (chip) {
      e.stopPropagation();
      playBell(+chip.dataset.bell);
      return;
    }
    const rowTr = e.target.closest("tr.row");
    if (rowTr) auditionRow(+rowTr.dataset.idx);
  });

  // 叫法列表里的删除按钮
  $("#callList").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-del-call]");
    if (!btn) return;
    const pos = +btn.dataset.delCall;
    state.calls = state.calls.filter((c) => c.pos !== pos);
    renderCallList();
    scheduleVerify();
  });

  // 禁叫标尺
  $("#forbidRuler").addEventListener("click", (e) => {
    const chip = e.target.closest("[data-forbid]");
    if (!chip) return;
    const p = +chip.dataset.forbid;
    if (state.forbidden.has(p)) state.forbidden.delete(p);
    else state.forbidden.add(p);
    chip.classList.toggle("on", state.forbidden.has(p));
  });
  $$("[data-ruler]").forEach((btn) => btn.addEventListener("click", () => {
    if (btn.dataset.ruler === "none") {
      state.forbidden.clear();
    } else {
      const L = state.method ? state.method.lead_length : 12;
      const S = stepCount();
      state.forbidden.clear();
      for (let p = 0; p < S; p++) if ((p + 1) % L === 0) state.forbidden.add(p);
    }
    renderForbidRuler();
  }));

  // 相邻叫法矩阵
  $("#adjMatrix").addEventListener("change", () => {
    state.adjPairs.clear();
    $$("#adjMatrix input[type=checkbox]:checked").forEach((cb) => state.adjPairs.add(cb.dataset.pair));
  });
  $("#adjPresetSame").addEventListener("click", () => {
    state.adjPairs = new Set(["bob-bob", "single-single"]);
    syncAdjMatrix();
  });
  $("#adjClear").addEventListener("click", () => {
    state.adjPairs.clear();
    syncAdjMatrix();
  });
  $("#minGapInput").addEventListener("input", (e) => {
    state.minGap = Math.max(1, parseInt(e.target.value, 10) || 1);
  });

  // 结尾偏好
  $("#endCallSelect").addEventListener("change", (e) => { state.endCall = e.target.value; });
  $("#endRowPreset").addEventListener("change", (e) => {
    state.endRowPreset = e.target.value;
    $("#customEndRowWrap").hidden = e.target.value !== "custom";
  });

  // 搜索
  $("#searchBtn").addEventListener("click", runSearch);
  $("#searchCard").addEventListener("click", (e) => {
    const loadSol = e.target.closest("[data-load-sol]");
    const audSol = e.target.closest("[data-audition-sol]");
    const loadClose = e.target.closest("[data-load-close]");
    const audClose = e.target.closest("[data-audition-close]");
    const res = state.searchResult;
    if (!res) return;
    if (loadSol) loadCandidate(res.solutions[+loadSol.dataset.loadSol], false);
    if (audSol) loadCandidate(res.solutions[+audSol.dataset.auditionSol], true);
    if (loadClose) loadCandidate(res.closest[+loadClose.dataset.loadClose], false);
    if (audClose) loadCandidate(res.closest[+audClose.dataset.auditionClose], true);
  });

  // 验证 / 试听
  $("#verifyBtn").addEventListener("click", refreshComposition);
  $("#playBtn").addEventListener("click", () => {
    if (player.playing) { stopPlayback(false); }
    else {
      if (!state.composition) { refreshComposition().then(() => playSequence(state.composition.rows, player.row || 0)); return; }
      playSequence(state.composition.rows, player.row || 0);
    }
  });
  $("#stopBtn").addEventListener("click", () => stopPlayback(true));
  $("#tempoRange").addEventListener("input", (e) => { $("#tempoOut").textContent = e.target.value; });

  // 键盘：空格播放/暂停（避免在输入框触发）
  document.addEventListener("keydown", (e) => {
    if (e.code === "Space" && !/INPUT|SELECT|TEXTAREA|BUTTON/.test(document.activeElement.tagName)) {
      e.preventDefault();
      $("#playBtn").click();
    }
  });
}

/* ================= 启动 ================= */
async function init() {
  bindEvents();
  renderBellsOptions();
  $("#tempoOut").textContent = $("#tempoRange").value;
  try {
    const health = await api("/api/health");
    setHealth(true, health.service ? "后端已连接" : "后端已连接");
  } catch (_) {
    setHealth(false, "后端未连接");
  }
  try {
    await loadMethodsForBells();
    // 初始演示：Plain Bob Doubles 的一个已验证闭合叫法组合（36 行 = 35 步）
    state.methodId = "plain-bob-doubles";
    $("#methodSelect").value = state.methodId;
    state.method = state.methods.find((m) => m.id === state.methodId) || state.methods[0];
    state.rowsCount = 36;
    $("#rowsCountInput").value = 36;
    $("#rangeMinInput").value = 12;
    $("#rangeMaxInput").value = 60;
    renderMethodMeta();
    renderCallList();
    await refreshComposition();
  } catch (err) {
    setHealth(false, "方法加载失败");
    $("#rowsBody").innerHTML =
      `<tr><td colspan="2" class="loading-cell">无法加载方法表：${escapeHtml(err.message)}</td></tr>`;
  }
}

document.addEventListener("DOMContentLoaded", init);

/* 变奏鸣钟编排工具前端 —— 原生 JS, 无框架、无依赖 */
"use strict";

const state = {
  methods: [],
  method: null,
  calls: [],
  composition: null,
  musicPresets: {},
  selectedMusic: new Set(),
  playing: false,
  playTimers: [],
};

const $ = (id) => document.getElementById(id);

async function api(path, body) {
  const opts = body
    ? { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body) }
    : {};
  const resp = await fetch(path, opts);
  const data = await resp.json();
  if (!resp.ok) throw new Error(data.error || `请求失败 ${resp.status}`);
  return data;
}

/* ---------- 初始化 ---------- */
async function init() {
  const data = await api("/api/methods");
  state.methods = data.methods;
  const sel = $("method-select");
  sel.innerHTML = state.methods
    .map((m) => `<option value="${m.key}">${m.name} (${m.stage} 铃)</option>`)
    .join("");
  sel.addEventListener("change", onMethodChange);
  await onMethodChange();
  bindEvents();
}

async function onMethodChange() {
  const key = $("method-select").value;
  state.method = state.methods.find((m) => m.key === key);
  state.calls = [];
  $("conductor-bell").max = state.method.stage;
  if (Number($("conductor-bell").value) > state.method.stage) {
    $("conductor-bell").value = state.method.stage;
  }
  $("method-meta").textContent =
    `每 lead ${state.method.lead_length} changes · plain course ` +
    `${state.method.plain_course_leads} lead / ${state.method.plain_course_changes} changes`;
  await loadMusicPresets();
  await refreshComposition();
}

async function loadMusicPresets() {
  const data = await api(`/api/music?stage=${state.method.stage}`);
  state.musicPresets = data.presets;
  state.selectedMusic = new Set(Object.values(state.musicPresets));
  $("music-presets").innerHTML = Object.entries(state.musicPresets)
    .map(([name, pat]) =>
      `<label><input type="checkbox" class="music-cb" value="${pat}" checked>
        ${name} <code>${pat}</code></label>`).join("");
  document.querySelectorAll(".music-cb").forEach((cb) => {
    cb.addEventListener("change", () => {
      cb.checked ? state.selectedMusic.add(cb.value)
                 : state.selectedMusic.delete(cb.value);
    });
  });
}

function bindEvents() {
  document.querySelectorAll(".call-btn").forEach((btn) =>
    btn.addEventListener("click", () => {
      if (state.calls.length >= 200) return;
      state.calls.push(btn.dataset.call);
      refreshComposition();
    }));
  $("undo-call").addEventListener("click", () => { state.calls.pop(); refreshComposition(); });
  $("clear-calls").addEventListener("click", () => { state.calls = []; refreshComposition(); });
  $("plain-course").addEventListener("click", () => {
    state.calls = Array(state.method.plain_course_leads).fill("P");
    refreshComposition();
  });
  $("run-search").addEventListener("click", runSearch);
  $("play-all").addEventListener("click", playComposition);
  $("stop-play").addEventListener("click", stopPlayback);
  $("tempo").addEventListener("input", (e) =>
    ($("tempo-val").textContent = `${e.target.value}ms/行`));
}

/* ---------- 编排展开与渲染 ---------- */
async function refreshComposition() {
  renderCallStrip();
  if (state.calls.length === 0) {
    state.composition = null;
    $("proof-box").className = "proof-box";
    $("proof-status").textContent = "尚未生成";
    $("proof-status").className = "proof-status";
    $("proof-detail").textContent = "点击上方叫法按钮开始编排";
    $("rows-meta").textContent = "";
    $("rows-scroll").innerHTML = "";
    return;
  }
  try {
    const data = await api("/api/compose", {
      method: state.method.key, calls: state.calls,
    });
    state.composition = data;
    renderProof(data);
    renderRows(data);
  } catch (err) {
    $("proof-status").textContent = "出错";
    $("proof-detail").textContent = err.message;
  }
}

function renderCallStrip() {
  $("call-count").textContent = state.calls.length;
  const strip = $("call-strip");
  if (!state.calls.length) {
    strip.innerHTML = '<span class="empty">还没有叫法</span>';
    return;
  }
  strip.innerHTML = state.calls
    .map((c, i) => `<span class="call-chip ${c}" title="lead ${i + 1}">${c}</span>`)
    .join("");
}

function renderProof(data) {
  const p = data.proof;
  const box = $("proof-box");
  const status = $("proof-status");
  const detail = $("proof-detail");
  box.className = "proof-box";
  status.className = "proof-status " + (p.true ? "true" : "false");
  if (p.true && data.closes) {
    status.textContent = `✓ 为真且闭合 — ${data.changes} changes`;
  } else if (p.true) {
    status.textContent = `✓ 为真但未闭合 (末排 ${data.rows[data.rows.length - 1]})`;
  } else {
    status.textContent = `✗ 为假 — 发现 ${p.duplicates.length} 处重复`;
  }
  let html = `${p.unique_rows} 个不同行 / 共 ${data.rows.length} 行`;
  if (p.duplicates.length) {
    html += "<br>" + p.duplicates.slice(0, 4)
      .map((d) => `<span class="dup-line">行 ${d.first_at} 与行 ${d.again_at} 重复: ${d.row}</span>`)
      .join("<br>");
    if (p.duplicates.length > 4) html += `<br>…另有 ${p.duplicates.length - 4} 处`;
  }
  detail.innerHTML = html;
}

function renderRows(data) {
  const dupRows = new Set(data.proof.duplicates.flatMap((d) => [d.first_at, d.again_at]));
  const leadLen = data.lead_length;
  $("rows-meta").textContent =
    `${data.rows.length} 行 (${data.changes} changes) · 每 lead ${leadLen} changes`;
  $("rows-scroll").innerHTML = data.rows.map((row, idx) => {
    const isLeadBound = idx > 0 && idx % leadLen === 0;
    const isRounds = row === data.rows[0];
    const bells = [...row].map((b) => `<span class="bell">${b}</span>`).join("");
    let flag = "";
    if (dupRows.has(idx) && idx !== 0) flag = '<span class="row-flag dupf">重复</span>';
    else if (isRounds && idx !== 0) flag = '<span class="row-flag rounds">rounds</span>';
    return `<div class="row-line ${dupRows.has(idx) && idx !== 0 ? "dup" : ""} ${isLeadBound ? "lead-bound" : ""}" data-idx="${idx}">
      <span class="row-idx">${idx}</span>
      <span class="row-bells">${bells}</span>
      <span class="row-flag">${flag}</span>
    </div>`;
  }).join("");
}

/* ---------- 搜索 ---------- */
async function runSearch() {
  const status = $("search-status");
  const results = $("search-results");
  status.textContent = "搜索中…";
  results.innerHTML = "";
  const forbidden = $("forbidden-positions").value
    .split(",").map((s) => parseInt(s.trim(), 10)).filter((n) => !Number.isNaN(n));
  const callTypes = [...document.querySelectorAll(".call-type:checked")].map((c) => c.value);
  try {
    const data = await api("/api/search", {
      method: state.method.key,
      min_leads: Number($("min-leads").value),
      max_leads: Number($("max-leads").value),
      call_types: callTypes,
      conductor_bell: Number($("conductor-bell").value),
      forbidden_positions: forbidden,
      min_gap: Number($("min-gap").value),
      allow_same_adjacent: $("allow-same").checked,
      ending_patterns: [...state.selectedMusic],
    });
    renderSearchResults(data);
  } catch (err) {
    status.textContent = "";
    results.innerHTML = `<div class="viol-text">${err.message}</div>`;
  }
}

function renderSearchResults(data) {
  const status = $("search-status");
  const box = $("search-results");
  const exhausted = data.exhausted ? "已穷举" : "达到节点预算";
  if (data.found) {
    status.textContent =
      `找到 ${data.solutions.length} 个精确闭合解 (${exhausted}, 探查 ${data.nodes_explored} 节点)`;
    box.innerHTML = data.solutions.slice(0, 10).map((s, i) => solutionCard(s, true, i)).join("");
  } else {
    status.textContent =
      `无精确解, 给出 ${data.near_misses.length} 个最接近候选 (${exhausted})`;
    box.innerHTML = data.near_misses.length
      ? data.near_misses.map((s, i) => solutionCard(s, false, i)).join("")
      : '<div class="viol-text">范围内无任何候选, 请放宽 lead 数或约束</div>';
  }
  box.querySelectorAll(".sol-card").forEach((card) => {
    card.addEventListener("click", () => {
      const idx = Number(card.dataset.idx);
      const src = data.found ? data.solutions : data.near_misses;
      state.calls = [...src[idx].calls];
      refreshComposition();
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
  });
}

function solutionCard(s, exact, i) {
  const tag = exact
    ? '<span class="tag exact">精确解</span>'
    : '<span class="tag near">近邻候选</span>';
  const music = s.ending_hit ? `偏好命中 <code>${s.ending_hit}</code>` : "";
  const viol = (s.violations || []).length
    ? `<div class="viol-text">${s.violations.slice(0, 2).join("；")}` +
      (s.violations.length > 2 ? ` 等 ${s.violations.length} 项` : "") + "</div>"
    : "";
  return `<div class="sol-card ${exact ? "" : "near"}" data-idx="${i}">
    <div class="sol-head">
      ${tag}
      <span>${s.lead_count} lead · ${s.changes} changes · 末排 ${s.ending_row} ${music}</span>
    </div>
    <div class="sol-calls">${s.calls.join(" ")}</div>
    ${viol}
  </div>`;
}

/* ---------- Web Audio 钟声合成与试听 ---------- */
let audioCtx = null;
function getAudio() {
  if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
  if (audioCtx.state === "suspended") audioCtx.resume();
  return audioCtx;
}

// 钟的非谐和泛音频率比 (相对基频), 以及各分音的衰减增益
const PARTIALS = [
  { ratio: 0.5, gain: 0.5, decay: 1.6 },   // 沉闷的 hum
  { ratio: 1.0, gain: 0.35, decay: 1.0 },  // 基频
  { ratio: 2.0, gain: 0.22, decay: 0.6 },
  { ratio: 2.4, gain: 0.15, decay: 0.4 },  // 钟特征的非谐和三分音
  { ratio: 3.0, gain: 0.1, decay: 0.3 },
];

function strikeBell(freq, when, duration) {
  const ctx = getAudio();
  const master = ctx.createGain();
  master.gain.setValueAtTime(0.0001, when);
  master.gain.exponentialRampToValueAtTime(0.9, when + 0.005);
  master.gain.exponentialRampToValueAtTime(0.0001, when + duration);
  master.connect(ctx.destination);
  for (const p of PARTIALS) {
    const osc = ctx.createOscillator();
    const g = ctx.createGain();
    osc.type = "sine";
    osc.frequency.value = freq * p.ratio;
    g.gain.value = p.gain;
    osc.connect(g);
    g.connect(master);
    osc.start(when);
    osc.stop(when + duration);
  }
}

// 高音铃频率高; treble(1) 最高, tenor 最低。用五声音阶避免半音碰撞。
function bellFrequency(bellOneBased, stage) {
  const base = 220; // A3
  const semitones = (stage - bellOneBased) * 2; // 每口低音铃低一个全音
  return base * Math.pow(2, semitones / 12);
}

function stopPlayback() {
  state.playing = false;
  state.playTimers.forEach(clearTimeout);
  state.playTimers = [];
  document.querySelectorAll(".row-line.playing").forEach((el) =>
    el.classList.remove("playing"));
}

function playComposition() {
  if (!state.composition) return;
  stopPlayback();
  state.playing = true;
  const ctx = getAudio();
  const tempo = Number($("tempo").value) / 1000;
  const stage = state.method.stage;
  const rows = state.composition.rows;
  const rowEls = [...document.querySelectorAll(".row-line")];
  const beat = tempo * 0.95;

  rows.forEach((row, rowIdx) {
    const t = state.playTimers.length;
    state.playTimers.push(setTimeout(() => {
      if (!state.playing) return;
      rowEls.forEach((el) => el.classList.remove("playing"));
      const el = rowEls[rowIdx];
      if (el) {
        el.classList.add("playing");
        el.scrollIntoView({ block: "nearest" });
      }
      const start = ctx.currentTime + 0.02;
      [...row].forEach((ch, bellPos) => {
        const bell = Number(ch);
        strikeBell(bellFrequency(bell, stage), start + bellPos * beat * 0.5, 1.4);
      });
    }, rowIdx * tempo * 1000));
  });
  // 播放结束清理
  state.playTimers.push(setTimeout(stopPlayback, rows.length * tempo * 1000 + 1500));
}

init().catch((err) => {
  document.body.insertAdjacentHTML(
    "afterbegin", `<div style="padding:16px;color:#b3392f">初始化失败: ${err.message}</div>`);
});

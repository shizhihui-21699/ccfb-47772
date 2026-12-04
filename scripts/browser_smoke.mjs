#!/usr/bin/env node
/* 无头 Chrome + CDP 前端交互冒烟：打开页面 -> 点搜索 -> 渲染结果 -> 载入候选 -> 播放。
 * 用法: node scripts/browser_smoke.mjs [baseUrl]
 * 仅用于开发自检；不依赖第三方 npm 包（Node >= 21 内置 WebSocket/fetch）。
 */
import { spawn } from "node:child_process";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const BASE = process.argv[2] || "http://127.0.0.1:18923/";
const CDP_PORT = 9457;
const CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const userDir = mkdtempSync(join(tmpdir(), "chrome-cdp-bell-"));

const chrome = spawn(CHROME, [
  "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
  `--remote-debugging-port=${CDP_PORT}`, `--user-data-dir=${userDir}`,
  "--window-size=1440,1200", BASE,
], { stdio: ["ignore", "pipe", "pipe"] });

const errors = [];
chrome.stderr.on("data", (d) => {
  const s = d.toString();
  if (/Uncaught|SyntaxError|TypeError|ReferenceError/.test(s)) errors.push(s.slice(0, 500));
});

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function getPageWs() {
  for (let i = 0; i < 60; i++) {
    try {
      const r = await fetch(`http://127.0.0.1:${CDP_PORT}/json/list`);
      const list = await r.json();
      const page = list.find((t) => t.type === "page" && t.webSocketDebuggerUrl);
      if (page) return page.webSocketDebuggerUrl;
    } catch { /* retry */ }
    await sleep(250);
  }
  throw new Error("Chrome CDP 未就绪");
}

const ws = new WebSocket(await getPageWs());
await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });

let msgId = 0;
const pending = new Map();
ws.onmessage = (ev) => {
  const msg = JSON.parse(ev.data);
  if (msg.id && pending.has(msg.id)) {
    const { resolve, reject } = pending.get(msg.id);
    pending.delete(msg.id);
    if (msg.error) reject(new Error(JSON.stringify(msg.error)));
    else resolve(msg.result);
  } else if (msg.method === "Runtime.exceptionThrown") {
    errors.push("exceptionThrown: " + JSON.stringify(msg.params.exceptionDetails?.exception?.description || msg.params.exceptionDetails?.text));
  } else if (msg.method === "Runtime.consoleAPICalled" && msg.params.type === "error") {
    errors.push("console.error: " + msg.params.args.map((a) => a.value || a.description || "").join(" "));
  }
};
function send(method, params = {}) {
  const id = ++msgId;
  return new Promise((resolve, reject) => {
    pending.set(id, { resolve, reject });
    ws.send(JSON.stringify({ id, method, params }));
  });
}
async function evalJs(expression, awaitPromise = true) {
  const r = await send("Runtime.evaluate", {
    expression, awaitPromise, returnByValue: true, timeout: 30000,
  });
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
  return r.result.value;
}

await send("Runtime.enable");
await sleep(2500); // 等首页 init + /api/verify 完成

const initial = await evalJs(`JSON.stringify({
  rows: document.querySelectorAll('#rowsBody tr.row').length,
  calls: document.querySelectorAll('#callList .call-item').length,
  verdict: document.querySelector('#verdictBadge')?.textContent,
  methods: document.querySelectorAll('#methodSelect option').length,
  rulerChips: document.querySelectorAll('#forbidRuler .forbid-chip').length,
})`);
console.log("INIT:", initial);

const searchFlow = await evalJs(`(async () => {
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  document.querySelector('#searchBtn').click();
  let sols = 0;
  for (let i = 0; i < 120; i++) {
    await sleep(250);
    sols = document.querySelectorAll('#solutionList .candidate.is-solution').length;
    if (sols > 0) break;
  }
  const note = document.querySelector('#searchNote')?.textContent || '';
  const closeCount = document.querySelectorAll('#closestList .candidate.is-close').length;
  // 载入第一个解
  const loadBtn = document.querySelector('[data-load-sol="0"]');
  loadBtn?.click();
  await sleep(1200);
  return JSON.stringify({
    sols, closeCount, note: note.slice(0, 140),
    loadedRows: document.querySelectorAll('#rowsBody tr.row').length,
    editorCalls: document.querySelectorAll('#callList .call-item').length,
    verdictAfterLoad: document.querySelector('#verdictBadge')?.textContent,
    searchStatus: document.querySelector('#searchStatus')?.textContent.slice(0, 120),
  });
})()`);
console.log("SEARCH+LOAD:", searchFlow);

// 音频初始化与播放（无头环境也应能创建 AudioContext 并调度）
const audioFlow = await evalJs(`(async () => {
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  document.querySelector('#playBtn').click();
  await sleep(600);
  const playing = typeof player !== 'undefined' ? player.playing : 'no-player';
  const ctxState = audio?.ctx?.state || 'no-ctx';
  document.querySelector('#stopBtn').click();
  await sleep(200);
  return JSON.stringify({ playing, ctxState, stopped: typeof player !== 'undefined' ? !player.playing : null });
})()`);
console.log("AUDIO:", audioFlow);

// 约束交互：点一个禁叫 chip + 预设“禁连续相同”，确认状态同步
const constraintFlow = await evalJs(`(() => {
  const chip = document.querySelector('#forbidRuler .forbid-chip');
  chip.click();
  const forbidden = document.querySelectorAll('#forbidRuler .forbid-chip.on').length;
  document.querySelector('#adjPresetSame').click();
  const checked = [...document.querySelectorAll('#adjMatrix input:checked')].map(c => c.dataset.pair);
  return JSON.stringify({ forbiddenOn: forbidden, adjChecked: checked });
})()`);
console.log("CONSTRAINTS:", constraintFlow);

await sleep(300);
ws.close();
chrome.kill("SIGTERM");

const parsed = JSON.parse(searchFlow);
const ok = JSON.parse(initial).rows === 36
  && parsed.sols >= 1 && parsed.loadedRows >= 12
  && /真且闭合/.test(parsed.verdictAfterLoad || "")
  && errors.filter((e) => !/GPU|gpu|Fontconfig|dbus|DevTools listening/.test(e)).length === 0;
console.log("\nJS ERRORS:", errors.length ? errors : "none");
console.log(ok ? "BROWSER_SMOKE_PASS" : "BROWSER_SMOKE_FAIL");
process.exit(ok ? 0 : 1);

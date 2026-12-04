#!/usr/bin/env python3
"""变奏鸣钟编排工具 —— 纯标准库 HTTP 后端。

路由：
  GET  /                     静态页面 static/index.html
  GET  /app.js /styles.css   前端资源
  GET  /api/health           健康检查
  GET  /api/methods?bells=5 方法表（含位记法、叫法记号、平原周期）
  POST /api/verify           按 {bells, method, rows_count, calls} 展开编排并出证明
  POST /api/search           自动搜索叫法组合（约束 + 最近候选）

运行：python3 server.py            （默认 127.0.0.1:8000）
      PORT=8080 HOST=0.0.0.0 python3 server.py
"""

from __future__ import annotations

import json
import os
import sys
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

ROOT = Path(__file__).resolve().parent
STATIC_DIR = ROOT / "static"

sys.path.insert(0, str(ROOT))

from ringing.compose import build_composition, verify_composition, CallEvent  # noqa: E402
from ringing.methods import list_methods, get_method  # noqa: E402
from ringing.model import rounds, apply_transition, parse_change  # noqa: E402
from ringing.search import search_from_payload  # noqa: E402


def plain_cycle_period(method) -> int | None:
    """方法平原调度（无叫法）从 rounds 出发，首次以真周期回到 rounds 的步数。"""
    n = method.bells
    r = rounds(n)
    seen: set[tuple[int, ...]] = {r}
    for step in range(1, n * n * 12 + 50):
        r = apply_transition(r, method.maps[(step - 1) % method.lead_length])
        if r == rounds(n):
            # 必须所有变化行互不重复（真周期）
            return step
        if r in seen:
            return None
        seen.add(r)
    return None


def method_public(m) -> dict:
    return {
        "id": m.id,
        "name": m.name,
        "bells": m.bells,
        "family": m.family,
        "lead_length": m.lead_length,
        "tokens": list(m.tokens),
        "call_tokens": dict(m.call_tokens),
        "description": m.description,
        "plain_period": plain_cycle_period(m),
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "BellComposer/1.0"

    # ---- 工具 ----
    def _send_json(self, obj: dict, status: int = 200) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_static(self, rel: str) -> None:
        # 防路径穿越：解析后必须仍在 STATIC_DIR 内
        candidate = (STATIC_DIR / rel).resolve()
        try:
            candidate.relative_to(STATIC_DIR.resolve())
        except ValueError:
            self._send_json({"ok": False, "error": "forbidden"}, 403)
            return
        if candidate.is_dir() or not candidate.is_file():
            self._send_json({"ok": False, "error": "not found"}, 404)
            return
        ctype = {
            ".html": "text/html; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".svg": "image/svg+xml",
            ".png": "image/png",
            ".ico": "image/x-icon",
            ".json": "application/json; charset=utf-8",
        }.get(candidate.suffix, "application/octet-stream")
        data = candidate.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        if candidate.suffix in (".html", ".js", ".css"):
            self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        if length > 2_000_000:
            raise ValueError("请求体过大")
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def log_message(self, fmt: str, *args) -> None:  # 简洁日志
        sys.stderr.write("[%s] %s\n" % (self.log_date_time_string(), fmt % args))

    # ---- 路由 ----
    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            if path == "/api/health":
                self._send_json({"ok": True, "service": "bell-composer", "version": "1.0.0"})
                return
            if path == "/api/methods":
                qs = parse_qs(parsed.query)
                bells = int(qs.get("bells", ["0"])[0]) or None
                methods = list_methods(bells)
                self._send_json({"ok": True, "methods": [method_public(m) for m in methods]})
                return
            if path in ("/", "/index.html"):
                self._send_static("index.html")
                return
            if path == "/favicon.svg":
                self._send_static("favicon.svg")
                return
            if path.startswith("/static/"):
                self._send_static(path[len("/static/"):])
                return
            # 根目录下的前端资源
            if path in ("/app.js", "/styles.css"):
                self._send_static(path.lstrip("/"))
                return
            self._send_json({"ok": False, "error": "not found", "path": path}, 404)
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            self._send_json({"ok": False, "error": f"服务器错误: {exc}"}, 500)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            payload = self._read_json()
            if path == "/api/verify":
                self._handle_verify(payload)
            elif path == "/api/search":
                result = search_from_payload(payload)
                self._send_json(result)
            else:
                self._send_json({"ok": False, "error": "not found", "path": path}, 404)
        except (ValueError, KeyError, json.JSONDecodeError) as exc:
            self._send_json({"ok": False, "error": f"请求参数错误: {exc}"}, 400)
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            self._send_json({"ok": False, "error": f"服务器错误: {exc}"}, 500)

    # ---- API 处理 ----
    def _handle_verify(self, p: dict) -> None:
        bells = int(p.get("bells", 5))
        method_id = str(p.get("method", p.get("method_id", "plain-bob-doubles")))
        rows_count = int(p.get("rows_count", 37))
        rows_count = max(2, min(rows_count, 401))
        steps = rows_count - 1
        calls = [CallEvent.from_dict(c) for c in p.get("calls", [])]
        calls = [c for c in calls if 0 <= c.pos < steps and c.type in ("bob", "single")]
        method = get_method(method_id, bells)
        rows, infos = build_composition(method, steps, calls)
        tokens = [info.token for info in infos]
        proof = verify_composition(rows, bells, step_tokens=tokens)
        self._send_json({
            "ok": True,
            "bells": bells,
            "method": method_public(method),
            "rows": [list(r) for r in rows],
            "tokens": tokens,
            "step_calls": [
                {"step": i, "token": info.token, "call": info.call, "legal": info.legal}
                for i, info in enumerate(infos)
            ],
            "calls": [{"pos": c.pos, "type": c.type} for c in sorted(calls, key=lambda c: c.pos)],
            "proof": proof,
        })


def parse_bind_args() -> tuple[str, int]:
    """解析监听地址：环境变量 HOST/PORT，或命令行 --host/--port（兼容 --port=8000）。"""
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))
    args = sys.argv[1:]
    for i, arg in enumerate(args):
        if arg in ("--port", "-p") and i + 1 < len(args):
            port = int(args[i + 1])
        elif arg.startswith("--port="):
            port = int(arg.split("=", 1)[1])
        elif arg in ("--host",) and i + 1 < len(args):
            host = args[i + 1]
        elif arg.startswith("--host="):
            host = arg.split("=", 1)[1]
    return host, port


def main() -> None:
    host, preferred_port = parse_bind_args()
    httpd: ThreadingHTTPServer | None = None
    actual_port = preferred_port
    last_error: OSError | None = None
    # 首选端口被占用时，向后尝试最多 20 个端口（共享机器/并发评测场景）
    for candidate in [preferred_port, *range(preferred_port + 1, preferred_port + 20)]:
        try:
            httpd = ThreadingHTTPServer((host, candidate), Handler)
            actual_port = candidate
            break
        except OSError as exc:  # noqa: PERF203
            last_error = exc
            continue
    if httpd is None:
        raise SystemExit(f"无法在 {host}:{preferred_port}..{preferred_port + 19} 绑定端口: {last_error}")
    if actual_port != preferred_port:
        print(f"⚠ 首选端口 {preferred_port} 被占用，已改用 {actual_port}")
    print(f"变奏鸣钟编排工具已启动: http://{host}:{actual_port}  (Ctrl+C 停止)")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()

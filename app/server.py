"""零依赖 HTTP 服务: 静态前端 + JSON API。

路由:
  GET  /                      前端页面 (static/index.html)
  GET  /static/<file>         静态资源
  GET  /api/methods           方法清单
  GET  /api/music?stage=6     某钟数的结尾音预设
  POST /api/compose           按叫法展开整段编排并做 truth proof
  POST /api/search            自动搜索叫法组合
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .composition import compose
from .methods import DEFAULT_METHOD, METHODS, get_method, method_summary
from .music import ending_presets, normalize_pattern
from .proof import prove
from .ringing import row_to_string
from .search import DEFAULT_NODE_BUDGET, SearchParams, search
from .methods import BOB, PLAIN, SINGLE

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
_CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
}


def _rows_payload(rows) -> list[str]:
    return [row_to_string(r) for r in rows]


def handle_compose(payload: dict) -> dict:
    method = get_method(payload.get("method", DEFAULT_METHOD))
    calls = payload.get("calls", [])
    if not isinstance(calls, list) or not all(isinstance(c, str) for c in calls):
        raise ValueError("calls 必须是字符串数组, 元素取自 P/B/S")
    bad = [c for c in calls if c not in (PLAIN, BOB, SINGLE)]
    if bad:
        raise ValueError(f"非法叫法 {bad}, 仅支持 P / B / S")
    if len(calls) > 200:
        raise ValueError("叫法过多 (上限 200 个 lead)")
    result = compose(method, calls)
    proof = prove(result["rows"], method.stage)
    return {
        "method": method.key,
        "stage": method.stage,
        "lead_length": method.lead_length,
        "calls": calls,
        "changes": result["changes"],
        "closes": result["closes"],
        "rows": _rows_payload(result["rows"]),
        "lead_heads": _rows_payload(result["lead_heads"]),
        "lead_ends": _rows_payload(result["lead_ends"]),
        "proof": proof,
    }


def handle_search(payload: dict) -> dict:
    method = get_method(payload.get("method", DEFAULT_METHOD))
    n = method.stage

    min_leads = int(payload.get("min_leads", 1))
    max_leads = int(payload.get("max_leads", method.stage))
    if max_leads > 30:
        raise ValueError("搜索范围过大 (上限 30 个 lead)")

    call_types = payload.get("call_types") or [PLAIN, BOB, SINGLE]
    conductor = payload.get("conductor_bell")
    conductor_bell = (int(conductor) - 1) if conductor is not None else n - 1
    forbidden = [int(p) - 1 for p in payload.get("forbidden_positions", [])]
    patterns = list(payload.get("ending_patterns", []))
    for pat in patterns:
        normalize_pattern(pat, n)

    params = SearchParams(
        method=method,
        min_leads=min_leads,
        max_leads=max_leads,
        call_types=list(call_types),
        conductor_bell=conductor_bell,
        forbidden_positions=forbidden,
        min_gap=int(payload.get("min_gap", 0)),
        allow_same_adjacent=bool(payload.get("allow_same_adjacent", True)),
        ending_patterns=patterns,
        node_budget=int(payload.get("node_budget", DEFAULT_NODE_BUDGET)),
    )
    return search(params)


class Handler(BaseHTTPRequestHandler):
    server_version = "BellRingingTool/1.0"

    def _send_json(self, obj: dict, status: int = 200) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_static(self, rel: str) -> None:
        target = (STATIC_DIR / rel).resolve()
        if not str(target).startswith(str(STATIC_DIR.resolve())) or not target.is_file():
            self.send_error(404, "Not found")
            return
        body = target.read_bytes()
        self.send_response(200)
        self.send_header(
            "Content-Type", _CONTENT_TYPES.get(target.suffix, "application/octet-stream")
        )
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802 (stdlib 命名)
        parsed = urlparse(self.path)
        path = parsed.path
        if path in ("/", "/index.html"):
            self._send_static("index.html")
        elif path.startswith("/static/"):
            self._send_static(path[len("/static/") :])
        elif path == "/api/methods":
            self._send_json({"methods": method_summary()})
        elif path == "/api/music":
            qs = parse_qs(parsed.query)
            try:
                stage = int(qs.get("stage", ["6"])[0])
                if stage not in {m.stage for m in METHODS.values()}:
                    raise ValueError(f"暂不支持 {stage} 铃")
                self._send_json(
                    {"stage": stage, "presets": ending_presets(stage)}
                )
            except (ValueError, KeyError) as exc:
                self._send_json({"error": str(exc)}, 400)
        else:
            self.send_error(404, "Not found")

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        try:
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length) if length else b"{}"
            payload = json.loads(raw.decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("请求体必须是 JSON 对象")
            if parsed.path == "/api/compose":
                self._send_json(handle_compose(payload))
            elif parsed.path == "/api/search":
                self._send_json(handle_search(payload))
            else:
                self.send_error(404, "Not found")
        except (ValueError, KeyError, json.JSONDecodeError) as exc:
            self._send_json({"error": str(exc)}, 400)

    def log_message(self, fmt: str, *args) -> None:  # 安静一点
        thread = threading.current_thread().name
        print(f"[{thread}] {self.address_string()} {fmt % args}")


def make_server(host: str = "127.0.0.1", port: int = 8000) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), Handler)


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="变奏鸣钟编排工具服务")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    httpd = make_server(args.host, args.port)
    print(f"鸣钟编排工具运行于 http://{args.host}:{args.port}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()

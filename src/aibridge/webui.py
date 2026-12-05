"""A small local web console for the bridge (no dependencies, stdlib only).

    python -m aibridge.webui            # http://127.0.0.1:8770
    python -m aibridge.webui --port 8800 --no-browser

Everything the console does is a normal bridge operation, so the same calls and
the same audit log apply; the page is just a convenient front end.
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional

from . import __version__, config, ops
from .core import Bridge

PAGE = r"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>AI 仿真控制台 · aibridge</title>
<style>
  :root { --ink:#1f2937; --muted:#6b7280; --line:#e5e7eb; --bg:#f8fafc;
          --blue:#0b3954; --red:#b03a2e; --green:#1e6b3a; }
  * { box-sizing:border-box; }
  body { margin:0; font:14px/1.6 "Microsoft YaHei",system-ui,sans-serif;
         color:var(--ink); background:var(--bg); }
  header { display:flex; gap:12px; align-items:center; padding:14px 22px;
           background:var(--blue); color:#fff; }
  header h1 { font-size:16px; margin:0; font-weight:600; flex:1; }
  .badge { padding:3px 10px; border-radius:999px; font-size:12px;
           background:#ffffff22; border:1px solid #ffffff44; }
  .badge.on { background:#1e6b3a; }
  main { display:grid; grid-template-columns: 330px 1fr; gap:16px; padding:16px 22px 40px; }
  section { background:#fff; border:1px solid var(--line); border-radius:10px; padding:14px 16px; }
  h2 { font-size:13px; color:var(--muted); margin:0 0 10px; font-weight:600;
       letter-spacing:.04em; text-transform:uppercase; }
  label { display:block; font-size:13px; color:var(--muted); margin:8px 0 4px; }
  input[type=number], input[type=text] { width:100%; padding:8px 10px; font-size:16px;
       border:1px solid var(--line); border-radius:8px; }
  button { width:100%; margin-top:8px; padding:9px 12px; font-size:14px; cursor:pointer;
       border-radius:8px; border:1px solid var(--line); background:#fff; color:var(--ink); }
  button:hover:not(:disabled) { border-color:var(--blue); }
  button.primary { background:var(--blue); color:#fff; border-color:var(--blue); }
  button:disabled { opacity:.55; cursor:not-allowed; }
  .row { display:flex; gap:8px; }
  .row > * { flex:1; }
  table { width:100%; border-collapse:collapse; font-size:13px; }
  th, td { padding:6px 8px; border-bottom:1px solid var(--line); text-align:center; }
  th { color:var(--muted); font-weight:600; background:#f1f5f9; }
  #figure img { max-width:100%; border:1px solid var(--line); border-radius:8px; }
  #log { max-height:220px; overflow:auto; font:12px/1.5 Consolas,monospace;
         background:#0f172a; color:#cbd5e1; padding:10px; border-radius:8px; }
  .hint { font-size:12px; color:var(--muted); margin-top:8px; min-height:18px; }
  .err { color:var(--red); }
  .ok { color:var(--green); }
</style></head>
<body>
<header>
  <h1>AI 仿真控制台 · aibridge <span style="opacity:.7;font-size:12px">v__VERSION__</span></h1>
  <span class="badge" id="status">未连接</span>
  <button style="width:auto;margin:0" id="btnConn">连接 MATLAB</button>
  <button style="width:auto;margin:0" id="btnDisc">断开</button>
</header>
<main>
  <div>
    <section>
      <h2>实验参数</h2>
      <label>触发角 α / (°)</label>
      <input type="number" id="alpha" value="30" min="0" max="120" step="1">
      <button class="primary" id="btnRun">运行仿真</button>
      <button id="btnCompare">汇总对比</button>
      <button id="btnPlot">生成对比图</button>
      <button id="btnCsv">导出 CSV</button>
      <div class="hint" id="hint"></div>
    </section>
    <section style="margin-top:16px">
      <h2>模型</h2>
      <button id="btnBuildBridge">从零建全控桥（用上面的 α）</button>
      <button id="btnBuild">从零建整流模型</button>
      <button id="btnCopy">复制示例模型</button>
      <label style="margin-top:10px">spec 文件（任意拓扑）</label>
      <input type="text" id="specPath" value="examples/specs/three_phase_bridge.json">
      <button id="btnBuildSpec">按 spec 建模型</button>
      <div class="hint" id="buildHint"></div>
      <img id="modelPng" style="display:none;max-width:100%;margin-top:8px;
           border:1px solid var(--line);border-radius:8px" alt="新建模型框图">
    </section>
    <section style="margin-top:16px">
      <h2>调用日志</h2>
      <pre id="log">（连接后开始记录）</pre>
    </section>
  </div>
  <div>
    <section>
      <h2>结果</h2>
      <table id="runs"><thead><tr>
        <th>α/°</th><th>Ud/V</th><th>Id/A</th><th>峰值/A</th><th>理论/V</th><th>偏差/%</th>
      </tr></thead><tbody><tr><td colspan="6" style="color:#9ca3af">还没有运行记录</td></tr></tbody></table>
    </section>
    <section id="figure" style="margin-top:16px">
      <h2>对比图</h2>
      <div id="figHint" style="color:#9ca3af;font-size:13px">点“生成对比图”后显示</div>
      <img id="png" style="display:none" alt="对比图">
    </section>
  </div>
</main>
<script>
const $ = id => document.getElementById(id);
let connected = false;

async function api(path, body) {
  const opt = body ? {method:'POST', headers:{'Content-Type':'application/json'},
                      body: JSON.stringify(body)} : {};
  const r = await fetch(path, opt);
  return await r.json();
}
function setHint(text, cls) { const h=$('hint'); h.textContent=text; h.className='hint '+(cls||''); }
function setBuildHint(text, cls) { const h=$('buildHint'); h.textContent=text;
                                   h.className='hint '+(cls||''); }
function busy(on) { ['btnRun','btnCompare','btnPlot','btnCsv','btnConn','btnDisc',
                     'btnBuild','btnBuildBridge','btnBuildSpec','btnCopy','alpha','specPath']
                     .forEach(id => $(id).disabled = on); }

async function refreshStatus() {
  const s = await api('/api/status');
  connected = !!(s.session && s.session.engineStarted);
  const b = $('status');
  b.textContent = connected
      ? `已连接 · ${s.session.sessionMode} · ${s.session.matlabVersion || 'MATLAB'}`
      : '未连接';
  b.className = 'badge' + (connected ? ' on' : '');
  return s;
}
async function refreshRuns() {
  const r = await api('/api/runs');
  const rows = r.runs || [];
  const body = $('runs').querySelector('tbody');
  if (!rows.length) {
    body.innerHTML = '<tr><td colspan="6" style="color:#9ca3af">还没有运行记录</td></tr>';
    return;
  }
  body.innerHTML = rows.map(x => `<tr><td>${x.alpha}</td>
    <td>${x.meanUdV.toFixed(2)}</td><td>${x.meanIdA.toFixed(3)}</td>
    <td>${x.peakIdA.toFixed(3)}</td><td>${x.theoryUdV.toFixed(2)}</td>
    <td>${(x.errorPct ?? 0).toFixed(2)}</td></tr>`).join('');
}
async function refreshLog() {
  const r = await api('/api/trace?n=14');
  $('log').textContent = (r.records || []).map(x =>
     `${x.ts.slice(11,19)}  ${x.op.padEnd(14)} ${String(Math.round(x.duration_ms)).padStart(6)} ms  ${x.ok?'ok':'ERR'}`
  ).join('\n') || '（还没有调用）';
}

async function connect() {
  busy(true); setHint('正在启动 MATLAB（首次约 10–20 秒）…');
  try {
    const r = await api('/api/call', {op:'ping', args:{}});
    if (!r.ok) throw new Error(r.error);
    setHint('已连接：' + r.result.matlabVersion, 'ok');
  } catch (e) { setHint('连接失败：' + e.message, 'err'); }
  await refreshStatus(); busy(false); refreshLog();
}
async function disconnect() {
  busy(true);
  try { await api('/api/call', {op:'quit', args:{}}); setHint('会话已关闭', 'ok'); }
  catch (e) { setHint('关闭失败：' + e.message, 'err'); }
  await refreshStatus(); busy(false);
}
async function runCase() {
  const alpha = Number($('alpha').value);
  busy(true); setHint(`正在跑 α=${alpha}° …`);
  try {
    const r = await api('/api/call', {op:'run.case', args:{alpha}});
    if (!r.ok) throw new Error(r.error);
    const m = r.result;
    setHint(`α=${m.alpha}°   Ud=${m.meanUd.toFixed(2)} V   Id=${m.meanId.toFixed(3)} A   ` +
            `理论 ${m.theoryUd} V   偏差 ${m.errorPct}%`, 'ok');
  } catch (e) { setHint('运行失败：' + e.message, 'err'); }
  await refreshStatus(); await refreshRuns(); busy(false); refreshLog();
}
async function compare() {
  busy(true);
  try {
    const r = await api('/api/call', {op:'compare', args:{}});
    if (!r.ok) throw new Error(r.error);
    setHint(`共 ${r.result.count} 个工况，表格已更新`, 'ok');
  } catch (e) { setHint('汇总失败：' + e.message, 'err'); }
  await refreshRuns(); busy(false); refreshLog();
}
async function plot() {
  busy(true); setHint('正在生成对比图…');
  try {
    const r = await api('/api/call', {op:'plot.compare', args:{}});
    if (!r.ok) throw new Error(r.error);
    const img = $('png');
    img.src = r.result.png_url + '?t=' + Date.now();
    img.style.display = 'block';
    $('figHint').style.display = 'none';
    setHint('对比图已更新', 'ok');
  } catch (e) { setHint('出图失败（可能缺 matplotlib）：' + e.message, 'err'); }
  busy(false); refreshLog();
}
async function exportCsv() {
  busy(true);
  try {
    const r = await api('/api/call', {op:'table.write', args:{}});
    if (!r.ok) throw new Error(r.error);
    setHint('已导出 ' + r.result.csv, 'ok');
  } catch (e) { setHint('导出失败：' + e.message, 'err'); }
  busy(false); refreshLog();
}

$('btnConn').onclick = connect;
$('btnDisc').onclick = disconnect;
$('btnRun').onclick = runCase;
$('btnCompare').onclick = compare;
$('btnPlot').onclick = plot;
$('btnCsv').onclick = exportCsv;

async function buildBridge() {
  const alpha = Number($('alpha').value);
  busy(true); setBuildHint(`正在从零搭三相全控桥（α=${alpha}°）并仿真…（约 1 分钟）`);
  try {
    const r = await api('/api/call', {op:'model.build', args:{kind:'bridge', alpha}});
    if (!r.ok) throw new Error(r.error);
    const m = r.result;
    if (m.ok === false) throw new Error(m.error);
    setBuildHint(`已生成 ${m.model}.slx：α=${m.alpha}°，Ud=${m.meanUd.toFixed(2)} V，` +
                 `理论 ${m.theoryUd.toFixed(2)} V，偏差 ${m.errorPct.toFixed(2)}%`, 'ok');
    if (m.png_url) {
      const img = $('modelPng');
      img.src = m.png_url + '?t=' + Date.now();
      img.style.display = 'block';
    }
  } catch (e) { setBuildHint('建模失败：' + e.message, 'err'); }
  busy(false); refreshStatus(); refreshLog();
}
$('btnBuildBridge').onclick = buildBridge;

async function buildSpec() {
  const path = $('specPath').value.trim();
  busy(true); setBuildHint('正在按 spec 搭建：' + path + ' …（约 1 分钟）');
  try {
    const r = await api('/api/call', {op:'model.build', args:{kind:'spec', specFile:path}});
    if (!r.ok) throw new Error(r.error);
    const m = r.result;
    if (m.ok === false) throw new Error(m.error);
    let txt = 已生成 .slx： 块 /  根线;
    if (m.metrics && m.metrics.ud) txt += ，Ud 均值  V;
    setBuildHint(txt, 'ok');
    if (m.png_url) { const img = $('modelPng'); img.src = m.png_url + '?t=' + Date.now(); img.style.display = 'block'; }
  } catch (e) { setBuildHint('建模失败：' + e.message, 'err'); }
  busy(false); refreshStatus(); refreshLog();
}
$('btnBuildSpec').onclick = buildSpec;

async function buildModel() {
  busy(true); setBuildHint('正在从零搭建模型并仿真…（约 1 分钟）');
  try {
    const r = await api('/api/call', {op:'model.build', args:{kind:'rectifier'}});
    if (!r.ok) throw new Error(r.error);
    const m = r.result;
    if (m.ok === false) throw new Error(m.error);
    setBuildHint(`已生成 ${m.model}.slx：Ud=${m.meanUd.toFixed(2)} V，理论 ${m.theoryUd} V，` +
                 `偏差 ${m.errorPct.toFixed(2)}%`, 'ok');
    if (m.png_url) {
      const img = $('modelPng');
      img.src = m.png_url + '?t=' + Date.now();
      img.style.display = 'block';
    }
  } catch (e) { setBuildHint('建模失败：' + e.message, 'err'); }
  busy(false); refreshStatus(); refreshLog();
}
async function copyModel() {
  busy(true); setBuildHint('正在复制示例模型…');
  try {
    const r = await api('/api/call', {op:'model.build', args:{kind:'copy'}});
    if (!r.ok) throw new Error(r.error);
    setBuildHint('已复制到 ' + r.result.file, 'ok');
  } catch (e) { setBuildHint('复制失败：' + e.message, 'err'); }
  busy(false); refreshLog();
}
$('btnBuild').onclick = buildModel;
$('btnCopy').onclick = copyModel;

refreshStatus().then(refreshRuns).then(refreshLog);
setInterval(() => { refreshStatus(); refreshLog(); }, 3000);
</script>
</body></html>
"""


class Console:
    """Holds one Bridge; every HTTP request is serialised through the lock."""

    def __init__(self, model_path: Optional[Path] = None):
        self.bridge = Bridge(model_path=model_path)
        self.lock = threading.Lock()

    def call(self, op_name: str, args: Dict[str, Any]) -> Dict[str, Any]:
        with self.lock:
            try:
                return {"ok": True, "result": ops.dispatch(self.bridge, op_name, args,
                                                           source="webui")}
            except Exception as exc:  # noqa: BLE001 - surfaced to the page
                return {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)}

    def status(self) -> Dict[str, Any]:
        info = self.bridge.session.info()
        info["matlabVersion"] = self._version
        return {"session": info, "model": self.bridge.model,
                "runs": len(self.bridge.runs), "resultsDir": str(self.bridge.results_dir)}

    _version: Optional[str] = None

    def remember_version(self) -> None:
        if self.bridge.session.started:
            try:
                self._version = str(self.bridge.session.eval_str("version")).strip()
            except Exception:
                pass


class Handler(BaseHTTPRequestHandler):
    console: Console = None            # set by serve()
    server_version = "aibridge-webui"

    def log_message(self, *args):      # keep the console quiet
        pass

    # ------------------------------------------------------------------ helpers
    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, payload: Dict[str, Any], code: int = 200) -> None:
        self._send(code, json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def _results_file(self, name: str) -> Optional[Path]:
        target = (self.console.bridge.results_dir / name).resolve()
        base = self.console.bridge.results_dir.resolve()
        if base not in target.parents or not target.is_file():
            return None
        return target

    # --------------------------------------------------------------------- GET
    def do_GET(self) -> None:  # noqa: N802 - stdlib naming
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        if path in ("/", "/index.html"):
            page = PAGE.replace("__VERSION__", __version__)
            self._send(200, page.encode("utf-8"), "text/html; charset=utf-8")
            return
        if path == "/api/status":
            self.console.remember_version()
            self._json(self.console.status())
            return
        if path == "/api/runs":
            from .analysis import compare_rows
            rows = compare_rows(self.console.bridge.runs)
            self._json({"runs": rows})
            return
        if path == "/api/trace":
            n = int(query.get("n", ["12"])[0])
            records = []
            if config.TRACE_FILE.exists():
                lines = config.TRACE_FILE.read_text(encoding="utf-8").splitlines()[-n:]
                records = [json.loads(x) for x in lines if x.strip()]
            self._json({"records": records})
            return
        if path.startswith("/files/"):
            target = self._results_file(urllib.parse.unquote(path[len("/files/"):]))
            if target is None:
                self._send(404, b"not found", "text/plain; charset=utf-8")
                return
            ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            self._send(200, target.read_bytes(), ctype)
            return
        self._send(404, b"not found", "text/plain; charset=utf-8")

    # -------------------------------------------------------------------- POST
    def do_POST(self) -> None:  # noqa: N802 - stdlib naming
        if urllib.parse.urlparse(self.path).path != "/api/call":
            self._send(404, b"not found", "text/plain; charset=utf-8")
            return
        length = int(self.headers.get("Content-Length") or 0)
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            self._json({"ok": False, "error": "bad JSON"})
            return
        op_name = payload.get("op")
        args = payload.get("args") or {}
        if not isinstance(op_name, str) or op_name not in ops.OPS:
            self._json({"ok": False, "error": "unknown operation %r" % op_name})
            return
        result = self.console.call(op_name, args)
        self.console.remember_version()
        if result.get("ok") and isinstance(result.get("result"), dict):
            for key in ("png", "csv"):
                value = result["result"].get(key)
                if isinstance(value, str) and value:
                    result["result"][key + "_url"] = (
                        "/files/" + urllib.parse.quote(Path(value).name))
        self._json(result)


def serve(port: int = 8770, open_browser: bool = True, model_path: Optional[Path] = None) -> int:
    config.ensure_dirs()
    console = Console(model_path=model_path)
    Handler.console = console
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = "http://127.0.0.1:%d" % server.server_address[1]
    print("aibridge 控制台已启动: %s" % url)
    print("按 Ctrl+C 停止")
    if open_browser:
        threading.Thread(target=lambda: webbrowser.open(url), daemon=True).start()
    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        print("\n正在关闭…")
    finally:
        server.server_close()
        console.bridge.close()
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m aibridge.webui",
                                     description="Local web console for the bridge")
    parser.add_argument("--port", type=int, default=8770)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--model", default=None, help="模型路径（默认 examples 里的三相全控桥）")
    args = parser.parse_args(argv)
    return serve(port=args.port, open_browser=not args.no_browser,
                 model_path=Path(args.model) if args.model else None)


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
lightpanda_cdp.py — kontrol interaktif browser Lightpanda via Chrome DevTools Protocol.

Menghubungkan ws://127.0.0.1:9222 (lightpanda-serve, auto-start via start_mesin.sh /
daemon_start.sh). Karena Lightpanda tidak expose page WebSocket langsung, semua perintah
lewat browser WebSocket dengan sessionId (Target.attachToTarget). targetId disimpan ke
file state supaya navigasi → klik → baca isi → screenshot bertahap tetap pada halaman yang
sama antar pemanggilan call_tool (stateless per panggilan).

Tool yang terdaftar di HANDS:
  lightpanda_navigate(url)       — buka URL (halaman baru), simpan targetId
  lightpanda_click(selector)     — klik elemen pertama cocok CSS selector
  lightpanda_type(selector, text)— focus elemen dan isi teks
  lightpanda_content()           — ambil teks halaman (innerText body)
  lightpanda_html()              — ambil HTML mentah halaman
  lightpanda_search(query)       — cari info via DuckDuckGo HTML, hasil judul+link+cuplikan
  lightpanda_screenshot(path)    — tangkap layar PNG
  lightpanda_back()              — history back
  lightpanda_forward()           — history forward
  lightpanda_refresh()           — muat ulang halaman
  lightpanda_eval(js)            — jalankan JS bebas, kembalikan nilai
  lightpanda_close()             — tutup target & bersihkan state
"""

import asyncio
import base64
import json
import os
import urllib.request

try:
    import websockets  # type: ignore
    _HAS_WS = True
except Exception:  # pragma: no cover
    _HAS_WS = False

CDP_HTTP = "http://127.0.0.1:9222"
CDP_WS = "ws://127.0.0.1:9222/"
STATE_FILE = os.path.expanduser("~/.mesin/lightpanda_cdp_state.json")

ID_COUNTER = [0]


def _next_id() -> int:
    ID_COUNTER[0] += 1
    return ID_COUNTER[0]


def _read_state():
    try:
        with open(STATE_FILE, "r") as f:
            return json.load(f)
    except Exception:
        return {}


def _write_state(state):
    try:
        os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
        with open(STATE_FILE, "w") as f:
            json.dump(state, f)
    except Exception:
        pass


def _list_targets():
    try:
        with urllib.request.urlopen(CDP_HTTP + "/json/list", timeout=10) as r:
            return json.loads(r.read().decode())
    except Exception:
        return None


async def _recv_until_id(ws, req_id: int, timeout: int = 20):
    """Terima pesan WS sampai mendapatkan response dengan id yang cocok (lewati event)."""
    loop = asyncio.get_event_loop()
    deadline = loop.time() + timeout
    while True:
        remaining = deadline - loop.time()
        if remaining <= 0:
            raise TimeoutError("CDP timeout menunggu response id %d" % req_id)
        try:
            raw = await asyncio.wait_for(ws.recv(), timeout=remaining)
        except asyncio.TimeoutError:
            raise TimeoutError("CDP timeout menunggu response id %d" % req_id)
        data = json.loads(raw)
        if data.get("id") == req_id:
            if "error" in data:
                raise Exception(data["error"].get("message", str(data["error"])))
            return data.get("result")


async def _open_session(target_id=None):
    """Buka browser WS, pasang/buat target page, kembalikan (ws, sessionId, targetId)."""
    if not _HAS_WS:
        return None, None, None, "[Error lightpanda_cdp] paket 'websockets' tidak terpasang di Python."
    state = _read_state()
    if not target_id:
        target_id = state.get("targetId")
    ws = await websockets.connect(CDP_WS)
    try:
        if target_id:
            # coba pasang ke target yang sudah ada
            await ws.send(json.dumps({
                "id": _next_id(), "method": "Target.attachToTarget",
                "params": {"targetId": target_id, "flatten": True},
            }))
            try:
                result = await _recv_until_id(ws, _next_id() - 1, timeout=8)
                session_id = (result or {}).get("sessionId") if isinstance(result, dict) else None
            except Exception:
                session_id = None
            if session_id:
                return ws, session_id, target_id, None
            # target sudah tidak valid, buat baru
        # buat target baru
        await ws.send(json.dumps({
            "id": _next_id(), "method": "Target.createTarget",
            "params": {"url": "about:blank"},
        }))
        result = await _recv_until_id(ws, _next_id() - 1, timeout=15)
        new_id = (result or {}).get("targetId") if isinstance(result, dict) else None
        if not new_id:
            await ws.close()
            return None, None, None, "[Error lightpanda_cdp] gagal buat halaman baru (Target.createTarget gagal)."
        target_id = new_id
        _write_state({"targetId": target_id})
        await ws.send(json.dumps({
            "id": _next_id(), "method": "Target.attachToTarget",
            "params": {"targetId": target_id, "flatten": True},
        }))
        result = await _recv_until_id(ws, _next_id() - 1, timeout=8)
        session_id = (result or {}).get("sessionId") if isinstance(result, dict) else None
        if not session_id:
            await ws.close()
            return None, None, None, "[Error lightpanda_cdp] gagal pasang session ke target."
        return ws, session_id, target_id, None
    except Exception as e:
        try:
            await ws.close()
        except Exception:
            pass
        return None, None, None, f"[Error lightpanda_cdp] {e}"


async def _cdp_call(ws, session_id: int | str, method: str, params=None, timeout: int = 20):
    """Kirim perintah CDP ke halaman (dengan sessionId), tunggu response."""
    req_id = _next_id()
    msg = {"id": req_id, "method": method, "sessionId": session_id}
    if params is not None:
        msg["params"] = params
    await ws.send(json.dumps(msg))
    return await _recv_until_id(ws, req_id, timeout)


async def _run_page(fn, target_id=None):
    """Buka session, nyalakan DOM, jalankan fn(ws, sessionId), tutup session (target tetap hidup)."""
    ws, session_id, target_id, err = await _open_session(target_id)
    if err:
        return err
    try:
        await _cdp_call(ws, session_id, "DOM.enable")
        return await fn(ws, session_id)
    finally:
        try:
            await ws.close()
        except Exception:
            pass


# ── Public (sync) tools ──────────────────────────────────────────────────────

def navigate(url: str) -> str:
    """Buka URL di browser headless (halaman yang sama dipakai ulang, targetId disimpan)."""
    if not url or not url.startswith(("http://", "https://")):
        return "[Error lightpanda_navigate] url harus diawali http:// atau https://."

    async def run(ws, sid):
        await _cdp_call(ws, sid, "Page.enable")
        await _cdp_call(ws, sid, "Page.navigate", {"url": url})
        await asyncio.sleep(8)
        await _cdp_call(ws, sid, "DOM.enable")
        # ambil teks terlihat (innerText) dengan coba ulang; fallback ke HTML mentah
        teks = ""
        for _ in range(3):
            res = await _cdp_call(ws, sid, "Runtime.evaluate",
                                  {"expression": "document.body.innerText", "returnByValue": True})
            teks = res.get("result", {}).get("value", "") if isinstance(res, dict) else ""
            if teks:
                break
            await asyncio.sleep(3)
        if not teks:
            out = await _dom_outer_html(ws, sid)
            teks = f"[HTML] {out[:800]}" if out else ""
        res = await _cdp_call(ws, sid, "Runtime.evaluate",
                              {"expression": "document.title", "returnByValue": True})
        title = ""
        if isinstance(res, dict):
            title = res.get("result", {}).get("value", "") or ""
        # JANGAN tutup page: simpan targetId ke state agar click/type/back/forward bisa pakai halaman yang sama
        return f"✅ Dibuka: {url}\n   Judul: {title}\n   Konten:\n{teks[:1500]}"

    return asyncio.run(_run_page(run))


def click(selector: str) -> str:
    """Klik elemen pertama yang cocok CSS selector pada halaman aktif.

    Catatan: setiap call_tool adalah sesi baru (Lightpanda me-reset DOM saat
    sesi WS ditutup), jadi halaman yang baru saja dibuka lightpanda_navigate
    tidak terlihat di sini. Gunakan lightpanda_navigate untuk buka+baca, atau
    lightpanda_browse untuk pembaca markdown yang andal lintas halaman."""

    async def run(ws, sid):
        js = ("(function(){"
              "  var el = document.querySelector(" + json.dumps(selector) + ");"
              "  if(!el) return 'NOT_FOUND';"
              "  el.click();"
              "  return 'OK';"
              "})()")
        res = await _cdp_call(ws, sid, "Runtime.evaluate",
                              {"expression": js, "returnByValue": True})
        val = res.get("result", {}).get("value", "") if isinstance(res, dict) else ""
        if val == "NOT_FOUND":
            return f"[Error lightpanda_click] elemen tidak ditemukan: {selector}"
        await asyncio.sleep(2)
        return f"✅ Klik: {selector}"

    return asyncio.run(_run_page(run))


def type_text(selector: str, text: str) -> str:
    """Focus elemen dan isi nilainya dengan teks, trigger input/change event."""

    async def run(ws, sid):
        js = ("(function(){"
              "  var el = document.querySelector(" + json.dumps(selector) + ");"
              "  if(!el) return 'NOT_FOUND';"
              "  el.focus();"
              "  el.value = " + json.dumps(text) + ";"
              "  el.dispatchEvent(new Event('input',{bubbles:true}));"
              "  el.dispatchEvent(new Event('change',{bubbles:true}));"
              "  return 'OK';"
              "})()")
        res = await _cdp_call(ws, sid, "Runtime.evaluate",
                              {"expression": js, "returnByValue": True})
        val = res.get("result", {}).get("value", "") if isinstance(res, dict) else ""
        if val == "NOT_FOUND":
            return f"[Error lightpanda_type] elemen tidak ditemukan: {selector}"
        await asyncio.sleep(1)
        return f"✅ Ketik ke {selector}: {text}"

    return asyncio.run(_run_page(run))


async def _dom_outer_html(ws, sid) -> str:
    """Ambil outerHTML akar halaman lewat domain DOM (lebih andal dari Runtime.evaluate)."""
    res = await _cdp_call(ws, sid, "DOM.getDocument", {"depth": 0})
    root = (res or {}).get("root", {}) if isinstance(res, dict) else {}
    node_id = root.get("nodeId")
    if not node_id:
        return ""
    out = await _cdp_call(ws, sid, "DOM.getOuterHTML", {"nodeId": node_id})
    return (out or {}).get("outerHTML", "") if isinstance(out, dict) else ""


def content() -> str:
    """Ambil isi halaman (HTML markup lewat domain DOM). Untuk teks rapi gunakan lightpanda_browse."""

    async def run(ws, sid):
        await _cdp_call(ws, sid, "DOM.enable")
        out = await _dom_outer_html(ws, sid)
        if not out:
            return "[Error lightpanda_content] halaman kosong atau belum dimuat."
        return out

    return asyncio.run(_run_page(run))


def html() -> str:
    """Ambil HTML mentah halaman (outerHTML lewat domain DOM)."""

    async def run(ws, sid):
        await _cdp_call(ws, sid, "DOM.enable")
        out = await _dom_outer_html(ws, sid)
        if not out:
            return "[Error lightpanda_html] tidak bisa ambil HTML."
        return out

    return asyncio.run(_run_page(run))


def search(query: str) -> str:
    """Cari info di web via Bing (tanpa API key), kembalikan hasil (judul, link, cuplikan)."""
    if not query or not query.strip():
        return "[Error lightpanda_search] query tidak boleh kosong."

    import urllib.parse
    q = urllib.parse.quote(query.strip())
    url = f"https://www.bing.com/search?q={q}"

    async def run(ws, sid):
        await _cdp_call(ws, sid, "Page.enable")
        await _cdp_call(ws, sid, "Page.navigate", {"url": url})
        await asyncio.sleep(6)
        await _cdp_call(ws, sid, "DOM.enable")
        # ekstrak hasil pencarian via JavaScript dalam satu sesi
        js = """
        (() => {
            const results = [];
            document.querySelectorAll('li.b_algo').forEach(el => {
                const titleEl = el.querySelector('h2 a');
                const snippetEl = el.querySelector('.b_caption p');
                if (titleEl) {
                    const href = titleEl.getAttribute('href') || '';
                    results.push({
                        title: (titleEl.textContent || '').trim(),
                        url: href,
                        snippet: (snippetEl && snippetEl.innerText) ? snippetEl.innerText.trim() : ''
                    });
                }
            });
            return results;
        })()
        """
        res = await _cdp_call(ws, sid, "Runtime.evaluate",
                              {"expression": js, "returnByValue": True})
        results = res.get("result", {}).get("value", []) if isinstance(res, dict) else []
        if not results:
            return "[Error lightpanda_search] tidak ditemukan hasil pencarian."
        lines = [f"🔍 Hasil pencarian untuk: {query}\n"]
        for i, r in enumerate(results[:8], 1):
            lines.append(f"{i}. {r['title']}")
            lines.append(f"   {r['url']}")
            if r.get('snippet'):
                lines.append(f"   {r['snippet'][:200]}")
            lines.append("")
        return "\n".join(lines)

    return asyncio.run(_run_page(run))

def screenshot(path: str = "") -> str:
    """Tangkap layar halaman, simpan PNG. Default: mesin/logs/lightpanda_screenshot.png."""
    if not path:
        log_dir = os.path.expanduser("~/mesin/logs")
        os.makedirs(log_dir, exist_ok=True)
        path = os.path.join(log_dir, "lightpanda_screenshot.png")

    async def run(ws, sid):
        res = await _cdp_call(ws, sid, "Page.captureScreenshot", {"format": "png"})
        b64 = res.get("data", "") if isinstance(res, dict) else ""
        if not b64:
            return "[Error lightpanda_screenshot] gagal tangkap layar."
        with open(path, "wb") as f:
            f.write(base64.b64decode(b64))
        return f"📸 Screenshot tersimpan: {path}"

    return asyncio.run(_run_page(run))


def back() -> str:
    """Kembali ke halaman sebelumnya (history.back)."""

    async def run(ws, sid):
        await _cdp_call(ws, sid, "Runtime.evaluate",
                        {"expression": "window.history.back()", "returnByValue": True})
        await asyncio.sleep(3)
        res = await _cdp_call(ws, sid, "Runtime.evaluate",
                              {"expression": "document.title", "returnByValue": True})
        title = res.get("result", {}).get("value", "") if isinstance(res, dict) else ""
        return f"⬅️ Back. Judul: {title}"

    return asyncio.run(_run_page(run))


def forward() -> str:
    """Maju ke halaman berikutnya (history.forward)."""

    async def run(ws, sid):
        await _cdp_call(ws, sid, "Runtime.evaluate",
                        {"expression": "window.history.forward()", "returnByValue": True})
        await asyncio.sleep(3)
        res = await _cdp_call(ws, sid, "Runtime.evaluate",
                              {"expression": "document.title", "returnByValue": True})
        title = res.get("result", {}).get("value", "") if isinstance(res, dict) else ""
        return f"➡️ Forward. Judul: {title}"

    return asyncio.run(_run_page(run))


def refresh() -> str:
    """Muat ulang halaman saat ini."""

    async def run(ws, sid):
        await _cdp_call(ws, sid, "Page.reload")
        await asyncio.sleep(4)
        res = await _cdp_call(ws, sid, "Runtime.evaluate",
                              {"expression": "document.title", "returnByValue": True})
        title = res.get("result", {}).get("value", "") if isinstance(res, dict) else ""
        return f"🔄 Refresh selesai. Judul: {title}"

    return asyncio.run(_run_page(run))


def eval_js(js: str) -> str:
    """Jalankan JavaScript bebas di halaman, kembalikan hasilnya (string)."""

    async def run(ws, sid):
        res = await _cdp_call(ws, sid, "Runtime.evaluate",
                              {"expression": js, "returnByValue": True})
        val = ""
        if isinstance(res, dict):
            val = res.get("result", {}).get("value", "")
            if val is None:
                val = "null"
            val = str(val)
        return val

    return asyncio.run(_run_page(run))


def browse_steps(steps: list) -> str:
    """
    Eksekusi sequence aksi browser dalam SATU WebSocket session (target hidup sampai selesai).
    Args:
        steps: list of dict, tiap dict = {"action": "navigate|click|type|wait|content|html|screenshot|back|forward|refresh|eval", ...params}
    Contoh:
        steps = [
            {"action": "navigate", "url": "https://example.com"},
            {"action": "wait", "seconds": 3},
            {"action": "click", "selector": "a.read-more"},
            {"action": "wait", "seconds": 2},
            {"action": "content"},
        ]
    """
    if not steps:
        return "[Error lightpanda_browse_steps] steps kosong."

    async def run(ws, sid):
        outputs = []
        await _cdp_call(ws, sid, "Page.enable")
        await _cdp_call(ws, sid, "DOM.enable")
        
        for i, step in enumerate(steps):
            action = step.get("action", "")
            try:
                if action == "navigate":
                    url = step.get("url")
                    if not url or not url.startswith(("http://", "https://")):
                        outputs.append(f"Step {i}: [Error] url tidak valid")
                        continue
                    await _cdp_call(ws, sid, "Page.navigate", {"url": url})
                    wait_s = step.get("wait", 5)
                    await asyncio.sleep(wait_s)
                    # ambil title
                    res = await _cdp_call(ws, sid, "Runtime.evaluate",
                                          {"expression": "document.title", "returnByValue": True})
                    title = res.get("result", {}).get("value", "") if isinstance(res, dict) else ""
                    outputs.append(f"Step {i}: ✅ Navigasi ke {url} — Judul: {title}")
                
                elif action == "click":
                    selector = step.get("selector")
                    if not selector:
                        outputs.append(f"Step {i}: [Error] selector wajib")
                        continue
                    js = f"""
                    (function() {{
                        var el = document.querySelector({json.dumps(selector)});
                        if(!el) return 'NOT_FOUND';
                        el.click();
                        return 'OK';
                    }})()
                    """
                    res = await _cdp_call(ws, sid, "Runtime.evaluate",
                                          {"expression": js, "returnByValue": True})
                    val = res.get("result", {}).get("value", "") if isinstance(res, dict) else ""
                    if val == "NOT_FOUND":
                        outputs.append(f"Step {i}: [Error] elemen tidak ditemukan: {selector}")
                    else:
                        wait_s = step.get("wait", 2)
                        await asyncio.sleep(wait_s)
                        outputs.append(f"Step {i}: ✅ Klik {selector}")
                
                elif action == "type":
                    selector = step.get("selector")
                    text = step.get("text", "")
                    if not selector:
                        outputs.append(f"Step {i}: [Error] selector wajib")
                        continue
                    js = f"""
                    (function() {{
                        var el = document.querySelector({json.dumps(selector)});
                        if(!el) return 'NOT_FOUND';
                        el.focus();
                        el.value = {json.dumps(text)};
                        el.dispatchEvent(new Event('input',{{bubbles:true}}));
                        el.dispatchEvent(new Event('change',{{bubbles:true}}));
                        return 'OK';
                    }})()
                    """
                    res = await _cdp_call(ws, sid, "Runtime.evaluate",
                                          {"expression": js, "returnByValue": True})
                    val = res.get("result", {}).get("value", "") if isinstance(res, dict) else ""
                    if val == "NOT_FOUND":
                        outputs.append(f"Step {i}: [Error] elemen tidak ditemukan: {selector}")
                    else:
                        outputs.append(f"Step {i}: ✅ Ketik ke {selector}: {text}")
                
                elif action == "wait":
                    sec = step.get("seconds", 2)
                    await asyncio.sleep(sec)
                    outputs.append(f"Step {i}: ⏳ Wait {sec}s")
                
                elif action == "content":
                    # ambil innerText via Runtime
                    res = await _cdp_call(ws, sid, "Runtime.evaluate",
                                          {"expression": "document.body.innerText", "returnByValue": True})
                    teks = res.get("result", {}).get("value", "") if isinstance(res, dict) else ""
                    if not teks:
                        # fallback DOM outerHTML
                        res2 = await _cdp_call(ws, sid, "DOM.getDocument", {"depth": -1})
                        root = (res2 or {}).get("root", {}) if isinstance(res2, dict) else {}
                        node_id = root.get("nodeId")
                        if node_id:
                            res3 = await _cdp_call(ws, sid, "DOM.getOuterHTML", {"nodeId": node_id})
                            teks = (res3 or {}).get("outerHTML", "") if isinstance(res3, dict) else ""
                    outputs.append(f"Step {i}: 📄 Content ({len(teks)} chars):\n{teks[:2000]}")
                
                elif action == "html":
                    res = await _cdp_call(ws, sid, "DOM.getDocument", {"depth": -1})
                    root = (res or {}).get("root", {}) if isinstance(res, dict) else {}
                    node_id = root.get("nodeId")
                    html_out = ""
                    if node_id:
                        res2 = await _cdp_call(ws, sid, "DOM.getOuterHTML", {"nodeId": node_id})
                        html_out = (res2 or {}).get("outerHTML", "") if isinstance(res2, dict) else ""
                    outputs.append(f"Step {i}: 🌐 HTML ({len(html_out)} chars):\n{html_out[:2000]}")
                
                elif action == "screenshot":
                    path = step.get("path", "")
                    if not path:
                        import os
                        log_dir = os.path.expanduser("~/mesin/logs")
                        os.makedirs(log_dir, exist_ok=True)
                        path = os.path.join(log_dir, f"lightpanda_step_{i}.png")
                    res = await _cdp_call(ws, sid, "Page.captureScreenshot", {"format": "png"})
                    b64 = res.get("data", "") if isinstance(res, dict) else ""
                    if b64:
                        with open(path, "wb") as f:
                            f.write(base64.b64decode(b64))
                        outputs.append(f"Step {i}: 📸 Screenshot: {path}")
                    else:
                        outputs.append(f"Step {i}: [Error] screenshot gagal")
                
                elif action == "back":
                    await _cdp_call(ws, sid, "Runtime.evaluate",
                                    {"expression": "window.history.back()", "returnByValue": True})
                    await asyncio.sleep(2)
                    outputs.append(f"Step {i}: ⬅️ Back")
                
                elif action == "forward":
                    await _cdp_call(ws, sid, "Runtime.evaluate",
                                    {"expression": "window.history.forward()", "returnByValue": True})
                    await asyncio.sleep(2)
                    outputs.append(f"Step {i}: ➡️ Forward")
                
                elif action == "refresh":
                    await _cdp_call(ws, sid, "Page.reload")
                    await asyncio.sleep(3)
                    outputs.append(f"Step {i}: 🔄 Refresh")
                
                elif action == "eval":
                    js = step.get("js", "")
                    if not js:
                        outputs.append(f"Step {i}: [Error] js wajib")
                        continue
                    res = await _cdp_call(ws, sid, "Runtime.evaluate",
                                          {"expression": js, "returnByValue": True})
                    val = res.get("result", {}).get("value", "") if isinstance(res, dict) else ""
                    outputs.append(f"Step {i}: 🧪 Eval result: {val}")
                
                else:
                    outputs.append(f"Step {i}: [Error] action tidak dikenal: {action}")
                    
            except Exception as e:
                outputs.append(f"Step {i}: [Error] {e}")
        
        return "\n\n".join(outputs)

    return asyncio.run(_run_page(run))


def close() -> str:
    """Tutup target halaman & hapus state."""

    async def run(ws, sid):
        await _cdp_call(ws, sid, "Page.close")
        _write_state({})
        return "✅ Target ditutup & state dibersihkan."

    return asyncio.run(_run_page(run))

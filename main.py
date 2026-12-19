import ast
import inspect
import os
import re
from core.db_session import save_message, get_recent_history, init_db
from core.colors import CYAN, YELLOW, GREEN, RED, DIM, BOLD, BLUE, R, SOFT_GREEN, SOFT_BLUE
import uuid
from core.config import load_config
from core.router import Router
from core.dispatcher import Dispatcher
from core.session import Session
from core.memory import Memory
from core.project import ProjectState
from core.brain_router import BrainRouter
from core.brain_registry import BrainRegistry
from core.context_manager import ContextManager
from brains.math_brain import MathBrain
from brains.file_brain import FileBrain
from brains.memory_brain import MemoryBrain
from brains.llm_brain import LLMBrain
from brains.rag_brain import RAGBrain
from brains.project_brain import ProjectBrain
from brains.nav_brain import NavBrain
from brains.termux_brain import TermuxBrain
from brains.shell_brain import ShellBrain
from brains.web_brain import WebBrain
from brains.code_brain import CodeBrain
from brains.tts_brain import TTSBrain
from brains.stt_brain import STTBrain
from brains.plugin_brain import PluginBrain
from brains.musik_brain import MusikBrain
from agents.a2a_brain import A2ABrain
from tools.kalkulator import hitung_matematika
from tools.file_manager import handle_file_action
from tools.mesin_tangan import HANDS as TOOL_HANDS
import re
import threading
from rich.console import Console as _RichConsole
from rich.panel import Panel as _RichPanel
from rich.markdown import Markdown as _RichMarkdown
from rich.text import Text as _RichText
from rich.table import Table as _RichTable
from rich.prompt import Prompt as _RichPrompt
from rich import box as _rich_box
console = _RichConsole()

# ── COLOR RENDERER ──
def render_colored_answer(text):
    import re as _re
    KUNING = "\033[33m"
    HIJAU_MUDA = "\033[1;92m"
    BIRU = "\033[34m"
    HIJAU = "\033[32m"
    RESET = "\033[0m"
    tag_colors = {
        "[PEMBUKA]": KUNING,
        "[INTI]": HIJAU_MUDA,
        "[DETAIL]": BIRU,
        "[KESIMPULAN]": HIJAU,
    }
    lines = text.split("\n")
    output_lines = []
    current_color = RESET
    for line in lines:
        stripped = line.strip()
        matched = False
        for tag, color in tag_colors.items():
            if stripped.startswith(tag):
                clean = stripped[len(tag):].strip()
                current_color = color
                output_lines.append(f"{color}{clean}{RESET}")
                matched = True
                break
        if not matched:
            if stripped:
                output_lines.append(f"{current_color}{line}{RESET}")
            else:
                output_lines.append("")
    return "\n".join(output_lines)

def render_rich_answer(text, tier="default"):
    tag_style = {
        "[PEMBUKA]": "yellow",
        "[INTI]": "bold green",
        "[DETAIL]": "cyan",
        "[KESIMPULAN]": "green",
    }
    judul = "☁️ LLM Cloud" if tier == "cloud" else "🧠 LLM Lokal"
    gaya = "bright_cyan" if tier == "cloud" else "bright_green"
    if any(tg in text for tg in tag_style):
        body = _RichText()
        cur = None
        for line in text.split("\n"):
            s = line.strip()
            hit = next(((tg, st) for tg, st in tag_style.items() if s.startswith(tg)), None)
            if hit:
                tg, st = hit
                cur = st
                body.append(s[len(tg):].strip() + "\n", style=st)
            else:
                body.append((s or " ") + "\n", style=cur)
        console.print(body)
    else:
        console.print(text)

import json
_LAST_AQI = {"aqi": None, "emoji": ""}
KNOWN_CMDS = ["/aqi", "/status", "/model", "/models", "/load", "/unload",
 "/catat", "/dengar", "/instan", "/default", "/power", "/gambar",
 "/lari", "/help", "/a2a", "/tools", "/reset"]

def _execute_tool_call(text):
    m = re.search(r"<call>(.*?)</call>", text, re.DOTALL)
    if not m:
        return None
    raw = m.group(1).strip()
    raw = re.sub(r"```json", "", raw)
    raw = re.sub(r"```", "", raw).strip()
    try:
        data = json.loads(raw)
    except Exception:
        return "Error: Format tool call bukan JSON valid."
    tool = data.get("tool")
    args = data.get("args") or {}
    if not tool:
        return "Error: Tool call harus berisi 'tool'."
    if tool not in TOOL_HANDS:
        return f"Error: Tool '{tool}' tidak ditemukan. Ketik /tools untuk daftar."
    meta = TOOL_HANDS[tool]
    fn = meta.get("fn")
    if not callable(fn):
        return f"Error: Tool '{tool}' tidak aktif."
    default_args = meta.get("args") or {}
    if default_args:
        merged = dict(default_args)
        merged.update(args)
        args = merged
    try:
        params = inspect.signature(fn).parameters
        if not any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
            args = {k: v for k, v in args.items() if k in params}
    except (TypeError, ValueError):
        pass
    try:
        return fn(**args)
    except Exception as e:
        return f"Error menjalankan '{tool}': {e}"

def _format_tool_result(tool, result):
    """Bungkus hasil alat jadi teks yang mudah dibaca model lokal.

    web_search JSON -> daftar bernomor berjudul/URL/snippet; model 2B jauh
    lebih sulit memparse JSON mentah dibaca teks terstruktur.
    """
    if tool == "web_search":
        try:
            data = json.loads(result)
            if isinstance(data, list) and data:
                lines = []
                for i, r in enumerate(data[:5], 1):
                    if isinstance(r, dict):
                        lines.append(f"{i}. {r.get('title', '')}\n   {r.get('url', '')}\n   {r.get('snippet', '')}")
                    else:
                        lines.append(str(r))
                return "\n".join(lines)
        except Exception:
            pass
    if tool == "baca_web" and isinstance(result, str) and len(result) > 4000:
        return result[:4000] + "\n\n[isi halaman dipotong]"
    # Alat yang mengembalikan dict: model 2B tidak bisa membaca repr Python
    # (single quote) atau JSON mentah yang panjang. Pakai narasi siap baca
    # kalau ada, sisanya jadikan JSON valid.
    if isinstance(result, dict):
        if tool == "aqi" and result.get("narasi"):
            parts = [str(result["narasi"])]
            extras = []
            if result.get("saran"):
                extras.append(f"lari: {result['saran']}")
            if result.get("saran_sepeda"):
                extras.append(f"sepeda: {result['saran_sepeda']}")
            if extras:
                parts.append("Saran aktivitas — " + " | ".join(extras))
            return "\n".join(parts)
        return json.dumps(result, ensure_ascii=False, default=str)
    if isinstance(result, (list, tuple)):
        return json.dumps(result, ensure_ascii=False, default=str)
    return result


def _identity_answer():
    """Jawaban identitas/model langsung — jangan biarkan model kecil
    mengarang jumlah parameter atau nama keluarga."""
    loaded = _loaded_models_server()
    if loaded:
        return ("Saya asisten lokal Mesin yang berjalan di Termux ini (bukan cloud). "
                f"Model yang aktif: {', '.join(loaded)}.")
    return "Saya asisten lokal Mesin. Belum ada model yang dimuat — ketik /load <model>."

def _aqi_answer(result):
    """Narasi AQI + saran lari/sepeda tanpa LLM — angka harus akurat."""
    if not isinstance(result, dict):
        return None
    narasi = result.get("narasi")
    if not narasi:
        return None
    bits = []
    if result.get("saran"):
        bits.append(f"lari: {result['saran']}")
    if result.get("saran_sepeda"):
        bits.append(f"sepeda: {result['saran_sepeda']}")
    out = str(narasi).strip().replace(".,", ".")
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    head = lines[0] if lines else out
    loc = lines[1] if len(lines) > 1 else ""
    parts = [head]
    if loc:
        parts.append(loc)
    if bits:
        parts.append("Saran — " + " | ".join(bits))
    return "\n".join(parts)

def _looks_like_followup(q):
    """Heuristic ringan: query ini follow-up yang butuh konteks percakapan?
    Dipicu penanda referensial ('nya','itu','tadi',dll) — bukan panjang saja,
    biar query stand-alone ('harga emas hari ini') tidak ikut ter-rewrite."""
    ql = (q or "").lower().strip()
    ref = ("nya", "itu", "tadi", "tersebut", "terus", "trus", "gitu", "kalau",
           "gimana", "masih", "yang tadi", "harganya", "nomornya", "berapa harganya",
           "umur dia", "kalau dia", "berapakah", "truz", "dan kalau")
    return any(m in ql for m in ref)


def _answer_web(route_text, result, llm_tier, cm=None, llm_call=None, reg=None, history=None):
    """Cari web lalu sintesiskan jawaban dengan LLM (sadar-konteks, fix #2).

    Dipakai saat router menandai query sebagai web (cuaca, berita, harga,
    info terkini). Model lokal 2B tidak reliable tool-calling, jadi jangan
    bergantung pada model untuk memutuskan memanggil alat.

    fix #2:
    - Query follow-up ('brapa harganya per gram') di-resolve via rewrite LLM
      jadi query pencarian mandiri pakai riwayat, jadi search nggak nyasar.
    - Sintesis menerima riwayat pendek (2 pesan terakhir) biar jawaban nyambung.
    """
    cm = cm or ContextManager()
    llm_call = llm_call or (lambda msgs, sp: "")

    data = result.get("data", {}) or {}
    tool = data.get("tool", "web_search")
    args = data.get("args", {}) or {}
    if tool != "web_search":
        if reg is None:
            return f"[Web] Tool '{tool}' tidak bisa dijalankan dari sini."
        return reg.execute("web", {**data, "text": route_text})

    # --- KNOWLEDGE CACHE: "cari informasi" cache-first; "info terkini" paksa refresh ---
    from core.memory_manager import get_knowledge, save_knowledge
    topic = (args.get("query") or route_text).strip()
    force_refresh = bool(data.get("force_refresh", False))
    if not force_refresh:
        cached = get_knowledge(topic)
        if cached and cached.get("answer"):
            return (f"{cached['answer']}\n\n"
                    f"🗓️ Data per {cached.get('time', '?')}. "
                    f"Bilang 'info terkini {topic}' buat update.")

    # Turn sebelumnya (query saat ini belum masuk session -> history = turn lama)
    hist = [m for m in (history or [])
            if m.get("role") in ("user", "assistant") and (m.get("content") or "").strip()]

    # --- fix #2a: resolve query follow-up -> query pencarian mandiri ---
    # Default: query dari router (udah di-extract dari 'cari informasi X' -> X),
    # JANGAN pakai route_text utuh (biar 'cari informasi' nggak nyangkut ke query).
    search_query = args.get("query") or route_text
    if hist and llm_call and _looks_like_followup(route_text):
        try:
            ctx = "\n".join(f"{m['role']}: {(m.get('content') or '')[:120]}" for m in hist[-2:])
            sp_rw = ("Kamu resolver query pencarian. Dari konteks percakapan, tulis ulang "
                     "pertanyaan user jadi query pencarian web MANDIRI (lengkap, tanpa merujuk "
                     "'tadi/itu/nnya'). Kalau pertanyaan sudah jelas/mandiri, kembalikan apa "
                     "adanya. Jawab HANYA query-nya, tanpa penjelasan.")
            rw = llm_call([{"role": "user", "content": f"Konteks:\n{ctx}\n\nPertanyaan: {route_text}\n\nQuery pencarian mandiri:"}], sp_rw)
            rw = (rw or "").strip().split("\n")[0].strip().strip('"').strip()
            if rw and 3 < len(rw) < 120:
                search_query = rw
        except Exception:
            search_query = route_text

    # lebih banyak hasil = dasar grounding yang lebih baik (model lokal kecil).
    # default 6 (ctx-safe dengan history); bisa dioverlay via args.
    args = {**args, "query": search_query, "limit": int(args.get("limit", 6))}
    raw = _execute_tool_call(f'<call>{json.dumps({"tool": "web_search", "args": args})}</call>')
    formatted = _format_tool_result("web_search", raw)
    if str(raw).strip().startswith("[Error]") or "Tidak ada hasil" in formatted:
        return formatted

    sp = cm.build("normal", "", "", "", route_text)
    sp = sp.split("\n\n[ALAT WEB]")[0]
    sp += (
        "\n\n[BENTUK ANALISIS]\nJawab dalam Bahasa Indonesia, singkat "
        "(3-6 kalimat atau bullet). Sumber fakta/angka/nama/jabatan, urut prioritas:\n"
        "1. HASIL PENCARIAN di bawah (utama, paling segar).\n"
        "2. Riwayat percakapan — memuat jawaban dari pencarian sebelumnya. Kalau "
        "HASIL PENCARIAN tidak memuat angka/fakta yang diminta TAPI riwayat sudah "
        "punya, pakai angka dari riwayat dan tandai singkat '(dari info sebelumnya)'.\n"
        "JANGAN pakai pengetahuan sendiri, jangan mengarang di luar kedua sumber itu.\n"
        "Jawab sesuai ketersediaan data:\n"
        "- Angka/fakta ada (di pencarian ATAU riwayat) → jawab ringkas.\n"
        "- Benar-benar tidak ada di pencarian maupun riwayat → jujur: 'Saya tidak "
        "menemukan informasi terbaru tentang itu.'\n"
        "Sebutkan nama situs/URL untuk fakta penting. Jangan panggil alat.\n\n"
        "HASIL PENCARIAN:\n" + formatted
    )
    # --- fix #2b: sintesis pakai riwayat pendek (nyambung) ---
    hist_msgs = [{"role": m["role"], "content": (m.get("content") or "")[:200]} for m in hist[-2:]]
    messages = hist_msgs + [{"role": "user", "content": route_text}]
    ans = llm_call(messages, sp)
    final = ans or formatted
    # Simpan pengetahuan (cache buat "cari informasi" berikutnya): topic -> jawaban + tanggal.
    try:
        m_url = re.search(r'https?://\S+', str(formatted) or "")
        save_knowledge(topic, final, m_url.group(0) if m_url else "")
    except Exception:
        pass
    return final


def _extract_tool_call_json(text):
    """Ambil objek JSON tool call dari jawaban LLM: <call>...</call> atau JSON mentah."""
    text = str(text)
    m = re.search(r"<call>(.*?)</call>", text, re.DOTALL)
    if m:
        text = m.group(1)
    text = text.replace("```json", "").replace("```", "").strip()
    dec = json.JSONDecoder()
    start = 0
    while True:
        i = text.find("{", start)
        if i == -1:
            return None
        try:
            obj, _end = dec.raw_decode(text[i:])
            if isinstance(obj, dict) and "tool" in obj:
                return obj
        except Exception:
            pass
        # fallback: literal Python (single quote / tanda kutip campur)
        try:
            obj = ast.literal_eval(text[i:])
            if isinstance(obj, dict) and "tool" in obj:
                return obj
        except Exception:
            pass
        start = i + 1

def _render_tool_help():
    lines = ["[bold]Tool Call di Chat[/bold]",
             "Format: <call>{\"tool\":\"nama\", \"args\":{...}}</call>",
             "",
             "[bold]Daftar Tool:[/bold]"]
    for name in sorted(TOOL_HANDS.keys()):
        meta = TOOL_HANDS[name]
        fn = meta.get("fn")
        doc = (getattr(fn, "__doc__", "") or "").strip()
        doc = doc.splitlines()[0] if doc else "(tanpa deskripsi)"
        lines.append(f"  {name}: {doc}")
    lines += ["", "[dim]Contoh: <call>{\"tool\":\"baterai\", \"args\":{}}</call>[/dim]"]
    return "\n".join(lines)

def render_bar(models=None, tier=None):
    t = _RichText()
    # Ambil model yang benar-benar loaded dari llama-server
    actual_models = []
    try:
        import requests
        r = requests.get("http://127.0.0.1:8080/models", timeout=2)
        for m in r.json().get("data", []):
            if m.get("status", {}).get("value") == "loaded":
                actual_models.append(m.get("id"))
    except Exception:
        actual_models = list(models) if models else []
    
    t.append("🧠 " + (", ".join(sorted(actual_models)) if actual_models else "model: belum ada"), style="cyan")
    t.append(" • 🎚 " + (tier or "auto"), style="magenta")
    try:
        import psutil
        ram = int(psutil.virtual_memory().available / (1024 * 1024))
        t.append(f" • 💾 {ram}MB", style="green")
    except Exception:
        pass
    if _LAST_AQI["aqi"]:
        t.append(f" • 🌫 AQI {_LAST_AQI['aqi']} {_LAST_AQI['emoji']}", style="yellow")
    console.print(t)

def _gaya_aqi(aqi):
    if aqi <= 50: return "green"
    if aqi <= 100: return "yellow"
    if aqi <= 150: return "dark_orange"
    if aqi <= 200: return "red"
    if aqi <= 300: return "magenta"
    return "bold red"

def render_aqi_card(d):
    from rich.console import Group as _RichGroup
    aqi = d.get("aqi", 0) or 0
    gaya = _gaya_aqi(aqi)
    head = _RichText()
    head.append(f"{d.get('emoji', '')} AQI {aqi} — {d.get('kategori', '?')}", style=f"bold {gaya}")
    info = _RichText(f"📍 {d.get('sumber', '')} ({d.get('lat', '')}, {d.get('lon', '')}) | ⏰ {d.get('time', '?')}", style="dim")
    t = _RichTable(box=_rich_box.SIMPLE, padding=(0, 1))
    t.add_column("Polutan", style="cyan")
    t.add_column("Kadar", justify="right")
    t.add_column("sub-AQI", justify="right")
    subs = d.get("subs", {})
    for nama, key in (("PM2.5", "pm2_5"), ("PM10", "pm10"), ("O3", "o3")):
        kadar = d.get(key)
        sa = subs.get(key)
        t.add_row(nama,
            f"{kadar} µg/m³" if kadar is not None else "?",
            f"[{_gaya_aqi(sa or 0)}]{sa}[/]" if sa is not None else "-")
    extra = _RichText()
    if d.get("pol"):
        extra.append(f"🎯 Biang kerok: {d.get('pol_flag', '')} (sub-AQI {d.get('pol_aqi')})\n", style="bold")
    extra.append(f"🏃 {d.get('saran', '')}\n", style=gaya)
    extra.append(f"🚴 {d.get('saran_sepeda', '')}", style=gaya)
    console.print(_RichPanel(_RichGroup(head, info, t, extra),
        title="[bold]🌐 Kualitas Udara[/bold]",
        border_style=gaya, padding=(0, 1)))

def _bersihkan_lisan(teks):
    import re as _r
    t = _r.sub(r"\[(PEMBUKA|INTI|DETAIL|KESIMPULAN|PENUTUP)\]", "", teks or "")
    t = _r.sub(r"[#*`_ >|]", "", t)
    t = " ".join(t.split())
    parts = _r.split(r"(?<=[.!?])\s+", t.strip())
    return " ".join(parts[:2])

def bicara(teks):
    t = _bersihkan_lisan(teks)
    if not t: return
    try:
        import subprocess as _sp
        _sp.run(["termux-tts-speak", "-l", "id", t], capture_output=True, timeout=30)
    except Exception:
        pass

AMBANG_SUARA = 350
_TEKS_SEBELUMNYA = None
_TEKS_SAMA = 0
HALU_SUARA = {
    "terima kasih kerana menonton", "terima kasih telah menonton",
    "terima kasih sudah menonton", "terima kasih untuk menonton",
    "selamat menonton", "jangan lupa subscribe",
}

def energi_wav(path):
    import wave, array
    try:
        w = wave.open(path, "rb")
        raw = w.readframes(w.getnframes())
        w.close()
        a = array.array("h")
        a.frombytes(raw)
        if not a: return 0
        return int((sum(x * x for x in a) / len(a)) ** 0.5)
    except Exception:
        return 10 ** 9

def _stop_suara(low):
    import difflib
    stops = ("cukup", "sudahi", "berhenti", "stop", "selesai", "sudah")
    if any(w in low for w in stops): return True
    toks = low.split()
    return any(difflib.get_close_matches(w, toks, 1, 0.72) for w in stops)

def transkrip_aman(wav, wp):
    global _TEKS_SEBELUMNYA, _TEKS_SAMA
    try:
        teks = wp.transcribe(wav, language="id")
    except TypeError:
        teks = wp.transcribe(wav)
    except Exception:
        return ""
    teks = (teks or "").strip()
    low = teks.lower()
    if not low: return ""
    if low in HALU_SUARA: return ""
    if low == _TEKS_SEBELUMNYA:
        _TEKS_SAMA += 1
    else:
        _TEKS_SAMA = 0
        _TEKS_SEBELUMNYA = low
    if _TEKS_SAMA >= 1: return ""
    return teks

def unload_aman(lp, model_id):
    # coba nama model apa adanya, lalu strip .gguf
    candidates = [model_id]
    if model_id.endswith(".gguf"):
        candidates.append(model_id[:-5])
    else:
        candidates.append(model_id + ".gguf")

    for cand in candidates:
        # 1) method di provider
        for nama in ("unload_model", "unload", "release_model"):
            fn = getattr(lp, nama, None)
            if callable(fn):
                try:
                    if fn(cand):
                        return True
                except Exception:
                    pass
        # 2) direct HTTP ke llama-server
        try:
            import requests as _rq
            base = lp.api_url.split("/v1/")[0]
            r = _rq.post(f"{base}/models/unload", json={"model": cand}, timeout=10)
            if r.status_code == 200:
                return True
        except Exception:
            pass
    return False

def rem_repetisi(teks, max_ulang=3):
    lines = teks.split("\n")
    out, seen = [], {}
    for ln in lines:
        k = ln.strip()[:60]
        if k:
            seen[k] = seen.get(k, 0) + 1
            if seen[k] > max_ulang:
                out.append("   ⚠️ [model nyangkut di loop — output dipotong]")
                break
        out.append(ln)
    return "\n".join(out)

_TIER_MODEL_MAP = {
    "instan": "Llama-3.2-1B-Instruct-Q4_K_M",
    "default": "Qwen_Qwen3-4B-Instruct-2507-Q4_0",
    "cloud": "ONLINE",
}

def _loaded_models_server():
    """Model yang status-nya 'loaded' di llama-server (sumber kebenaran)."""
    try:
        import requests
        r = requests.get("http://127.0.0.1:8080/models", timeout=3)
        return [m.get("id") for m in r.json().get("data", [])
                if m.get("status", {}).get("value") == "loaded"]
    except Exception:
        return []

def _ensure_model_loaded(target_model, unload_others=False):
    """Pastikan target model ter-load. Kalau unload_others=True, lepas model lain dulu."""
    if not target_model or target_model == "ONLINE":
        return True
    loaded = _loaded_models_server()
    if target_model in loaded:
        return True
    if unload_others:
        for m in loaded:
            if m != target_model:
                try:
                    import requests
                    requests.post("http://127.0.0.1:8080/models/unload",
                                  json={"model": m}, timeout=10)
                except Exception:
                    pass
    print(f"   {CYAN}⏳ Loading {target_model}...{R}")
    try:
        import requests
        r = requests.post("http://127.0.0.1:8080/models/load",
                          json={"model": target_model}, timeout=60)
        if r.status_code != 200 or not r.json().get("success"):
            print(f"   {RED}❌ Gagal load {target_model}: {str(r.text)[:120]}{R}")
            return False
        return True
    except Exception as e:
        print(f"   {RED}❌ Gagal load {target_model}: {e}{R}")
        return False

def _wait_server_loaded(model_id, timeout=20):
    """Tunggu sampai model statusnya 'loaded' (router bisa async)."""
    import time
    deadline = time.time() + timeout
    while time.time() < deadline:
        if model_id in _loaded_models_server():
            return True
        time.sleep(0.5)
    return model_id in _loaded_models_server()

def _wait_server_unloaded(model_id, timeout=20):
    """Tunggu sampai model benar-benar tidak loaded (router bisa async)."""
    import time
    deadline = time.time() + timeout
    while time.time() < deadline:
        if model_id not in _loaded_models_server():
            return True
        time.sleep(0.5)
    return model_id not in _loaded_models_server()

def choose_llm_tier(text):
    q = text.lower().strip()
    if q == "/instan": return "instan", ""
    if q.startswith("/instan "): return "instan", text[len("/instan "):].strip()
    if q == "/default": return "default", ""
    if q.startswith("/default "): return "default", text[len("/default "):].strip()
    if q == "/power": return "cloud", ""
    if q.startswith("/power "): return "cloud", text[len("/power "):].strip()
    if q.startswith("/gambar "):
        prompt = text[len("/gambar "):].strip()
        import subprocess
        print("\n🎨 [Mesin Gambar] Diteruskan ke background...")
        script_path = "/data/data/com.termux/files/home/mesin/tools/gambar.sh"
        log_path = "/data/data/com.termux/files/home/mesin/logs/gambar.log"
        with open(log_path, "a") as lf:
            subprocess.Popen(["bash", script_path, prompt], stdout=lf, stderr=lf)
        return "local", "✅ Gambar jalan di background! Pantau: tail -f ~/mesin/logs/gambar.log"
    
    instant_keywords = ("halo", "hai", "hi", "hello", "hei", "makasih", "terima kasih", "thanks", "siapa kamu", "siapa saya", "jam berapa", "tanggal berapa")
    if len(q) < 40 and any(k in q for k in instant_keywords):
        return "instan", text
    
    online_keywords = ("cari informasi terbaru", "informasi terbaru", "berita terbaru", "berita hari ini", "terbaru tentang", "update terbaru", "cek internet", "cari di internet", "cari di web", "di internet", "di web", "harga terbaru", "versi terbaru", "rilis terbaru", "update hari ini", "hari ini tentang", "sekarang tentang")
    if any(k in q for k in online_keywords):
        return "default", text
    
    factual_keywords = ("berapa", "siapa", "kapan", "di mana", "dimana", "apa itu", "jelaskan", "kenapa", "mengapa", "bagaimana", "gimana", "bandingkan", "hitung")
    if any(k in q for k in factual_keywords):
        return "default", text
    
    return "instan", text

def main():
    config = load_config()
    router = Router()
    brain_router = BrainRouter()
    dispatcher = Dispatcher(config)
    session = Session()
    memory = Memory()
    project = ProjectState()
    registry = BrainRegistry()
    context_manager = ContextManager(memory)
    active_models = set()
    active_tier = None
    manual_model = None
    auto_switch = bool(config.get("llm_local", {}).get("auto_model_switch", False))
    auto_load_cold_start = bool(config.get("llm_local", {}).get("auto_load_cold_start", False))
    
    registry.register("math", MathBrain())
    registry.register("file", FileBrain())
    registry.register("memory", MemoryBrain())
    registry.register("llm", LLMBrain(dispatcher))
    registry.register("rag", RAGBrain())
    registry.register("project", ProjectBrain(project))
    registry.register("nav", NavBrain())
    registry.register("termux", TermuxBrain())
    registry.register("shell", ShellBrain())
    registry.register("web", WebBrain())
    registry.register("code", CodeBrain())
    registry.register("tts", TTSBrain())
    registry.register("stt", STTBrain())
    registry.register("plugin", PluginBrain())
    registry.register("musik", MusikBrain())
    registry.register("a2a", A2ABrain(dispatcher))
    
    console.print(_RichPanel.fit(
        "[bold green]🚀 MESIN AI MODULAR v0.8[/bold green]\n"
        "[dim]Router + Dispatcher + Local LLM + Cloud + Session[/dim]\n"
        "[dim]Ketik 'exit' untuk berhenti[/dim]",
        border_style="bright_blue", padding=(1, 2),
    ))
    render_bar(None, "off" if not auto_switch else None)
    SESSION_ID = str(uuid.uuid4())[:8]
    init_db()
    messages = get_recent_history(SESSION_ID)
    if not any(m.get('role') == 'system' for m in messages):
        messages.insert(0, {'role': 'system', 'content': '[SYSTEM]: Jawab singkat, padat, jelas. Maksimal 3 kalimat. Jangan mengulang kata. Bahasa Indonesia natural.'})
    console.print(f"[dim]📂 Sesi {SESSION_ID} | Memuat {len(messages)} riwayat...[/dim]")
    
    while True:
        try:
            _pq = globals().pop("_suara_pending", None)
            user_input = _pq if _pq else _RichPrompt.ask("[bold cyan] Anda[/bold cyan]")
            if _pq: print(f" Anda: {_pq} 🎙️ (suara)")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not user_input.strip(): continue
        if user_input.lower() in ["exit", "keluar"]: break
        
        cmd = user_input.strip().lower()
        if cmd.startswith("/"):
            tok = cmd.split()[0]
            if tok not in KNOWN_CMDS:
                matches = [c for c in KNOWN_CMDS if c.startswith(tok)]
                if len(matches) == 1:
                    user_input = matches[0] + user_input[len(tok):]
                    cmd = user_input.strip().lower()
                    console.print(f"[dim]↹ {user_input}[/dim]")
                elif len(matches) > 1 and cmd == tok:
                    console.print("[dim]Saran: " + ", ".join(matches) + " — atau /help[/dim]")
                    continue
        
        if cmd == "/dokter":
            try:
                from tools.dokter import diagnosa_sistem, tampilkan_laporan
                hasil = diagnosa_sistem(auto_fix=False)
                tampilkan_laporan(hasil, auto_fix=False)
            except Exception as e:
                console.print(f"[red]Dokter Mesin gagal berjalan: {e}[/red]")
            continue

        if cmd.startswith("/dokter fix"):
            try:
                from tools.dokter import diagnosa_sistem, tampilkan_laporan
                hasil = diagnosa_sistem(auto_fix=True)
                tampilkan_laporan(hasil, auto_fix=True)
            except Exception as e:
                console.print(f"[red]Dokter Mesin gagal berjalan: {e}[/red]")
            continue

        if cmd == "/tools":
            console.print(_RichPanel(
                _render_tool_help(),
                title="[bold]🛠 Tool Call[/bold]",
                border_style="bright_blue"))
            continue

        if cmd == "/help":
            console.print(_RichPanel(
                "[bold]Perintah:[/bold]\n"
                "  /aqi • /status • /model • /models\n"
                "  /load <model> • /unload <model>\n"
                "  /catat <isi> • /dengar\n"
                "  /instan • /default • /power • /gambar <prompt>\n"
                "  /dokter — pemeriksaan sistem\n"
                "  /dokter fix — pemulihan otomatis\n"
                "  /tools — daftar tool call\n"
                "  /reset — kosongkan cache pengetahuan web\n"
                "  /a2a agents — daftar agent\n"
                "  /a2a ask [capability] \"tugas\" — minta bantuan agent\n"
                "  <call>{...}</call> — panggil tool dari chat\n"
                "  exit | keluar\n\n"
                "[dim]Ketik awalan perintah mis. /aq lalu Enter → otomatis dilengkapi.[/dim]",
                title="[bold]❓ Bantuan[/bold]", border_style="bright_blue"))
            continue
        
        if cmd.startswith("/a2a"):
            rest = user_input.strip()[5:].strip()
            if not rest or rest in ("agents", "list"):
                answer = registry.execute("a2a", {"action": "agents"})
                print(f" A2A: {answer}")
                session.add("user", user_input); session.add("assistant", str(answer))
                continue
            if rest.startswith("ask "):
                ask_text = rest[4:].strip()
                capability = "chat"
                task = ask_text
                if ask_text.startswith('"'):
                    end = ask_text.find('"', 1)
                    if end != -1:
                        capability = ask_text[1:end].strip()
                        task = ask_text[end+1:].strip()
                if not task:
                    print("   ⚠️ Format: /a2a ask [capability] \"tugas\"")
                    continue
                answer = registry.execute("a2a", {"action": "ask", "task": task, "capability": capability})
                print(f" A2A: {answer}")
                session.add("user", user_input); session.add("assistant", str(answer))
                continue
            print("   ⚠️ Format: /a2a agents | /a2a ask [capability] \"tugas\"")
            continue
        
        # Tool call umum via <call>...</call>
        if "<call>" in user_input:
            answer = _execute_tool_call(user_input)
            print(f" [Tool]: {answer}")
            session.add("user", user_input)
            session.add("assistant", str(answer))
            continue
        
        if cmd == "/lari":
            import threading
            import tools.mode_lari as _ml
            threading.Thread(target=_ml.run_lari_mode, args=(registry, session), daemon=True).start()
            console.print("[green]🏃 Mode lari dijalankan di latar belakang.[/green]")
            continue
        
        if cmd == "/aqi":
            import subprocess
            print("\n🌐 [AQI] Memeriksa kualitas udara...")
            try:
                gps = subprocess.run(["bash", os.path.expanduser("~/mesin/tools/gps_now.sh")], capture_output=True, text=True, timeout=45)
                if gps.returncode == 0 and gps.stdout.strip(): print(f"   📍 GPS segar: {gps.stdout.strip()}")
                else: print(f"   ⚠️ GPS segar gagal — pakai cache/fallback")
            except Exception: print("   ⚠️ GPS timeout")
            result = subprocess.run(["python3", os.path.expanduser("~/mesin/plugins/aqi_report.py"), "--json"], capture_output=True, text=True, timeout=20)
            if result.returncode == 0:
                try:
                    d = json.loads(result.stdout)
                    _LAST_AQI.update({"aqi": d.get("aqi"), "emoji": d.get("emoji", "")})
                    render_aqi_card(d)
                    render_bar(active_models, active_tier)
                    continue
                except Exception: pass
            print(result.stdout if result.returncode == 0 else f"Error: {result.stderr}")
            continue
        
        if cmd.startswith("/catat"):
            isi = user_input.strip()[len("/catat"):].strip()
            if not isi: print("❌ Format: /catat <isi catatan>")
            else:
                try:
                    from core.memory_manager import add_memory
                    import datetime as _dt
                    add_memory("jurnal", _dt.datetime.now().strftime("%Y-%m-%d %H:%M"), isi)
                    print(f" Tercatat: {isi}")
                except Exception as e: print(f"❌ Gagal mencatat: {e}")
            continue
        
        if cmd == "/dengar":
            import subprocess
            print("\n🎙️ [DENGAR] Merekam 8 detik...")
            try:
                rec = subprocess.run(["bash", os.path.expanduser("~/mesin/tools/rekam.sh"), "8"], capture_output=True, text=True, timeout=60)
                if rec.returncode != 0 or not rec.stdout.strip():
                    print(" Rekaman gagal")
                    continue
                wav = rec.stdout.strip().splitlines()[-1]
                from providers.whisper import whisper_provider
                print("   👂 Mentranskrip...")
                teks = whisper_provider.transcribe(wav)
                if not teks:
                    print("❌ Whisper nggak dengar apa-apa")
                    continue
                print(f"   📝 Terdengar: \"{teks}\"")
                _t = teks.lower()
                def _posisi(keys):
                    hits = [_t.find(k) for k in keys if k in _t]
                    return min(hits) if hits else 10**9
                _p_catat = _posisi(["catat", "catatan", "jurnal", "ingat bahwa", "ingat kalo", "ingat kalau"])
                _p_udara = _posisi(["udara", "aqi", "polusi"])
                if _p_catat <= _p_udara and _p_catat < 10**9:
                    globals()["_suara_pending"] = "/catat " + teks
                elif _p_udara < 10**9:
                    globals()["_suara_pending"] = "/aqi"
                else:
                    globals()["_suara_pending"] = teks
            except subprocess.TimeoutExpired: print("❌ Timeout rekaman")
            except Exception as e: print(f"❌ /dengar error: {e}")
            continue
        
        if cmd == "/model":
            print("\n MODEL STATUS")
            requested_models = sorted(active_models) if active_models else []
            if requested_models: print(f"   Requested models: {', '.join(requested_models)}")
            else: print("   Requested models: belum ada")
            print("\n   llama-server:")
            try:
                import requests
                r = requests.get("http://127.0.0.1:8080/models", timeout=3)
                r.raise_for_status()
                models = r.json().get("data", [])
                loaded = [m.get("id", "?") for m in models if m.get("status", {}).get("value", "unknown") == "loaded"]
                if loaded:
                    for name in loaded: print(f"    loaded      {name}")
                else: print("   ⚪ Tidak ada model loaded.")
                tier_models = {"instan": "Qwen3.8-2B-Uncensored-Q4_K_M", "default": "Qwen3.8-2B-Uncensored-Q4_K_M", "power": "CLOUD"}
                expected_model = tier_models.get(active_tier)
                if active_tier == "cloud":
                    print("\n   Mode: ️ ONLINE | Local model: tidak digunakan")
                elif expected_model and loaded:
                    if expected_model in loaded: print("\n   Match: ✅ OK")
                    else: print(f"\n   Match: ⚠️ MISMATCH | Expected: {expected_model}")
                elif expected_model and not loaded: print("\n   Match:  Belum ada model aktif")
                else: print("\n   Match: ⚪ Belum ada request LLM")
            except Exception as e: print(f"\n   ❌ llama-server error: {e}")
            print()
            continue
        
        if cmd == "/models":
            print("\n📋 Model registry:")
            try:
                import requests
                r = requests.get("http://127.0.0.1:8080/models", timeout=3)
                r.raise_for_status()
                data = r.json()
                models = data.get("data", [])
                if not models: print("   ⚠️ Tidak ada model terdeteksi.")
                else:
                    for m in models:
                        name = m.get("id", "?")
                        state = m.get("status", {}).get("value", "unknown")
                        label = "⚡ Instan" if "0.8B" in name else ("🎯 Default" if "3B" in name else "—")
                        print(f"   {state:10} {name:24} {label}")
            except Exception as e: print(f"   ❌ llama-server error: {e}")
            print()
            continue
        
        if cmd == "/set_write":
            parts = cmd.split()
            if len(parts) != 2:
                console.print("[yellow]/set_write <true|false> — // setuju terus// (global). /set_write:false // //blokir tulis/[/yellow]")
            else:
                val = parts[1].lower()
                if val in ("true", "1", "yes"):
                    from tools.file_manager import set_write_consent as sc
                    sc(True)
                elif val in ("false", "0", "no"):
                    from tools.file_manager import set_write_consent as sc
                    sc(False)
                else:
                    console.print("[yellow]⚠️  Nilai /set_write harus true atau false[/yellow]")
            continue
        
        if cmd.startswith("/load "):
            _lp = dispatcher.local
            model_id = user_input.strip()[6:].strip()
            if not model_id:
                print(f"   {YELLOW}⚠️ Gunakan: /load <nama_model>{R}")
                continue
            # Model mungkin sudah loaded di server tapi belum dicatat di sesi
            # (mis. TUI restart, atau auto-load dimatikan). Jangan load ulang.
            _loaded_now = _loaded_models_server()
            _hit = next((m for m in _loaded_now
                         if m == model_id or m == model_id + ".gguf" or m + ".gguf" == model_id), None)
            if _hit:
                active_models.add(_hit)
                active_tier = "manual"
                manual_model = _hit
                print(f"   ℹ️ Model '{_hit}' sudah loaded di server — dicatat sebagai aktif, tidak di-load ulang.")
                continue
            if model_id in active_models and getattr(_lp, "loaded_model", None) == model_id:
                print(f"   ℹ️ Model '{model_id}' sudah aktif.")
                continue
            print(f"   {CYAN}⏳ Loading {model_id}...{R}")
            try:
                import psutil
                ram_available = psutil.virtual_memory().available / (1024 * 1024)
                print(f"    RAM tersedia: {int(ram_available)}MB")
            except ImportError: pass
            # ⚠️ RAM-tight blocker disabled: models load on the 8080 router
            #    via mmap (virtual), so RAM preflight on this process is
            #    advisory only and must not block.
            # if not _lp.preflight(model_id):
            #     console.print(f"   [red]❌ Gagal load '{model_id}': RAM tidak cukup.[/red]")
            #     continue
            for _old in list(active_models):
                if _old != model_id:
                    console.print(f"   [dim]♻️ Coba auto-unload {_old}[/dim]")
                    if unload_aman(_lp, _old):
                        active_models.discard(_old)
                        # Tunggu RAM benar-benar bebaskan (max 15 detik, cek tiap 0.5s)
                        try:
                            import time as _t, psutil as _ps
                            _target = int(_ps.virtual_memory().available / (1024 * 1024)) + 200
                            for _i in range(30):
                                _t.sleep(0.5)
                                if int(_ps.virtual_memory().available / (1024 * 1024)) >= _target:
                                    break
                        except Exception:
                            pass
                    else: console.print(f"   [yellow]⚠️ Unload gagal: {_old} (akan dicoba load tetap)[/yellow]")
            if _lp.load_model(model_id):
                if not _wait_server_loaded(model_id):
                    print(f"   {YELLOW}⚠️ Load dilaporkan sukses tapi status belum 'loaded'.{R}")
                _aktif = next((m for m in _loaded_models_server()
                               if m == model_id or m == model_id + ".gguf" or m + ".gguf" == model_id), model_id)
                active_models.add(_aktif)
                active_tier = "manual"
                manual_model = _aktif  # simpan model yg di-load manual
                print(f"   {GREEN}✅ Model '{_aktif}' loaded. Total aktif: {len(active_models)}{R}")
            else: print(f"   {RED}❌ Gagal load '{model_id}'.{R}")
            continue
        
        if cmd == "/unload" or cmd.startswith("/unload "):
            _lp = dispatcher.local
            model_id = user_input.strip()[8:].strip()
            if not model_id:
                if not active_models and not _loaded_models_server():
                    console.print("   [dim]⚪ Tidak ada model aktif.[/dim]")
                    continue
                _ok = []
                for _old in list(dict.fromkeys(list(active_models) + _loaded_models_server())):
                    if unload_aman(_lp, _old):
                        _ok.append(_old)
                        active_models.discard(_old)
                        console.print(f"   [green]✅ {_old} di-unload.[/green]")
                    else: console.print(f"   [yellow]⚠️ {_old} gagal unload[/yellow]")
                for _old in _ok:
                    _wait_server_unloaded(_old)
                _sisa = set(_loaded_models_server())
                active_models = _sisa
                if not _sisa:
                    console.print("   [green]🧹 Semua model di-unload.[/green]")
                    active_tier = None
                    manual_model = None
                else:
                    console.print(f"   [yellow]⚠️ Masih ada model loaded: {', '.join(sorted(_sisa))}[/yellow]")
                continue
            # cek dengan toleransi .gguf
            matched = None
            for m in dict.fromkeys(list(active_models) + _loaded_models_server()):
                if m == model_id or m == model_id + ".gguf" or m + ".gguf" == model_id:
                    matched = m
                    break
            if not matched:
                print(f"   ⚠️ Model '{model_id}' tidak sedang aktif.")
                continue
            print(f"   {CYAN}Unloading {matched}...{R}")
            if unload_aman(_lp, matched):
                _wait_server_unloaded(matched)
                active_models = set(_loaded_models_server())
                if not active_models:
                    active_tier = None
                    manual_model = None
                print(f"   {GREEN}✅ Model '{matched}' di-unload.{R}")
            else: print(f"   {RED}❌ Gagal unload '{matched}'.{R}")
            continue
        
        if cmd == "/clear":
            cleared = False
            for _nama in ("clear", "reset", "clear_history"):
                _fn = getattr(session, _nama, None)
                if callable(_fn):
                    try: _fn(); cleared = True; break
                    except Exception: pass
            if not cleared:
                try: session = Session(); cleared = True
                except Exception: pass
            console.print("[yellow]🗑 Sesi dibersihkan.[/yellow]" if cleared else "[red]❌ Gagal clear session[/red]")
            continue
        
        if cmd == "/reset":
            try:
                from core.memory_manager import clear_knowledge
                clear_knowledge()
                console.print("[green]🧹 Cache pengetahuan web dikosongkan (jaring pengaman).[/green]")
            except Exception as e:
                console.print(f"[red]❌ Gagal reset cache: {e}[/red]")
            continue
        
        if cmd == "/status":
            local_ok = dispatcher.local_available()
            try:
                from tools import llm_online
                cloud_ok = any([bool(getattr(llm_online, "DASHSCOPE_KEY", None)), bool(getattr(llm_online, "GROQ_KEY", None)), bool(getattr(llm_online, "OR_KEY", None)), bool(getattr(llm_online, "GEMINI_KEY", None))])
            except Exception: cloud_ok = False
            t = _RichTable(box=_rich_box.SIMPLE_HEAD, show_header=False, padding=(0, 2))
            t.add_column(style="cyan"); t.add_column()
            t.add_row("Router", "OK")
            t.add_row("Local LLM", "OK" if local_ok else "OFF")
            t.add_row("Model aktif", ", ".join(sorted(active_models)) if active_models else "belum ada request")
            _loaded_now = _loaded_models_server()
            if _loaded_now and not active_models:
                t.add_row("Model di server", ", ".join(_loaded_now))
            t.add_row("Auto switch", "mati (manual /load)" if not auto_switch else "aktif")
            t.add_row("Memory", "OK")
            t.add_row("RAG", "OK")
            t.add_row("Cloud", ("ON" if cloud_ok else "OFF"))
            console.print(_RichPanel(t, title="[bold]⚙️ Mesin AI Status[/bold]", border_style="bright_blue"))
            continue
        
        llm_tier, llm_text = choose_llm_tier(user_input)
        route_text = llm_text if llm_text else user_input
        memory_context = ""; project_context = ""; rag_context = ""
        result = router.route(route_text)
        
        # Coba alias natural tool sebelum LLM
        natural = getattr(router, "route_natural_tool", lambda x: None)(route_text)
        if natural:
            result = natural
            if result.get("type") in ("tool", "shorthand_tool"):
                data = result.get("data", {})
                tool_name = data.get("tool")
                tool_args = data.get("args", {})
                if tool_name:
                    import json as _json
                    call_text = f'<call>{_json.dumps({"tool": tool_name, "args": tool_args})}</call>'
                    _raw_answer = _execute_tool_call(call_text)
                    _formatted = _format_tool_result(tool_name, _raw_answer)
                    # AQI: jawaban langsung dari data alat. Model 2B tanpa
                    # switch ke 4B mengarang angka/rekomendasi, jadi untuk
                    # data real-time ini kita lewati sintesis LLM.
                    if tool_name in ("aqi", "aqi_local") and isinstance(_raw_answer, dict):
                        _aq = _aqi_answer(_raw_answer)
                        if _aq:
                            print(_aq)
                            session.add("user", user_input)
                            session.add("assistant", _aq)
                            continue
                    print(f" [Tool]: {_formatted}")
                    # Hasil struktural (dict/JSON) harus disintesiskan, bukan
                    # dicetak mentah — dulu dict hasil alat bikin alur ini
                    # melompati jawaban dan user tidak dapat apa-apa.
                    _structured = isinstance(_raw_answer, (dict, list))
                    if not _structured and isinstance(_raw_answer, str):
                        _s = _raw_answer.strip()
                        if _s.startswith(("{", "[")):
                            try:
                                _json.loads(_s)
                                _structured = True
                            except Exception:
                                _structured = False
                    if _structured:
                        _sp_short = context_manager.build("normal", "", "", "", user_input)
                        _sp_short = _sp_short.split("\n\n[ALAT WEB]")[0]
                        _sp_short += ("\n\nAturan wajib:\n"
                                      "- Pakai HANYA angka dan teks di DATA ALAT.\n"
                                      "- Jangan mengarang nilai, tren, perbandingan waktu, atau sumber.\n"
                                      "- Jika data tidak ada, katakan data tidak tersedia.\n"
                                      "- Jawab 2-3 kalimat singkat, tanpa tabel dan tanpa heading.\n\n"
                                      "Jawab dengan bahasa natural berdasarkan data alat di bawah. "
                                      "Jangan tambahkan data di luar, jangan panggil alat.\n\n"
                                      "DATA ALAT: " + _formatted)
                        _msgs_short = session.get_messages()
                        _msgs_short.append({"role": "user", "content": user_input})
                        _ans_short = registry.execute("llm", {"messages": _msgs_short,
                                                             "system_prompt": _sp_short,
                                                             "tier": llm_tier,
                                                             "include_tools": False})
                        answer = _ans_short or _formatted
                    session.add("user", user_input)
                    session.add("assistant", str(answer))
                    continue

        if result.get("type") == "nav":
            answer = registry.execute("nav", {"text": user_input})
            print(f"[Nav Brain]: {answer}")
            session.add("user", user_input); session.add("assistant", str(answer))
            continue

        # Identitas/model: jawaban langsung. Model 2B sering mengarang
        # jumlah parameter/nama keluarga saat ditanya siapa dia.
        _q_low = user_input.lower().strip()
        if any(k in _q_low for k in ("siapa kamu", "nama kamu", "kamu model apa",
                                    "model apa yang kamu", "model yang kamu pakai",
                                    "spesifikasi kamu")):
            answer = _identity_answer()
            print(answer)
            session.add("user", user_input)
            session.add("assistant", answer)
            continue

        task = brain_router.choose(result)
        project_keywords = ("proyek mesin", "context proyek", "status proyek", "tujuan sekarang", "yang sudah selesai", "sudah selesai dalam proyek", "langkah berikutnya", "project context")
        if any(k in user_input.lower() for k in project_keywords): task = "project"

        # 🌐 Web: cari dulu, baru synth jawaban dengan LLM (jangan buang hasil ke user mentah)
        if task == "web":
            answer = _answer_web(
                route_text, result, llm_tier, context_manager,
                lambda msgs, sp: registry.execute("llm", {"messages": msgs,
                                                          "system_prompt": sp,
                                                          "tier": llm_tier,
                                                          "include_tools": False,
                                                          "stream": False}),
                registry,
                history=session.get_messages(),  # fix #2: jalur web sadar-konteks
            )
            print(f" [Web Brain]: {answer}")
            session.add("user", user_input); session.add("assistant", str(answer))
            continue
        
        if task in ["math", "file", "memory", "project", "termux", "shell", "web", "code", "tts", "stt", "plugin", "musik"]:
            if task == "memory" and result.get("data", {}).get("action") == "search":
                memory_result = registry.execute("memory", {**result.get("data", {}), "text": user_input})
                memory_context = "MEMORY RELEVAN PROYEK:\n" + "\n".join([f"{x['category']}.{x['key']}: {x['value']}" for x in memory_result])
                task = "llm"
            elif task == "project":
                project_result = registry.execute("project", {"text": user_input})
                project_context = "STATUS PROYEK TERKINI:\n" + project_result
                task = "llm"
            elif task == "file":
                # List folder tanpa lewat LLM
                if result.get("data", {}).get("action") == "list_dir":
                    try:
                        from tools.dir_manager import list_dir as _list_dir
                        answer = _list_dir(result.get("data", {}).get("path", ""))
                        print(f" [File Brain]: {answer}")
                        session.add("user", user_input); session.add("assistant", str(answer))
                        continue
                    except Exception as e:
                        answer = f"[Error] Gagal membaca folder: {e}"
                        print(f" [File Brain]: {answer}")
                        session.add("user", user_input); session.add("assistant", str(answer))
                        continue
                # Cari file by name/query tanpa lewat LLM
                if result.get("data", {}).get("action") == "find":
                    try:
                        from tools.file_manager import find_files as _find_files
                        answer = _find_files(result.get("data", {}).get("query", ""))
                        print(f" [File Brain]: {answer}")
                        session.add("user", user_input); session.add("assistant", str(answer))
                        continue
                    except Exception as e:
                        answer = f"[Error] Gagal mencari file: {e}"
                        print(f" [File Brain]: {answer}")
                        session.add("user", user_input); session.add("assistant", str(answer))
                        continue
                # Baca file isi tanpa lewat LLM
                if result.get("data", {}).get("action") == "read":
                    try:
                        from tools.file_manager import handle_file_action
                        answer = handle_file_action("read", result.get("data", {}).get("path", ""), line_spec=result.get("data", {}).get("line_spec"))
                        print(f" [File Brain]: {answer}")
                        session.add("user", user_input); session.add("assistant", str(answer))
                        continue
                    except Exception as e:
                        answer = f"[Error] Gagal membaca file: {e}"
                        print(f" [File Brain]: {answer}")
                        session.add("user", user_input); session.add("assistant", str(answer))
                        continue
                # Baca file untuk permintaan ringkasan/jelaskan dari router
                if result.get("data", {}).get("action") == "read_explain":
                    try:
                        from tools.file_manager import handle_file_action, read_file as _read_file
                        path = result.get("data", {}).get("path", "")
                        line_spec = result.get("data", {}).get("line_spec")
                        if not path or not os.path.exists(path):
                            found = find_files(path)
                            if found and not found.startswith("[Error]") and "\n" not in found:
                                path = found.splitlines()[0].strip()
                        file_content = handle_file_action("read", path, line_spec=line_spec)
                        if file_content and not file_content.startswith("[Error]"):
                            # For short files, return content directly to avoid LLM hallucination
                            lines = file_content.splitlines()
                            data_start = 1
                            if lines and lines[0].startswith("[File]"):
                                try:
                                    total = int(lines[0].split("(")[1].split(" ")[0])
                                except Exception:
                                    total = len(lines)
                                data_start = 1
                                if len(lines) > 1 and lines[1].startswith("[LineSpec]"):
                                    data_start = 2
                            actual_content = "\n".join(lines[data_start:]) if len(lines) > data_start else file_content
                            if len(actual_content.strip()) <= 2000:
                                answer = file_content
                                print(f" [File Brain]: {answer}")
                                session.add("user", user_input); session.add("assistant", str(answer))
                                continue
                            if len(file_content) > 2000:
                                file_content = file_content[:2000] + "\n\n... [file terpotong karena terlalu panjang] ..."
                            _file_explanation_context = file_content
                            task = "llm"
                        else:
                            answer = file_content or "[Error] Gagal membaca file."
                            print(f" [File Brain]: {answer}")
                            session.add("user", user_input); session.add("assistant", str(answer))
                            continue
                    except Exception as e:
                        answer = f"[Error] Gagal membaca file: {e}"
                        print(f" [File Brain]: {answer}")
                        session.add("user", user_input); session.add("assistant", str(answer))
                        continue
                # Cek apakah ini permintaan "baca + jelaskan/ringkas/fungsi"
                explain_signals = [
                    "jelaskan", "jelasin", "ringkasan", "ringkaskan", "summary", "fungsi", "apa isi",
                    "toelang", "terangkan", "kepo", "kepoin",
                    "apa itu", "bagaimana", "tujuan", "perintah",
                ]
                if any(re.search(r'\b' + re.escape(k) + r'\b', user_input.lower()) for k in explain_signals):
                    # Baca dulu isi file, lalu kirim ke LLM untuk dijelaskan
                    try:
                        from tools.file_manager import handle_file_action
                        file_content = handle_file_action("read", result.get("data", {}).get("path", ""), line_spec=result.get("data", {}).get("line_spec"))
                        if file_content and not file_content.startswith("[Error]"):
                            # Truncate file content to fit context window
                            if len(file_content) > 2000:
                                file_content = file_content[:2000] + "\n\n... [file terpotong karena terlalu panjang] ..."
                            # Inject file content into the conversation
                            _file_explanation_context = file_content
                            task = "llm"
                        else:
                            answer = file_content or "[Error] Gagal membaca file."
                            print(f" [File Brain]: {answer}")
                            session.add("user", user_input); session.add("assistant", str(answer))
                            continue
                    except Exception as e:
                        answer = f"[Error] Gagal membaca file: {e}"
                        print(f" [File Brain]: {answer}")
                        session.add("user", user_input); session.add("assistant", str(answer))
                        continue
                else:
                    answer = registry.execute(task, {**result.get("data", {}), "text": route_text})
                    print(f" [{task} Brain]: {answer}")
                    session.add("user", user_input); session.add("assistant", str(answer))
                    continue
            else:
                answer = registry.execute(task, {**result.get("data", {}), "text": route_text})
                print(f" [{task} Brain]: {answer}")
                session.add("user", user_input); session.add("assistant", str(answer))
                continue
        
        if not project_context: project_context = project.build_context()
        if task == "rag":
            print(f"{DIM}🧪 RAG DEBUG AKTIF{R}")
            rag_context = registry.execute("rag", {"text": route_text})
        
        session.add("user", user_input)
        context_messages = session.get_messages()
        
        # Inject file content for explanation requests
        if task == "llm" and ("_file_explanation_context" in locals() or "_file_explanation_context" in dir()):
            try:
                _file_content = _file_explanation_context
                context_messages.append({
                    "role": "user",
                    "content": f"Baca dan jelaskan file berikut dalam 3 poin singkat. Jawab langsung sesuai isinya, jangan ngada-ada.\n\n{_file_content}"
                })
            except Exception:
                pass
        
        if task == "rag": mode = "rag"
        elif memory_context or project_context: mode = "project"
        else: mode = "normal"
        
        system_prompt = context_manager.build(mode, memory_context, project_context, rag_context, route_text)
        print(f"{DIM} ctx: project {len(project_context)} + web {len(locals().get('rag_context') or '')} karakter{R}")
        
        # Jika user sudah manual load via /load (active_tier == "manual"), jangan auto-ganti model
        if active_tier == "manual" and active_models:
            # Pakai model yang sudah loaded manual
            llm_tier = "manual"
            print(f"   {DIM}🎚️ Local tier: manual (pakai model yang sudah loaded){R}")
        elif llm_tier == "cloud":
            active_tier = "cloud"
        elif auto_switch:
            active_tier = llm_tier
            # Lazy load model untuk tier ini, unload model lama dulu
            target_model = _TIER_MODEL_MAP.get(llm_tier)
            if target_model and not _ensure_model_loaded(target_model, unload_others=True):
                print(f"   {YELLOW}⚠️ Gagal load model tier {llm_tier}, pakai model yang ada.{R}")
            else:
                active_models = {target_model} if target_model and target_model != "ONLINE" else set()
        else:
            # Auto-load/switch mati: pakai model yang sudah loaded, jangan ganti/unload
            loaded_now = _loaded_models_server()
            if loaded_now:
                active_models = set(loaded_now)
                active_tier = "manual"
                llm_tier = "manual"
                print(f"   {DIM}🔒 Auto-load/switch mati — tetap pakai: {', '.join(loaded_now)}{R}")
            elif auto_load_cold_start:
                active_tier = llm_tier
                target_model = _TIER_MODEL_MAP.get(llm_tier)
                if target_model and not _ensure_model_loaded(target_model, unload_others=False):
                    print(f"   {YELLOW}⚠️ Gagal load {target_model}.{R}")
            else:
                print(f"   {YELLOW}🔒 Auto-load mati dan belum ada model dimuat.{R}")
                print(f"   {DIM}Ketik /models untuk daftar, lalu /load <nama_model>.{R}")
                continue

        if active_tier == "cloud": print(f"   {DIM}🎚️ Tier: ☁️ ONLINE{R}")
        elif active_tier != "manual": print(f"   {DIM}🎚️ Local tier: {active_tier}{R}")
        
        # include_tools=False: TOOL_SYSTEM_PROMPT (ditempel local.py saat include_tools=True)
        # bikin prompt bengkak + model kelabakan nyari tool → +58det/response (terukur
        # 91.8s vs 33.7s, provider.chat 1x). Tool non-web (baterai/aqi/jam/gps) udah
        # ditangani router deterministik; web_search tetap jalan lewat [ALAT WEB] di
        # cm.build + loop tool-call di bawah. Jadi prompt tool ini redundan tapi mahal.
        answer = registry.execute("llm", {"messages": context_messages, "system_prompt": system_prompt, "rag_context": rag_context, "tier": llm_tier, "include_tools": False})

        # Deteksi tool call dari output LLM: <call>{...}</call> atau JSON mentah {"tool":..., "args":...}
        if answer:
            _raw_call = None
            _call_match = re.search(r"<call>(.*?)</call>", str(answer), re.DOTALL)
            if _call_match:
                _raw_call = _call_match.group(1).strip()
            else:
                _data_try = _extract_tool_call_json(answer)
                if _data_try is not None:
                    _raw_call = json.dumps(_data_try)
            if _raw_call:
                _raw_call = re.sub(r"```json", "", _raw_call)
                _raw_call = re.sub(r"```", "", _raw_call).strip()
                try:
                    _data = json.loads(_raw_call)
                    _tool = _data.get("tool")
                    _args = _data.get("args")
                    if _args is None:
                        _args = _data.get("arguments") or {}
                    # Alias nama tool yang model kadang generate (cek_baterai -> baterai, dll.)
                    _tool_aliases = {
                        "cek_baterai": "baterai",
                        "baterai": "baterai",
                        "cek_ram": "cek_ram",
                        "ram": "cek_ram",
                    }
                    _tool = _tool_aliases.get(_tool, _tool)
                    if _tool and _tool in TOOL_HANDS:
                        _tool_answer = _execute_tool_call(f'<call>{json.dumps({"tool": _tool, "args": _args})}</call>')
                        _formatted = _format_tool_result(_tool, _tool_answer)
                        # AQI lewat jawaban langsung: angka dan saran harus
                        # persis dari alat, bukan hasil rekaan model ringan.
                        _aqi_fast = None
                        if _tool in ("aqi", "aqi_local") and isinstance(_tool_answer, dict):
                            _aqi_fast = _aqi_answer(_tool_answer)
                        if _aqi_fast:
                            print(_aqi_fast)
                            session.add("assistant", str(answer))
                            session.add("tool_result", _formatted)
                            answer = _aqi_fast
                        else:
                            print(f" [Tool]: {_formatted}")
                            session.add("assistant", str(answer))
                            session.add("tool_result", _formatted)
                            # Balikkan ke LLM untuk jawaban akhir
                            _fb_messages = session.get_messages()
                            _fb_messages.append({"role": "user", "content": f"Hasil alat {_tool}:\n{_formatted}\n\nJawab user berdasarkan hasil alat di atas, dalam Bahasa Indonesia, singkat dan padat."})
                            _sp_follow = system_prompt.split("\n\n[ALAT WEB]")[0]
                            _sp_follow += ("\n\nAturan wajib:\n"
                                           "- Pakai HANYA data di hasil alat.\n"
                                           "- Jangan mengarang nilai, tren, atau perbandingan waktu.\n"
                                           "- Jawab 2-3 kalimat, tanpa tabel.\n\n"
                                           "Jawab hanya berdasarkan hasil alat di atas. "
                                           "Jangan panggil alat lagi, jangan mengarang data.")
                            # Sintesis pakai model yang SUDAH dimuat — jangan auto-ganti ke 4B
                            # (auto_model_switch: false di config.yaml).
                            if llm_tier == "manual" and "1B" in str(manual_model or ""):
                                print(f"   {DIM}🔒 Sintesis dengan model ringan ({manual_model}) — auto-switch mati.{R}")
                            _final = registry.execute("llm", {"messages": _fb_messages, "system_prompt": _sp_follow,
                                                              "tier": llm_tier, "include_tools": False})
                            if _final:
                                answer = _final
                            else:
                                # Sintesis gagal: jangan sampai user dapat JSON mentah
                                # atau kosong — tampilkan narasi alat yang ada.
                                answer = _formatted
                            session.add("assistant", answer)
                except Exception:
                    pass

        if answer:
            _msgs = session.get_messages()
            _prev = ""
            for _m in reversed(_msgs):
                if _m.get("role") == "assistant":
                    _prev = str(_m.get("content", ""))
                    break
            if _prev.strip() and str(answer).strip() == _prev.strip() and len(_prev.strip()) > 40:
                console.print("[yellow]🔁 Jawaban sama persis dengan riwayat — sesi fosil. Ketik /clear.[/yellow]")
            if not str(answer).startswith("[Error]"):
                session.add("assistant", answer)
            if getattr(answer, "streamed", False):
                print()
            else:
                render_rich_answer(rem_repetisi(answer), llm_tier)
            render_bar(active_models, active_tier)

if __name__ == "__main__":
    main()

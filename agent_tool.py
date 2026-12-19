#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
agent_tool.py — AI Lokal dengan Tool Calling (integrasi mesin)
Model: Qwen3-4B via llama-server (port 8080)
Alat: dipanggil via format <call>{"tool": "...", "args": {...}}</call>
"""

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

BASE = os.path.expanduser("~/mesin")
sys.path.insert(0, BASE)
sys.path.insert(0, os.path.join(BASE, "tools"))

# ── 1. Baca config.yaml (tanpa dependensi PyYAML) ───────────────────────────
def load_config():
    path = os.path.join(BASE, "config.yaml")
    cfg = {"llm_local": {}}
    section = None
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.rstrip()
            if not line or line.strip().startswith("#"):
                continue
            key = line.split(":")[0].strip()
            if key in ("llm_local", "online_brain"):
                section = key
                continue
            if section == "llm_local" and ":" in line:
                k, v = line.split(":", 1)
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                if k == "max_tokens":
                    cfg["llm_local"][k] = int(v)
                elif k in ("temperature", "top_p"):
                    cfg["llm_local"][k] = float(v)
                else:
                    cfg["llm_local"][k] = v
    return cfg

CFG = load_config()
API_URL = CFG["llm_local"].get("api_url", "http://127.0.0.1:8080/v1/chat/completions")
MODEL_NAME = CFG["llm_local"].get("model_name", "Qwen_Qwen3-4B-Instruct-2507-Q4_0")
MAX_TOKENS = CFG["llm_local"].get("max_tokens", 2048)
TEMPERATURE = CFG["llm_local"].get("temperature", 0.5)
TOP_P = CFG["llm_local"].get("top_p", 0.9)

# ── 2. Impor mesin_tangan (HANDS + call_tool) ───────────────────────────────
try:
    from mesin_tangan import call_tool, HANDS
except Exception as e:
    print(f"[Gagal] import mesin_tangan: {e}")
    sys.exit(1)

# ── 3. System prompt (Bahasa Indonesia) ─────────────────────────────────────
def build_tool_list():
    lines = []
    for name, meta in sorted(HANDS.items()):
        fn = meta.get("fn")
        desc = ""
        if fn and getattr(fn, "__doc__", None):
            desc = fn.__doc__.strip().splitlines()[0]
        lines.append(f"- {name}: {desc or 'tanpa deskripsi'}")
    return "\n".join(lines)

TOOL_LIST = build_tool_list()

SYSTEM_PROMPT = f"""Kamu adalah AI lokal yang berjalan di ponsel Android (Termux) dengan mesin.
Kamu BISA memanggil alat (tools) untuk membantu pengguna.

Kamu memanggil alat dengan format tepat ini (satu call per respons):

<call>{{"tool": "nama_tool", "args": {{"key": "value"}}}}</call>

Daftar alat yang tersedia:
{TOOL_LIST}

Aturan:
- Gunakan alat saat butuh data real-time (waktu, GPS, RAM, baterai, AQI, isi file, hitung matematika, musik, web, dll).
- JANGAN ngarang hasil alat — tunggu hasilnya, baru jawab.
- Format JSON harus valid di dalam tag <call>...</call>.
- Setelah hasil alat kembali, jawab dalam Bahasa Indonesia secara natural dan singkat.
- Kalau tidak perlu alat, jawab biasa tanpa tag <call>.
- Jangan sertakan teks di luar JSON saat memanggil alat.
"""

# ── 4. HTTP client ke llama-server ──────────────────────────────────────────
def chat(messages):
    payload = {
        "model": MODEL_NAME,
        "messages": messages,
        "temperature": TEMPERATURE,
        "top_p": TOP_P,
        "max_tokens": MAX_TOKENS,
        "stream": False,
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        API_URL,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            result = json.loads(resp.read().decode("utf-8"))
            return result["choices"][0]["message"]["content"]
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        return f"[HTTP {e.code}] {body}"
    except Exception as e:
        return f"[Error] {e}"

# ── 5. Parsing <call> ───────────────────────────────────────────────────────
TOOL_RE = re.compile(r"<call>\s*(\{.*?\})\s*</call>", re.DOTALL)

def extract_tool_call(text):
    m = TOOL_RE.search(text)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except json.JSONDecodeError:
        return None

def truncate(s, n=1000):
    s = s or ""
    return s[:n] + ("…[dipotong]" if len(s) > n else "")

# ── 6. Cek server siap ──────────────────────────────────────────────────────
def server_ready():
    try:
        base = API_URL.rsplit("/", 1)[0]
        health = base + "/health"
        req = urllib.request.Request(health)
        with urllib.request.urlopen(req, timeout=3) as resp:
            return resp.status == 200
    except Exception:
        return False

# ── 7. Main loop ────────────────────────────────────────────────────────────
def main():
    if not server_ready():
        print("=" * 60)
        print("llama-server belum jalan di http://127.0.0.1:8080")
        print("1. Nyalain server:")
        print("   ~/llama.cpp/build/bin/llama-server --models-dir ~/models -c 2048 -b 512 --port 8080 --host 127.0.0.1 --threads 4 --jinja --reasoning off &")
        print("2. Load model:")
        print("   curl -s -X POST http://127.0.0.1:8080/models/load -H 'Content-Type: application/json' -d '{{\"model\":\"Qwen_Qwen3-4B-Instruct-2507-Q4_0\"}}'")
        print("3. Baru jalankan script ini lagi.")
        print("=" * 60)
        return

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    print("\n=== AI Lokal + Tool Calling (mesin) ===")
    print("Ketik 'exit' atau 'keluar' untuk berhenti.\n")

    while True:
        try:
            user = input("Anda: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nKeluar.")
            break
        if not user:
            continue
        if user.lower() in ("exit", "quit", "keluar"):
            break

        messages.append({"role": "user", "content": user})

        for putaran in range(6):
            reply = chat(messages)
            if reply.startswith("[") and ("Error" in reply or "HTTP" in reply):
                print(f"AI: {reply}")
                break

            tool_call = extract_tool_call(reply)

            if tool_call is None:
                print(f"AI: {reply}")
                messages.append({"role": "assistant", "content": reply})
                break

            tool_name = tool_call.get("tool")
            tool_args = tool_call.get("args", {}) or {}

            print(f"[Panggil alat] {tool_name} {tool_args}")
            hasil = call_tool(tool_name, tool_args)

            messages.append({"role": "assistant", "content": reply})
            messages.append({
                "role": "user",
                "content": f"Hasil alat '{tool_name}':\n{truncate(hasil)}\n\nBerikan jawaban akhir dalam Bahasa Indonesia."
            })

            if putaran == 5:
                print("AI: (batas iterasi alat tercapai)")

    print("Selesai.")

if __name__ == "__main__":
    main()
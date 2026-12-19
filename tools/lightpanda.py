#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
lightpanda.py — browsing headless via Lightpanda (render JavaScript).

Di-call lewat mesin_tangan.call_tool("lightpanda_browse", {"url": "..."}).
Digunakan agar AI bisa membaca isi situs yang membutuhkan JS, bukan cuma HTML mentah.
"""

import subprocess

# CA cert Termux biar HTTPS tidak PeerFailedVerification di dalam glibc-runner.
TERMUX_TLS_DIR = "/data/data/com.termux/files/usr/etc/tls"


def browse(url: str, dump: str = "markdown") -> str:
    """
    Buka halaman web dengan Lightpanda (headless browser, render JavaScript) dan
    ambil isinya sebagai teks.
    Args:
        url: URL lengkap halaman, misal https://kompas.com.
        dump: format keluaran 'markdown' (default) atau 'html'.
    Returns: isi halaman sebagai teks, atau pesan error.
    """
    if not url or not url.startswith(("http://", "https://")):
        return "[Error lightpanda_browse] url harus lengkap (diawali http:// atau https://)."
    if dump not in ("markdown", "html"):
        dump = "markdown"

    cmd = [
        "lightpanda", "fetch", url,
        "--dump", dump,
        "--ca-path", TERMUX_TLS_DIR,
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=100)
        out = (r.stdout or "").strip()
        if r.returncode != 0 or not out:
            return f"[Error lightpanda_browse] gagal buka {url} (lightpanda exit {r.returncode})."
        return out
    except subprocess.TimeoutExpired:
        return f"[Error lightpanda_browse] timeout membuka {url}."
    except FileNotFoundError:
        return "[Error lightpanda_browse] perintah 'lightpanda' tidak ditemukan di PATH."
    except Exception as e:
        return f"[Error lightpanda_browse] {e}"

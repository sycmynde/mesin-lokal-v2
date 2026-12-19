#!/usr/bin/env python3
"""WebBrain: wrapper untuk web search dan extract."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tools.web_search import HANDS as WEB_HANDS

class WebBrain:
    def run(self, data):
        tool = data.get("tool", "")
        args = data.get("args", {})
        fn = WEB_HANDS.get(tool)
        if not fn:
            return f"[Web] Tool '{tool}' tidak ada."
        try:
            hasil = fn(**args)
            # web_search mengembalikan JSON string; format jadi daftar mudah dibaca
            if tool == "web_search":
                return self._format_search_results(hasil)
            return hasil
        except Exception as e:
            return f"[Web] Error: {e}"

    @staticmethod
    def _format_search_results(json_text):
        import json
        try:
            results = json.loads(json_text)
        except Exception:
            return json_text
        if isinstance(results, dict) and "error" in results:
            return f"[Web] Gagal mencari: {results['error']}"
        if not isinstance(results, list) or not results:
            return "[Web] Tidak ada hasil ditemukan."
        lines = ["Hasil pencarian web:"]
        for i, item in enumerate(results, 1):
            title = item.get("title", "(tanpa judul)")
            url = item.get("url", "")
            snippet = item.get("snippet", "") or ""
            lines.append(f"{i}. {title}")
            if url:
                lines.append(f"   {url}")
            if snippet:
                lines.append(f"   {snippet}")
        return "\n".join(lines)

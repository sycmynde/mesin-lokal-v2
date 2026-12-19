#!/usr/bin/env python3
"""Web search and extract: cari info terbaru dari internet."""
import requests
import json
import re
import urllib.parse
import base64
import html
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


def _decode_bing_redirect(href):
    """Bing pakai click-tracking URL (bing.com/ck/a?...) dengan param `u`
    yang berisi base64-encoded URL asli (dengan 2-char prefix). Decode
    supaya user lihat alamat web tujuan, bukan link tracking Bing."""
    try:
        href = html.unescape(href)
        parsed = urllib.parse.urlparse(href)
        qs = urllib.parse.parse_qs(parsed.query)
        u = qs.get("u", [None])[0]
        if not u:
            return href
        # Bing menambahkan 2-char prefix sebelum base64 asli
        b64 = u[2:] if len(u) > 2 and u[:2].isalnum() else u
        # Tambah padding kalau perlu
        b64 += "=" * (-len(b64) % 4)
        decoded = base64.urlsafe_b64decode(b64).decode("utf-8", errors="ignore")
        if decoded.startswith("http"):
            return decoded
        return href
    except Exception:
        return href


def _wiki_search(query, limit=5):
    """Lookup entitas lewat Wikipedia API (en).

    Di jaringan ini hasil Bing sering meleset untuk sebagian query (mis. "qwen"
    balik jadi berita SSCASN), jadi untuk entitas tunggal/singkat kita coba
    Wikipedia dulu; kalau ada artikel, itu jauh lebih akurat.
    """
    try:
        params = {
            "action": "query",
            "list": "search",
            "srsearch": query,
            "format": "json",
            "srlimit": limit,
        }
        resp = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params=params,
            headers={"User-Agent": "MesinLocal/1.0 (termux)"},
            timeout=15,
            verify=False,
        )
        data = resp.json()
        out = []
        for item in data.get("query", {}).get("search", []):
            title = item.get("title", "")
            snip = re.sub(r'<.*?>', '', item.get("snippet", ""))
            snip = html.unescape(re.sub(r'\s+', ' ', snip)).strip()[:300]
            out.append({
                "url": "https://en.wikipedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_")),
                "title": title,
                "snippet": snip,
            })
        if not out:
            return None
        return json.dumps(out[:limit], ensure_ascii=False, indent=2)
    except Exception:
        return None


def web_search(query, limit=5):
    """Cari web via Bing HTML (tanpa API key).
    Strip awalan bahasa Indonesia agar query ke Bing bersih."""
    try:
        q = query.strip()
        # Hapus awalan pencarian bahasa Indonesia
        for prefix in ["cari web ", "cari informasi ", "cari di web ",
                        "cari di internet ", "cari tahu ", "carikan ",
                        "cari info ", "search ", "googling ", "browse ",
                        "info tentang ", "informasi tentang ",
                        "cari "]:
            if q.lower().startswith(prefix.lower()):
                q = q[len(prefix):].strip()
                break
        # Jika hasilnya kosong atau terlalu pendek, gunakan query asli
        if len(q) < 2:
            q = query.strip()

        # Entitas tunggal / "info X" -> Wikipedia dulu (Bing sering meleset)
        realtime_words = ("cuaca", "harga", "berita", "kurs", "saham",
                          "crypto", "skor", "jadwal", "imbal")
        low_q = q.lower()
        # buang kata pengisi supaya "Qwen informasi terkini" -> "Qwen"
        core_q = re.sub(r'\b(informasi|terkini|terbaru|latest|news|info)\b', ' ', q, flags=re.IGNORECASE)
        core_q = re.sub(r'\s+', ' ', core_q).strip()
        looks_entity = (len(core_q.split()) == 1) or (
            len(core_q.split()) <= 5
            and any(w in low_q for w in ("apa itu", "what is"))
        )
        if looks_entity and not any(w in low_q for w in realtime_words):
            w = _wiki_search(core_q or q, limit)
            if w:
                return w

        # Harga emas: Bing sering menjawab harga mobil/kurs, arahkan ke ANTAM
        if re.search(r'harga emas|emas 4k|emas antam|logam mulia', low_q) and \
           not re.search(r'antam|logam mulia', low_q):
            q = "harga emas antam hari ini"
            low_q = q.lower()

        url = f"https://www.bing.com/search?q={urllib.parse.quote(q)}"
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
        resp = requests.get(url, headers=headers, timeout=15, verify=False)
        text = resp.text
        results = []
        # Parse hasil Bing: li class="b_algo" dengan <h2><a href="...">title</a></h2>
        for block in re.finditer(r'<li class="b_algo".*?</li>', text, re.DOTALL):
            blk = block.group(0)
            m = re.search(r'<h2[^>]*>\s*<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', blk, re.DOTALL)
            if m:
                href = _decode_bing_redirect(m.group(1))
                title = re.sub(r'<.*?>', '', m.group(2)).strip()
                # Snippet: paragraf pertama di dalam hasil (biasanya <p> setelah judul)
                sm = re.search(r'<p[^>]*>(.*?)</p>', blk, re.DOTALL)
                snippet = ""
                if sm:
                    snippet = re.sub(r'<[^>]+>', ' ', sm.group(1))
                    snippet = html.unescape(re.sub(r'\s+', ' ', snippet)).strip()
                    snippet = snippet[:300]
                if title and href:
                    results.append({"url": href, "title": title, "snippet": snippet})
        if not results:
            # fallback: ambil semua <h2><a>
            for m in re.finditer(r'<h2[^>]*>\s*<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', text, re.DOTALL):
                href = _decode_bing_redirect(m.group(1))
                title = re.sub(r'<.*?>', '', m.group(2)).strip()
                if title and href:
                    results.append({"url": href, "title": title, "snippet": ""})
        return json.dumps(results[:limit], ensure_ascii=False, indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)}, ensure_ascii=False)

def web_extract(url, limit=5000):
    """Ambil konten teks dari URL."""
    try:
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
        resp = requests.get(url, headers=headers, timeout=15, verify=False)
        # Bersihkan tag HTML dasar
        text = re.sub(r'<script.*?</script>', '', resp.text, flags=re.DOTALL)
        text = re.sub(r'<style.*?</style>', '', text, flags=re.DOTALL)
        text = re.sub(r'<[^>]+>', ' ', text)
        text = re.sub(r'\s+', ' ', text).strip()
        return text[:limit]
    except Exception as e:
        return f"[Error] {str(e)}"

def baca_web(url):
    return web_extract(url)

HANDS = {
    "web_search": web_search,
    "baca_web": web_extract,
}

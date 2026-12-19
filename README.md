# 🤖 Mesin AI Lokal

AI lokal buat **Termux / Android** — jalanin LLM (format GGUF) langsung di HP.
**Offline-first**: chat & pengetahuan utama dari model lokal; web search cuma opt-in.

## 🙏 Terimakasih

- **[Qwen](https://qwen.ai)** — model Qwen3 / Qwen3.5 yang jadi "otak" AI ini.
- **[NVIDIA](https://www.nvidia.com)** — kompute & framework yang bikin AI di perangkat mobile jadi mungkin.

## ✨ Fitur

**Inti** (cuma butuh 4 paket pip):

- Chat LLM lokal (multi-tier: `instan` / `default` / `lari`).
- Web search **opt-in** — ketik `cari informasi <x>`; ada cache pengetahuan + `info terkini <x>` buat refresh.
- Navigasi/GPS, AQI, kalkulator, dsb.

**Opsional (extras** — butuh deps tambahan**):**

- Musik, TTS/STT (suara), vision/gambar, baca-web (ekstrak isi halaman).

## 📦 Persyaratan — MINIMAL

Cukup buat jalanin AI lokal inti:

| Komponen | Minimal |
|---|---|
| OS | Termux (Android) + `tur-repo` |
| Python | 3.14 — `pkg install python` |
| Build libs | `clang libxml2 libffi openssl` (buat compile `psutil`/`PyYAML`) |
| pip | `requests` `rich` `PyYAML` `psutil` |

```bash
pkg install -y python clang libxml2 libffi openssl
pip install -r requirements-minimal.txt   # cuma 4 paket!
```

> ⚠️ **Penting — Python:** AI lokal pakai **`python3.14` sistem** (`$PREFIX/bin/python3.14`).
> Jangan asumsi `python3` = punya proyek: di sebagian setup (mis. lagi di bawah Hermes)
> `python3` bisa nunjuk ke virtualenv lain. Start script sudah pakai path eksplisit.

**Mau fitur lengkap?** Pakai `requirements.txt` (± 70 paket: musik/suara/vision/baca-web)
\+ `packages.txt` (paket Termux lengkap — berat, opsional).

## 🚀 Install

```bash
bash setup.sh    # one-click (pkg + pip + npm) — setelan LENGKAP
```

Manual (minimal):

```bash
pkg install -y python clang libxml2 libffi openssl
pip install -r requirements-minimal.txt
```

## 🧠 Model (terpisah dari repo)

File model `.gguf` **tidak** ikut repo — unduh manual ke `~/models/`:

```bash
mkdir -p ~/models
# taruh .gguf di situ, misal: Qwen_Qwen3-4B-Instruct-2507-Q4_0.gguf
```

Di dalam AI: `/load <model>` atau biarkan lazy-load saat dibutuhkan.

## 🔐 Konfigurasi & Rahasia

- **`.env` TIDAK di-commit** (sudah di-`.gitignore`) — isi API key-nya sendiri:

  ```env
  SERPER_API_KEY=***   # web search (daftar di serper.dev, gratis 2500x)
  ```

- `config.yaml` = setelan model / tier / RAG.
- Kode **tidak menyimpan key** — semua baca dari environment (`os.getenv`).

## ▶️ Menjalankan

```bash
bash start_mesin.sh          # mode SMART (4B, ctx 4096)
bash start_mesin.sh fast     # mode FAST (2B, hemat RAM)
```

## 🗂️ Struktur

| Path | Isi |
|---|---|
| `main.py` | entry point / loop utama |
| `core/` | router, dispatcher, memory, session, context |
| `providers/` | provider LLM lokal (llama.cpp) |
| `brains/` | task brain (web, musik, nav, memory, …) |
| `tools/` | tool (search, kalkulator, TTS/STT, GPS, …) |
| `requirements-minimal.txt` | **deps inti (4 paket)** |
| `requirements.txt` | deps lengkap (semua fitur) |
| `packages.txt` | paket Termux (lengkap/berat) |
| `setup.sh` | installer one-click |
| `start_mesin.sh` | skrip menjalankan AI |

---

<sub>Dibuat & dioprek di Termux. AI lokal, offline-first, rahasiain key.</sub>
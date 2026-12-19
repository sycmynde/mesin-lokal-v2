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

## 🚀 Quickstart (buat yang baru)

Belum pernah pakai Termux? Ikut ini dari nol:

**1. Install Termux** — dari **F-Droid** atau [termux.dev](https://termux.dev).
⚠️ Jangan dari Play Store (versinya usang & tak terawat lagi).

**2. Paket dasar + tool build:**

```bash
pkg update -y && pkg upgrade -y
pkg install -y python clang libxml2 libffi openssl git
```

> `tur-repo` **opsional** (cuma butuh kalau mau Python versi ekstra); AI lokal inti nggak wajib.

**3. Deps inti AI (4 paket):**

```bash
pip install -r requirements-minimal.txt
```

**4. llama.cpp — WAJIB** ("mesin"-nya; tanpa ini AI nggak jalan).
Unduh source-nya, lalu build ikuti section **Build llama.cpp** di bawah
(setelan Vulkan/OpenMP + patch Android Bionic — sudah pas buat HP):

```bash
git clone https://github.com/ggml-org/llama.cpp ~/llama.cpp
```

**5. Model ("otak" AI) — unduh `.gguf` ke `~/models/`:**

```bash
mkdir -p ~/models
```

Ambil file `.gguf` (mis. Qwen3 4B Instruct Q4) dari **Hugging Face**
(cari "Qwen3 4B GGUF"), taruh di `~/models/`.

**6. Jalankan:**

```bash
bash start_mesin.sh
```

**7. First run:**

- Di dalam AI: `/load <nama-model>` (atau biarkan lazy-load).
- Coba chat biasa, atau `cari informasi <x>` buat search web.
- `/help` buat daftar perintah · `/reset` buat kosongin cache web.
- Web search butuh `SERPER_API_KEY` di `.env` dulu (lihat section **Konfigurasi & Rahasia**).

Rincian tiap langkah → lihat section di bawah.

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

## 🔨 Build llama.cpp (wajib kalau belum ada)

llama.cpp itu **mesin** AI-nya — **wajib** (tanpa ini AI nggak jalan sama sekali). Kalau belum punya / mau setelan yang pas buat device (Vulkan buat GPU, OpenMP buat CPU), build dari source + tambal **Android Bionic** berikut.

**Kenapa flag-nya begitu?**

- `VULKAN=ON` → akselerasi GPU Android; `OPENMP=ON` → parallel di CPU.
- `NATIVE=OFF` → biar portable (nggak ngunci instruksi CPU host).
- `CUBLAS / METAL / SYCL = OFF` → nggak relevan di Termux.
- `LLAMA_SERVER_SUBPROCESS=ON` → fitur subprocess, yang **butuh tambalan** di bawah karena Android Bionic nggak punya `posix_spawn_file_actions_addchdir_np`.

**1) Configure dengan cmake:**

```bash
cmake -S ~/llama.cpp -B . \
  -DCMAKE_BUILD_TYPE=Release \
  -DLLAMA_CUBLAS=OFF \
  -DLLAMA_METAL=OFF \
  -DLLAMA_VULKAN=ON \
  -DLLAMA_SYCL=OFF \
  -DLLAMA_OPENMP=ON \
  -DLLAMA_NATIVE=OFF \
  -DBUILD_SHARED_LIBS=OFF \
  -DGGML_BACKEND_CPU=ON \
  -DCMAKE_EXPORT_COMPILE_COMMANDS=ON \
  -DLLAMA_SERVER_SUBPROCESS=ON
```

**2) Tambal `subprocess.h` buat Android Bionic** (sebelum build — kalau dilewat, compile **gagal** di `posix_spawn_file_actions_addchdir_np`):

```bash
python3 - "$HOME/llama.cpp/vendor/sheredom/subprocess.h" <<'PYEOF'
import sys
path = sys.argv[1]
try:
    with open(path, "r") as fh:
        content = fh.read()

    old = """#else
#if defined(__APPLE__) && defined(__clang__)
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
#endif
    posix_error = posix_spawn_file_actions_addchdir_np(&actions, process_cwd);"""

    new = """#elif defined(__ANDROID__) || defined(__BIONIC__)
    /* vydra-termux-deploy patch: Android Bionic lacks
     * posix_spawn_file_actions_addchdir[_np]. Skip cwd-changing
     * rather than fail to build. */
    posix_error = 0;
#else
#if defined(__APPLE__) && defined(__clang__)
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
#endif
    posix_error = posix_spawn_file_actions_addchdir_np(&actions, process_cwd);"""

    if old not in content:
        print("⚠️ WARN: Target text tidak ditemukan. Mungkin file sudah dipatch atau struktur upstream berubah.")
        sys.exit(0)

    content = content.replace(old, new, 1)
    with open(path, "w") as fh:
        fh.write(content)
    print("✅ subprocess.h berhasil dipatch untuk Android Bionic!")
except FileNotFoundError:
    print("❌ File subprocess.h tidak ditemukan. Pastikan path benar.")
PYEOF
```

Script-nya aman: kalau pola source udah berubah atau filenya udah dipatch, dia cuma **warning** terus keluar (gak bikin build gagal).

**3) Build** seperti biasa, misal `cmake --build . -j`.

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
"""
Mode Lari - Hands-free assistant untuk lari / olahraga.
Terpisah dari main.py agar modular dan tidak mengganggu alur sistem utama.
"""
import os
import re
import sys
import time
import subprocess
from datetime import datetime
from rich.console import Console
from rich.panel import Panel

console = Console()

def _bersihkan_lisan(teks):
    """
    Membersihkan tag, formatting markdown, dan emoji dari teks
    agar ucapan TTS alami dan tidak membaca simbol kode.
    """
    if not teks:
        return ""
    t = re.sub(r"\[(PEMBUKA|INTI|DETAIL|KESIMPULAN|PENUTUP|SISTEM|CATATAN)\]", "", teks, flags=re.I)
    t = re.sub(r"```.*?```", "", t, flags=re.S)
    t = re.sub(r"`.*?`", "", t)
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"[#*_>|~]", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    # Batasi maksimal 2-3 kalimat pertama agar tidak kepanjangan saat lari
    parts = re.split(r"(?<=[.!?])\s+", t)
    return " ".join(parts[:2]).strip()

def bicara(teks):
    """
    Mengucapkan teks menggunakan termux-tts-speak dalam bahasa Indonesia.
    Aman dari error dan timeout.
    """
    t = _bersihkan_lisan(teks)
    if not t:
        return

    # Batasi panjang TTS agar tidak timeout (termux-tts-speak terbatas ~20 detik)
    t = t[:180] + ("..." if len(t) > 180 else "")

    ringkas = t[:45] + ("..." if len(t) > 45 else "")
    console.print(f"[yellow]🔊 Mengucapkan: {ringkas}[/yellow]")
    
    try:
        # Non-blocking: jangan nunggu TTS selesai biar loop lari tidak hang
        proc = subprocess.Popen(
            ["termux-tts-speak", "-l", "id", t],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
    except FileNotFoundError:
        console.print("[dim red]⚠️ termux-tts-speak tidak ditemukan. Pastikan Termux:API terpasang.[/dim red]")
    except Exception as e:
        console.print(f"[dim red]⚠️ TTS error: {e}[/dim red]")

def run_lari_mode(registry, session):
    """
    Loop utama mode lari hands-free:
    dengar -> transkrip -> eksekusi aksi / LLM -> TTS -> ulang
    """
    from providers.whisper import whisper_provider

    console.print(Panel(
        "[bold green]🏃 MODE LARI AKTIF[/bold green]\n"
        "• Bilang [yellow]cukup / stop / berhenti[/yellow] untuk keluar.\n"
        "• Bilang [cyan]jam berapa / jarak / aqi / putar musik[/cyan] untuk kontrol instan.\n"
        "• Pertanyaan lain akan dijawab singkat oleh asisten lari.",
        border_style="green"
    ))

    bicara("Mode lari aktif. Katakan stop atau cukup kapan saja untuk selesai.")

    # Daftar filter halusinasi audio kosong Whisper
    halusinasi_mic = [
        "terima kasih kerana menonton",
        "terima kasih telah menonton",
        "terima kasih sudah menonton",
        "selamat menonton",
        "jangan lupa subscribe",
        "terima kasih banyak",
        "terima kasih",
        "subtitles by",
        "diterjemahkan oleh",
        "see you next time",
        "thank you for watching",
        "bye bye",
        "sampai jumpa",
    ]

    def is_halusinasi(teks):
        """Deteksi output Whisper yang justru bunyi latar / non-ucapan."""
        low = teks.lower().strip()
        if not low or len(low) < 2:
            return True
        for h in halusinasi_mic:
            if h in low:
                return True
        # Deteksi kata yang diulang berulang (tanda klasik halusinasi Whisper pada noise)
        kata = low.split()
        if len(kata) >= 4:
            from collections import Counter
            c = Counter(kata)
            if c.most_common(1)[0][1] / len(kata) > 0.4:
                return True
        return False

    stop_words_exact = {"cukup", "sudah", "udah", "stop", "berhenti", "selesai", "keluar"}
    stop_phrases = (
        "udah dulu", "sudah dulu", "stop lari", "cukup dulu",
        "selesai lari", "keluar mode lari", "matikan mode lari",
        "berhenti lari", "udahan dulu"
    )

    rekam_script = os.path.expanduser("~/mesin/tools/rekam_vad.py")

    try:
        while True:
            console.print("\n[cyan]🎧 Mendengarkan...[/cyan]")
            
            # 1. Rekam suara via VAD
            wav_path = None
            try:
                result = subprocess.run(
                    ["/data/data/com.termux/files/usr/bin/python3", rekam_script],
                    capture_output=True,
                    text=True,
                    timeout=45
                )
                wav_path = result.stdout.strip()
                if result.stderr.strip():
                    console.print(f"[dim]🔧 VAD: {result.stderr.strip().replace(chr(10), ' | ')}[/dim]")
            except subprocess.TimeoutExpired:
                console.print("[dim]⏱️ Waktu dengar habis, mencoba lagi...[/dim]")
                continue
            except Exception as e:
                console.print(f"[red]❌ Error rekam: {e}[/red]")
                time.sleep(1)
                continue

            # Jika tidak ada suara terdeteksi dalam jendela waktu
            if not wav_path or not os.path.exists(wav_path):
                # Tidak ada suara — lanjut mendengarkan lagi, jangan pakai fallback STT Android
                # biar tidak tertangkap bunyi latar sebagai perintah
                continue
            else:
                # 2. Transkripsi dengan Whisper
                try:
                    teks = whisper_provider.transcribe(wav_path)
                except Exception as e:
                    console.print(f"[dim red]⚠️ Gagal transkripsi: {e}[/dim red]")
                    teks = None
                finally:
                    # Bersihkan file rekaman audio sementara agar memori HP tidak penuh
                    if wav_path and os.path.exists(wav_path):
                        try:
                            os.remove(wav_path)
                        except Exception:
                            pass

                # Whisper tidak tersedia / gagal → fallback ke termux-speech-to-text
                if not teks or not teks.strip():
                    try:
                        from tools.stt_tools import stt_listen
                        teks_stt = stt_listen(language="id-ID", timeout=20)
                    except Exception as e:
                        console.print(f"[dim red]⚠️ STT fallback gagal: {e}[/dim red]")
                        teks_stt = None
                    if not teks_stt or teks_stt.startswith("[Error") or teks_stt.startswith("[STT]"):
                        continue
                    teks = teks_stt

            if not teks or not teks.strip():
                continue

            teks_bersih = teks.strip()
            low = teks_bersih.lower()

            # Normalisasi tanda baca untuk pencocokan perintah yang akurat
            clean_cmd = re.sub(r"[^\w\s]", "", low).strip()

            # Skip output Whisper yang justru halusinasi pada bunyi latar / non-ucapan
            if is_halusinasi(teks_bersih):
                continue

            # Abaikan ucapan terlalu pendek (bukan perintah) — Whisper suka tebak kata acak dari napas/larian
            is_stop = clean_cmd in stop_words_exact or any(p in clean_cmd for p in stop_phrases)
            if not is_stop and len(teks_bersih) < 4:
                continue

            console.print(f"[bold cyan]🗣️ Anda:[/bold cyan] {teks_bersih}")

            # ── GPS: update total perjalanan otomatis setiap ada ucapan ──
            try:
                from tools.kalkulator import get_current_location, update_total_perjalanan
                loc = get_current_location()
                if isinstance(loc, dict) and "latitude" in loc and "longitude" in loc:
                    update_total_perjalanan(float(loc["latitude"]), float(loc["longitude"]))
            except Exception:
                pass

            # ── 1. CEK PERINTAH STOP ──
            if clean_cmd in stop_words_exact or any(phrase in clean_cmd for phrase in stop_phrases):
                # Unload model biar RAM longgar setelah selesai lari
                try:
                    subprocess.run(
                        ["curl", "-s", "-X", "POST", "http://127.0.0.1:8080/models/unload",
                         "-H", "Content-Type: application/json",
                         "-d", "{\"model\":\"Qwen_Qwen3-4B-Instruct-2507-Q4_0\"}"],
                        capture_output=True, timeout=10
                    )
                except Exception:
                    pass
                bicara("Oke, mode lari selesai. Istirahat yang cukup dan tetap semangat, Bro!")
                console.print("[yellow]🏁 Mode lari selesai.[/yellow]")
                break

            # ── 2. CEK WAKTU / JAM ──
            if any(w in clean_cmd for w in ["jam berapa", "pukul berapa", "waktu sekarang", "sekarang jam", "cek jam", "cek waktu"]):
                now = datetime.now()
                menit_str = f"lewat {now.minute} menit" if now.minute > 0 else "tepat"
                bicara(f"Sekarang jam {now.hour} {menit_str}.")
                continue

            # ── 3. CEK JARAK / TRACKING ──
            if any(w in clean_cmd for w in ["jarak", "berapa km", "berapa kilo", "total perjalanan", "jarak tempuh", "sudah jalan berapa"]):
                try:
                    from tools.kalkulator import _load_trip_total
                    total = _load_trip_total()
                    if total > 0.01:
                        total_text = f"{total:.2f}".replace(".", " koma ")
                        bicara(f"Total jarak perjalanan saat ini {total_text} kilometer.")
                    else:
                        bicara("Jarak tempuh saat ini masih di bawah 0 koma 1 kilometer.")
                except Exception:
                    bicara("Belum ada data jarak perjalanan yang tercatat.")
                continue

            # ── 4. CEK AQI / KUALITAS UDARA ──
            if any(w in clean_cmd for w in ["aqi", "kualitas udara", "polusi", "kondisi udara", "cuaca udara"]):
                try:
                    from tools.aqi_checker import cek_aqi_lokal
                    data_aqi = cek_aqi_lokal()
                    if data_aqi and str(data_aqi.get("aqi", "?")) != "?":
                        aqi_val = data_aqi.get("aqi")
                        kategori = data_aqi.get("kategori", "")
                        saran = data_aqi.get("saran", "")
                        bicara(f"AQI saat ini {aqi_val}, kategori {kategori}. {saran}")
                    else:
                        bicara("Gagal mengambil data kualitas udara saat ini.")
                except Exception as e:
                    bicara("Gagal memeriksa kualitas udara.")
                continue

            # ── 4b. CEK JURNAL / CATAT ──
            if any(w in clean_cmd for w in ["catat", "jurnal", "ingat"]):
                try:
                    from core.memory_manager import add_memory
                    import datetime as _dt
                    add_memory("jurnal", _dt.datetime.now().strftime("%Y-%m-%d %H:%M"), teks_bersih)
                    console.print("[green]📓 Tercatat.[/green]")
                    bicara("Tercatat.")
                except Exception:
                    bicara("Gagal mencatat.")
                continue

            # ── 5. KONTROL MUSIK (CMUS DENGAN FALLBACK FFPLAY) ──
            musik_keywords = (
                "putar musik", "mainkan lagu", "putar lagu", "mainkan musik",
                "next", "pause", "jeda", "prev", "stop musik", "shuffle",
                "ganti lagu", "lagu berikutnya", "lagu"
            )
            if any(w in clean_cmd for w in musik_keywords):
                try:
                    from tools.dj_cmus import play_gothic_metal as cmus_play, cmus_control
                    
                    if "next" in clean_cmd or "ganti lagu" in clean_cmd or "lagu berikutnya" in clean_cmd:
                        res = cmus_control("next")
                        bicara("Lagu berikutnya.")
                    elif "pause" in clean_cmd or "jeda" in clean_cmd:
                        res = cmus_control("pause")
                        bicara("Musik dijeda.")
                    elif "prev" in clean_cmd or "lagu sebelumnya" in clean_cmd:
                        res = cmus_control("prev")
                        bicara("Kembali ke lagu sebelumnya.")
                    elif "stop musik" in clean_cmd or "matikan lagu" in clean_cmd:
                        res = cmus_control("stop")
                        bicara("Musik dihentikan.")
                    elif "shuffle" in clean_cmd or "acak lagu" in clean_cmd:
                        res = cmus_control("shuffle")
                        bicara("Mode acak lagu diaktifkan.")
                    else:
                        # Putar lagu baru dengan keyword jika ada
                        clean_keyword = clean_cmd
                        for prefix in ["putar musik", "mainkan lagu", "putar lagu", "mainkan musik", "musik", "lagu"]:
                            clean_keyword = clean_keyword.replace(prefix, "")
                        clean_keyword = clean_keyword.strip()

                        hasil_cmus = cmus_play(keyword=clean_keyword if clean_keyword else None)
                        if "belum aktif" in hasil_cmus:
                            # Fallback ke ffplay jika cmus belum dinyalakan
                            from tools.dj_offline import play_gothic_metal as ffplay_play
                            hasil_ffplay = ffplay_play(keyword=clean_keyword if clean_keyword else None)
                            if "Memutar" in hasil_ffplay:
                                bicara(f"Memutar musik {clean_keyword if clean_keyword else ''}.")
                            else:
                                bicara("Folder musik masih kosong.")
                        elif "tidak ditemukan" in hasil_cmus:
                            bicara(f"Lagu {clean_keyword} tidak ditemukan.")
                        elif "kosong" in hasil_cmus:
                            bicara("Folder musik masih kosong.")
                        else:
                            bicara("Oke, memutar musik.")
                except Exception as e:
                    bicara(f"Gagal memutar musik: {e}")
                continue

            # ── 6. CEK LOKASI SAAT INI ──
            if any(w in clean_cmd for w in ["lokasi saya", "di mana saya", "dimana saya", "posisi sekarang", "posisi saya", "lagi dimana"]):
                try:
                    from tools.kalkulator import get_current_location, cari_nama_daerah
                    loc = get_current_location()
                    if loc and "latitude" in loc and "longitude" in loc:
                        lat, lon = float(loc["latitude"]), float(loc["longitude"])
                        nama = cari_nama_daerah(lat, lon)
                        if nama and not nama.startswith("Error"):
                            bicara(f"Kamu sedang berada di sekitar {nama}.")
                        else:
                            bicara(f"Posisi koordinat saat ini di {lat:.3f}, {lon:.3f}.")
                    else:
                        bicara("Sinyal lokasi belum terkunci.")
                except Exception:
                    bicara("Belum dapat menentukan lokasi saat ini.")
                continue

            # ── 7. ASISTEN & TEMAN LARI (LLM) ──
            try:
                session.add("user", teks_bersih)
                recent_messages = session.get_messages()[-3:]

                answer = registry.execute(
                    "llm",
                    {
                        "messages": recent_messages,
                        "system_prompt": (
                            "Kamu adalah asisten dan teman lari cerdas yang menemani pengguna berolahraga. "
                            "Jawab santai, ramah, memotivasi, dan sangat ringkas (maksimal 1 kalimat). "

                            "Jangan menggunakan format markdown, tanda bintang, atau bullet points karena "
                            "jawabanmu akan dibacakan langsung lewat audio suara."
                        ),
                        "rag_context": "",
                        "tier": "lari"
                    }
                )

                if answer:
                    # Hindari jawaban panjang / markdown (tabel, #, **) yang tidak enak didengar saat lari
                    is_markdown = any(s in answer for s in ["# ", "**", "| ", "---", "1. ", "2. "])
                    if is_markdown or len(answer) > 120:
                        answer = "Maaf, ngomongnya terlalu panjang. Coba bilang lagi."
                    console.print(f"[green]💬 Asisten:[/green] {answer}")
                    bicara(answer)
                    session.add("assistant", answer)

            except Exception as e:
                console.print(f"[red]❌ Error asisten: {e}[/red]")
                bicara("Maaf, terjadi gangguan saat memproses ucapanmu.")

    except KeyboardInterrupt:
        # Unload model biar RAM longgar
        try:
            subprocess.run(
                ["curl", "-s", "-X", "POST", "http://127.0.0.1:8080/models/unload",
                 "-H", "Content-Type: application/json",
                 "-d", "{\"model\":\"Qwen_Qwen3-4B-Instruct-2507-Q4_0\"}"],
                capture_output=True, timeout=10
            )
        except Exception:
            pass
        bicara("Mode lari dihentikan. Sampai jumpa!")
        console.print("\n[yellow]🏁 Mode lari dihentikan pengguna.[/yellow]")

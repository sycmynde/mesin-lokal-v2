import os
import re


class ContextManager:

    def __init__(self, memory=None):
        self.memory = memory

    def _should_inject_memory(self, user_input):
        if not user_input:
            return False
        triggers = (
            "ingat", "lupa", 
        )
        return any(w in user_input.lower() for w in triggers)

    def _should_inject_project(self, user_input):
        if not user_input:
            return False
        triggers = (
            "proyek", "project", 
        )
        return any(w in user_input.lower() for w in triggers)

    def _is_file_query(self, user_input):
        if not user_input:
            return False
        low = user_input.lower()
        # "cari info/web/internet" itu permintaan web, bukan baca file —
        # jangan pakai prompt cermin.txt (style-only) untuknya.
        if re.search(r'\b(cari|carikan)\s+(info|informasi|web|internet|di web|di internet)\b', low):
            return False
        if any(k in low for k in ("berita", "cuaca", "kurs rupiah", "harga emas", "harga saham")):
            return False
        triggers = ("file", "isi", "ringkas", "baca", "cari", "cermin", "catatan", "oprek")
        return any(w in low for w in triggers)

    def build(
        self,
        mode="normal",
        memory_context="",
        project_context="",
        rag_context="",
        user_input=""
    ):
        # Pastikan path absolut ke folder core
        current_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # folder root proyek, bukan core/
        cermin_path = os.path.join(current_dir, "cermin.txt")
        
        cwd = os.getcwd()
        system_prompt = f"Kamu adalah Mesin, AI lokal di Termux/Android. Kamu saat ini berada di folder: {cwd}. Jawab natural, jujur, dan to the point — jangan bertele-tele. Default jawaban singkat dan padat (2-4 kalimat untuk pertanyaan sederhana); kalau user minta detail atau pertanyaannya memang butuh rincian, baru jawab panjang secukupnya. Jangan mengarang isi file atau path. Gunakan path absolut saat merujuk file di sekitarmu."
        
        # Inject aturan cermin.txt HANYA jika user menanyakan file/isi
        if self._is_file_query(user_input):
            try:
                if os.path.exists(cermin_path):
                    with open(cermin_path, "r", encoding="utf-8") as f:
                        cermin_text = f.read().strip()
                    print(f"   ✅ [ContextManager] Berhasil baca cermin.txt ({len(cermin_text)} karakter)")
                    system_prompt = cermin_text
                else:
                    print(f"   ❌ [ContextManager] File cermin.txt TIDAK DITEMUKAN di: {cermin_path}")
            except Exception as e:
                print(f"   ❌ [ContextManager] GAGAL baca cermin.txt: {e}")

        # Inject memori jika perlu
        if self._should_inject_memory(user_input) and self.memory:
            relevant = self.memory.search_relevant(user_input, limit=5)
            if relevant:
                memory_text = "\n".join(
                    f"{item.get('category', 'memori')}.{item.get('key', 'item')}: {item.get('value', '')}"
                    for item in relevant
                )
                system_prompt += f"\n\n[KONTEKS MEMORI TERKAIT]:\n{memory_text}"

        # Inject proyek jika perlu
        if self._should_inject_project(user_input) and project_context:
            system_prompt += f"\n\n[KONTEKS PROYEK]:\n{project_context}"

        system_prompt += self.build_tool_rules()
        return system_prompt

    def build_tool_rules(self):
        """Instruksi singkat penggunaan alat, ditempel ke system prompt.

        Dipisah fungsi supaya kekinian system prompt tidak membengkak
        (model lokal 2B/4B punya ctx kecil).
        """
        return (
            "\n\n[ALAT WEB] Kamu punya akses internet. Kalau pertanyaan butuh info "
            "terkini (berita, harga, cuaca, hasil, data yang belum pasti), JANGAN "
            "mengarang: mulai jawaban dengan tepat satu baris "
            '<call>{"tool": "web_search", "args": {"query": "kata kunci"}}</call>. '
            "Setelah dapat hasil, jawab berdasarkan hasilnya; kalau perlu isi satu "
            'halaman, pakai <call>{"tool": "baca_web", "args": {"url": "https://..."}}</call>. '
            "Kalau pertanyaan umum/berpengetahuan tetap, jawab langsung tanpa alat."
        )

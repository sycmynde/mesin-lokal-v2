#!/data/data/com.termux/files/usr/bin/bash

# 1. BAJAK VARIABEL DARI LUAR SEBELUM JANGKAR DIJALANKAN
export MODEL_PATH="$HOME/models/Qwen3.8-2B-Uncensored-Q4_K_M"

# 2. PASTIKAN SYMLINK QWEN KE LLAMA SUDAH ADA (untuk startmesin.sh)
ln -sf ~/models/Qwen3.8-2B-Uncensored-Q4_K_M ~/models/Qwen3.8-2B-Uncensored-Q4_K_M 2>/dev/null

# 3. JALANKAN JANGKAR ASLI (TIDAK DIUBAH SAMA SEKALI)
bash ~/mesin/start_mesin.sh

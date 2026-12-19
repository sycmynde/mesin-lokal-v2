#!/bin/bash

# ============================================
#  LOAD CLOUD API KEYS
# ============================================
if [ -f "$HOME/mesin/.env" ]; then
    set -a
    . "$HOME/mesin/.env"
    set +a
    echo "☁️ Cloud API environment: loaded"
else
    echo "⚠️ .env tidak ditemukan — Cloud fallback mungkin tidak aktif"
fi


export LLAMA_SERVER="/data/data/com.termux/files/home/llama.cpp/bin/llama-server"
export LD_LIBRARY_PATH=""
export MODELS_DIR="/data/data/com.termux/files/home/models"
export PORT="8080"
export LOG_DIR="/data/data/com.termux/files/home/mesin/logs"
export LOG_FILE="$LOG_DIR/llama.log"

mkdir -p "$LOG_DIR"

# ── Preset selection ──────────────────────────────────────────────────────
# Usage: ./start_mesin.sh [fast|smart]  (default: smart)
MODE="${1:-smart}"

case "$MODE" in
  fast)
    # ⚡ FAST: 2B Q4, no reasoning, low ctx, minimal RAM
    MODEL_ALIAS="Qwen3.8-2B-Uncensored-Q4_K_M"
    CTX=2048
    BATCH=256
    THREADS=4
    REASONING="off"
    REASONING_EFFORT="low"
    TEMP=0.4
    TOP_P=0.9
    MIN_P=0.05
    echo "⚡ MODE: FAST (2B Q4, no reasoning, ctx=2048)"
    ;;
  smart)
    # 🧠 SMART: 4B Instruct (lebih mampu + grounding web lebih baik), ctx=4096
    # Kalau RAM ketat / mau cepat: pakai "fast" (2B).
    MODEL_ALIAS="Qwen_Qwen3-4B-Instruct-2507-Q4_0"
    CTX=4096
    BATCH=256
    THREADS=4
    REASONING="on"
    REASONING_EFFORT="medium"
    TEMP=0.4
    TOP_P=0.9
    MIN_P=0.05
    echo "🧠 MODE: SMART (4B Instruct, ctx=4096)"
    ;;
  *)
    echo "❌ Mode tidak dikenal: $MODE"
    echo "   Pilihan: fast | smart"
    exit 1
    ;;
esac

echo "╔══════════════════════════════════════╗"
echo "║   🚀 MESIN AI | Router Mode (2B-9B) - Hermes Friendly            ║"
echo "╠══════════════════════════════════════╣"
echo "║  Models Dir : $MODELS_DIR                                      ║"
echo "║  Model      : $MODEL_ALIAS"
echo "║  Ctx        : $CTX | Batch: $BATCH | KV: q4_0 | Flash-attn: on              ║"
echo "║  Reasoning  : $REASONING ($REASONING_EFFORT) | Temp: $TEMP | Threads: $THREADS"
echo "╚══════════════════════════════════════╝"
echo ""

pkill -9 -f llama-server 2>/dev/null
sleep 2


"$LLAMA_SERVER" \
  --models-dir "$MODELS_DIR" \
  --alias "$MODEL_ALIAS" \
  -c "$CTX" \
  -b "$BATCH" \
  -ctk q4_0 \
  -ctv q4_0 \
  --repeat-penalty 1.15 \
  --repeat-last-n 64 \
  --load-mode mmap \
  --flash-attn on \
  --port "$PORT" \
  --host 127.0.0.1 \
  --threads "$THREADS" \
  --jinja \
  --reasoning "$REASONING" --reasoning-effort "$REASONING_EFFORT" \
  --temp "$TEMP" --top-p "$TOP_P" --min-p "$MIN_P" \
  > "$LOG_FILE" 2>&1 &

SERVER_PID=$!
echo "⏳ Loading router (PID: $SERVER_PID)..."

READY=0
for i in {1..30}; do
  if ! kill -0 $SERVER_PID 2>/dev/null; then
    echo "❌ Server mati. Log:"
    tail -20 "$LOG_FILE"
    exit 1
  fi
  if curl -s http://127.0.0.1:$PORT/models 2>/dev/null | grep -q '"id"'; then
    READY=1
    break
  fi
  sleep 1
done

if [ $READY -eq 0 ]; then
  echo "❌ Timeout. Log:"
  tail -20 "$LOG_FILE"
  exit 1
fi

echo "✅ Router Siap! http://127.0.0.1:$PORT"
echo ""
echo "📋 Model terdeteksi:"
curl -s http://127.0.0.1:$PORT/models | python3 -c "
import sys, json
try:
    data = json.load(sys.stdin)
    for m in data.get('data', []):
        print(f'   ✅ {m[\"id\"]}')
except: pass
"
echo ""
# JANGAN auto-load model berat di startup — biarkan main.py lazy-load saat butuh
echo "⏳ Model akan di-load otomatis saat dibutuhkan (lazy load)."
echo ""

# ── Lightpanda CDP server ────────────────────────────────────────────────
# DEFAULT DISABLE (hemat RAM di device 8GB). Nyalain lagi: MESIN_LIGHTPANDA=1 bash start_mesin.sh
if [ "${MESIN_LIGHTPANDA:-0}" != "1" ]; then
  echo "⏹️  Lightpanda CDP di-disable (hemat RAM). Aktifkan: MESIN_LIGHTPANDA=1 bash start_mesin.sh"
elif command -v lightpanda-serve >/dev/null 2>&1; then
  pkill -9 -f lightpanda-serve 2>/dev/null; sleep 1
  export LIGHTPANDA_DISABLE_TELEMETRY=true
  LP_CA_PATH="/data/data/com.termux/files/usr/etc/tls"
  nohup lightpanda-serve --host 127.0.0.1 --port 9222 --ca-path "$LP_CA_PATH" > "$LOG_DIR/lightpanda.log" 2>&1 &
  LIGHTPANDA_PID=$!
  echo "⏳ Lightpanda CDP (PID: $LIGHTPANDA_PID)..."
  LP_READY=0
  for i in $(seq 1 30); do
    if curl -s http://127.0.0.1:9222/json/version 2>/dev/null | grep -q 'Browser'; then
      LP_READY=1; break
    fi
    if ! kill -0 $LIGHTPANDA_PID 2>/dev/null; then
      echo "❌ Lightpanda mati. Log:"; tail -20 "$LOG_DIR/lightpanda.log"; break
    fi
    sleep 1
  done
  if [ $LP_READY -eq 1 ]; then echo "✅ Lightpanda CDP siap ws://127.0.0.1:9222"; else echo "⚠️ Lightpanda CDP tidak siap (lanjut tanpa browser render)"; fi
else
  echo "⚠️ lightpanda-serve tidak ditemukan — browser render tidak aktif"
fi

cd /data/data/com.termux/files/home/mesin
PYTHONPATH=/data/data/com.termux/files/home/mesin /data/data/com.termux/files/usr/bin/python3.14 -c "import yaml" 2>/dev/null || PYTHONPATH=/data/data/com.termux/files/home/mesin /data/data/com.termux/files/usr/bin/python3.14 -m pip install --user pyyaml >/dev/null 2>&1 || true
PYTHONPATH=/data/data/com.termux/files/home/mesin /data/data/com.termux/files/usr/bin/python3.14 main.py

echo "🛑 Menghentikan llama-server..."
kill "$SERVER_PID" 2>/dev/null || true
wait "$SERVER_PID" 2>/dev/null || true

if [ -n "${LIGHTPANDA_PID:-}" ]; then
  echo "🛑 Menghentikan lightpanda-serve..."
  kill "$LIGHTPANDA_PID" 2>/dev/null || true
  wait "$LIGHTPANDA_PID" 2>/dev/null || true
fi

echo "✅ Selesai."
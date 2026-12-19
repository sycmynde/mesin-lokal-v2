#!/bin/bash
# Satu tempat saja untuk nyalakan llama-server lokal buat Hermes.
# Flag-nya sama persis dengan /mesin/start_mesin.sh (terbukti tidak OOM di perangkat ini).
# Jangan nyalakan llama-server dengan flag lain (ctx/batch/ngl lebih besar = OOM).
set -u

export LLAMA_SERVER="$HOME/llama.cpp/build/bin/llama-server"
export MODELS_DIR="$HOME/models"
export MODEL="Qwen3.8-2B-Uncensored-Q4_K_M"
export MODEL_NAME="Qwen3.8-2B-Uncensored-Q4_K_M"
export PORT="8080"
export LOG_DIR="$HOME/mesin/logs"
export LOG_FILE="$LOG_DIR/llama_server.log"

mkdir -p "$LOG_DIR"

# Jaga satu instance saja — dua server paralel = OOM pasti di RAM 7.4Gi
pkill -9 -f llama-server 2>/dev/null
sleep 2

"$LLAMA_SERVER" \
  --models-dir "$MODELS_DIR" \
  -c 2048 \
  -b 512 \
  -ctk q4_0 \
  -ctv q4_0 \
  --repeat-penalty 1.15 \
  --repeat-last-n 64 \
  --load-mode mmap \
  --flash-attn on \
  --port "$PORT" \
  --host 127.0.0.1 \
  --threads 4 \
  --jinja \
  --reasoning on \
  --reasoning-effort medium \
  > "$LOG_FILE" 2>&1 &

SERVER_PID=$!
echo "⏳ Memulai llama-server (PID: $SERVER_PID) ..."

READY=0
for i in {1..40}; do
  if ! kill -0 "$SERVER_PID" 2>/dev/null; then
    echo "❌ Server mati. Log terbaru:"
    tail -20 "$LOG_FILE"
    exit 1
  fi
  if curl -s "http://127.0.0.1:$PORT/models" 2>/dev/null | grep -q '"id"'; then
    READY=1
    break
  fi
  sleep 1
done

if [ "$READY" -eq 0 ]; then
  echo "❌ Timeout menunggu siap. Log:"
  tail -30 "$LOG_FILE"
  exit 1
fi

echo "✅ llama-server siap: http://127.0.0.1:$PORT"
echo "📋 Memuat model: $MODEL_NAME ..."
curl -s -X POST "http://127.0.0.1:$PORT/models/load" -H "Content-Type: application/json" -d "{\"model\":\"$MODEL_NAME\"}" >/dev/null 2>&1
echo "✅ Model $MODEL_NAME siap."
echo ""
echo "💾 RAM sekarang:"
free -h | head -2

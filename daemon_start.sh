#!/bin/bash
# daemon_start.sh — start the mesin AI machine cleanly and persistently
DIR="/data/data/com.termux/files/home/mesin"
cd "$DIR" || { echo "cannot cd $DIR" >&2; exit 1; }
export HOME="/data/data/com.termux/files/home"
mkdir -p "$HOME/mesin/logs"

# stop any previous instance
pkill -9 -f llama-server 2>/dev/null
sleep 1

# 1) Router: llama-server (mmap, virtual RAM, port 8080)
nohup "$HOME"/llama.cpp/build/bin/llama-server \
  --models-dir "$HOME"/models \
  -c 2048 -b 512 -ctk q4_0 -ctv q4_0 \
  --repeat-penalty 1.15 --repeat-last-n 64 --load-mode mmap \
  --flash-attn auto --port 8080 --host 127.0.0.1 --threads 4 \
  --jinja --reasoning off > "$HOME/mesin/logs/llama_server.log" 2>&1 &
SRV=$!

# 2) wait for router ready (up to 30s)
READY=0
for i in $(seq 1 30); do
  if curl -s http://127.0.0.1:8080/models 2>/dev/null | grep -q '"id"'; then READY=1; break; fi
  sleep 1
done
if [ "$READY" -ne 1 ]; then
  echo "router failed to start:" >&2
  tail -30 "$HOME/mesin/logs/llama_server.log" >&2
  kill "$SRV" 2>/dev/null; exit 1
fi
echo "router up on 8080 (pid $SRV)"

# 4) load the default model
curl -s -X POST http://127.0.0.1:8080/models/load -H "Content-Type: application/json" -d '{"model":"Qwen_Qwen3-4B-Instruct-2507-Q4_0"}' > /dev/null 2>&1

# 5) Lightpanda CDP server (auto-jalan bareng AI)
if command -v lightpanda-serve >/dev/null 2>&1; then
  pkill -9 -f lightpanda-serve 2>/dev/null; sleep 1
  export LIGHTPANDA_DISABLE_TELEMETRY=true
  LP_CA_PATH="/data/data/com.termux/files/usr/etc/tls"
  nohup lightpanda-serve --host 127.0.0.1 --port 9222 --ca-path "$LP_CA_PATH" > "$HOME/mesin/logs/lightpanda.log" 2>&1 &
  LP_PID=$!
  echo "⏳ Lightpanda CDP (PID: $LP_PID)..."
  LP_READY=0
  for i in $(seq 1 30); do
    if curl -s http://127.0.0.1:9222/json/version 2>/dev/null | grep -q 'Browser'; then LP_READY=1; break; fi
    if ! kill -0 $LP_PID 2>/dev/null; then echo "❌ Lightpanda mati. Log:"; tail -20 "$HOME/mesin/logs/lightpanda.log"; break; fi
    sleep 1
  done
  if [ $LP_READY -eq 1 ]; then echo "✅ Lightpanda CDP siap ws://127.0.0.1:9222"; else echo "⚠️ Lightpanda CDP tidak siap"; fi
else
  echo "⚠️ lightpanda-serve tidak ditemukan — browser render tidak aktif"
fi

# 6) REPL, kept-alive via a held-open stdin pipe
tail -f /dev/null | python3 main.py

if [ -n "${LP_PID:-}" ]; then
  echo "🛑 Menghentikan lightpanda-serve..."
  kill "$LP_PID" 2>/dev/null || true
  wait "$LP_PID" 2>/dev/null || true
fi

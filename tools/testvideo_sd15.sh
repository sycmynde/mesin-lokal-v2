#!/data/data/com.termux/files/usr/bin/bash
#
# testvideo_sd15.sh - generate video via SD 1.5 + AnimateDiff motion module
# Jalankan: bash testvideo_sd15.sh -p "prompt" [-o output.webp] [-W lebar] [-H tinggi] [--frames N]

MODEL_PATH="/data/data/com.termux/files/home/models/sd1.5-pruned-Q4_0.gguf"
VAE_PATH="/data/data/com.termux/files/home/models/vae-ft-mse-840000-ema-pruned.safetensors"
MOTION_MODULE="/data/data/com.termux/files/home/models/gambar/mm_sd15_v2.safetensors"

PROMPT="a cute ginger kitten blinking and moving its ears, realistic fur, soft daylight"
NEG="lowres, bad anatomy, bad hands, text, error, missing fingers, extra digit, fewer digits, cropped, worst quality, low quality, normal quality, jpeg artifacts, signature, watermark, username, blurry"
WIDTH=512
HEIGHT=512
STEPS=8
CFG=7.0
FPS=8
VIDEO_FRAMES=16
SEED=-12345
THREADS=2
OUTPUT_FILE="hasil_video_sd15.webp"

while [[ $# -gt 0 ]]; do
  case "$1" in
    -p) PROMPT="$2"; shift 2 ;;
    -o) OUTPUT_FILE="$2"; shift 2 ;;
    -W) WIDTH="$2"; shift 2 ;;
    -H) HEIGHT="$2"; shift 2 ;;
    --steps) STEPS="$2"; shift 2 ;;
    --cfg-scale) CFG="$2"; shift 2 ;;
    --fps) FPS="$2"; shift 2 ;;
    --frames) VIDEO_FRAMES="$2"; shift 2 ;;
    --seed) SEED="$2"; shift 2 ;;
    --threads) THREADS="$2"; shift 2 ;;
    -m) MODEL_PATH="$2"; shift 2 ;;
    --vae) VAE_PATH="$2"; shift 2 ;;
    --motion-module) MOTION_MODULE="$2"; shift 2 ;;
    *) shift ;;
  esac
done

if [ -z "$PROMPT" ]; then
  echo "❌ ERROR: Prompt kosong!"
  echo "Cara pakai: $0 -p 'deskripsi video dalam bahasa inggris' [-o output.webp] [--frames 16]"
  exit 1
fi

SD_DIR="/data/data/com.termux/files/home/stable-diffusion.cpp/bin"
cd "$SD_DIR" || { echo "❌ Folder SD-CPP tidak ditemukan di $SD_DIR!"; exit 1; }

if [ ! -f "$MODEL_PATH" ] || [ ! -f "$VAE_PATH" ] || [ ! -f "$MOTION_MODULE" ]; then
  echo "❌ ERROR: Model tidak lengkap!"
  ls -lh "$MODEL_PATH" "$VAE_PATH" "$MOTION_MODULE" 2>&1
  exit 1
fi

LOG="/data/data/com.termux/files/home/mesin/logs/video_sd15.log"
mkdir -p /data/data/com.termux/files/home/mesin/logs

echo "🎬 [START] Generating video (SD 1.5 + AnimateDiff): $PROMPT" >> "$LOG"
echo "-------------------------------------------------------" >> "$LOG"

./sd-cli -M vid_gen \
  -m "$MODEL_PATH" \
  --vae "$VAE_PATH" \
  --motion-module "$MOTION_MODULE" \
  --offload-to-cpu \
  --vae-tiling \
  --clip-on-cpu \
  --video-frames "$VIDEO_FRAMES" \
  --fps "$FPS" \
  --cfg-scale "$CFG" \
  --steps "$STEPS" \
  -W "$WIDTH" -H "$HEIGHT" \
  --seed "$SEED" \
  --threads "$THREADS" \
  -p "$PROMPT" \
  -n "$NEG" \
  -o "$OUTPUT_FILE" >> "$LOG" 2>&1

EXIT_CODE=$?

if [ $EXIT_CODE -eq 0 ]; then
  echo "✅ SUCCESS: Video tersimpan di $OUTPUT_FILE" | tee -a "$LOG"
else
  echo "❌ FAILED: Error code $EXIT_CODE. Cek log di $LOG" | tee -a "$LOG"
fi

exit $EXIT_CODE

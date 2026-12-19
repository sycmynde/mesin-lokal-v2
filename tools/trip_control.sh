#!/data/data/com.termux/files/usr/bin/bash

MESIN="$HOME/mesin"
PIDFILE="$MESIN/nav/.trip_tracker.pid"
LOG="$MESIN/nav/.trip_tracker.log"

case "$1" in

start)
    # Pastikan hanya satu loop: matikan orphan/dobel dulu, lalu mulai fresh.
    pkill -f "tools/trip_tracker.sh$" 2>/dev/null
    sleep 1

    cd "$MESIN" || exit 1

    if command -v termux-wake-lock >/dev/null 2>&1; then
        if termux-wake-lock 2>/dev/null; then
            echo "🔅 Wake lock aktif (layar boleh mati)."
        else
            echo "⚠️ Wake lock gagal aktif."
        fi
    fi

    nohup env PYTHONPATH="$MESIN" \
        "$MESIN/tools/trip_tracker.sh" \
        >> "$LOG" 2>&1 &

    PID=$!
    echo "$PID" > "$PIDFILE"

    echo "🚴 Trip Tracker dimulai."
    echo "   PID: $PID"
    ;;

stop)
    command -v termux-wake-unlock >/dev/null 2>&1 && termux-wake-unlock 2>/dev/null
    pkill -f "tools/trip_tracker.sh$" 2>/dev/null
    rm -f "$PIDFILE"
    echo "🛑 Trip Tracker dihentikan."
    ;;

status)
    if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
        echo "🟢 Trip Tracker aktif (PID $(cat "$PIDFILE"))"
    else
        echo "⚪ Trip Tracker tidak aktif."
    fi
    ;;

*)
    echo "Pakai: $0 {start|stop|status}"
    ;;
esac

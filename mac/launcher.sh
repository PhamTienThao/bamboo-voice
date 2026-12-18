#!/bin/bash
# BAMBOO Voice (macOS) - trinh khoi dong nam trong "BAMBOO Voice.app/Contents/MacOS"
# Lan dau: hoi cai dat -> mo Terminal chay install_mac.sh. Cac lan sau: chay may chu + mo cua so app.
export LANG="${LANG:-en_US.UTF-8}"
export PATH="/usr/bin:/bin:/usr/sbin:/sbin:/usr/local/bin:/opt/homebrew/bin:$PATH"

RES="$(cd "$(dirname "$0")/../Resources" && pwd)"
BUNDLE="$(cd "$RES/../.." && pwd)"
VER="$(cat "$RES/VERSION" 2>/dev/null || echo dev)"
APP="${OMNIVOICE_HOME:-$HOME/OmniVoice}"
PORT=8011
URL="http://127.0.0.1:$PORT"
PY="$APP/app/.venv/bin/python"

say_box() {  # $1 = noi dung, $2 = stop|caution|note
  osascript - "$1" "${2:-note}" >/dev/null 2>&1 <<'EOF'
on run argv
  set ic to note
  if item 2 of argv is "stop" then set ic to stop
  if item 2 of argv is "caution" then set ic to caution
  display dialog (item 1 of argv) with title "BAMBOO Voice" buttons {"OK"} default button 1 with icon ic
end run
EOF
}

ask_box() {  # $1 = noi dung, $2 = nut dong y -> tra ve 0 neu dong y
  local r
  r=$(osascript - "$1" "$2" 2>/dev/null <<'EOF'
on run argv
  try
    set d to display dialog (item 1 of argv) with title "BAMBOO Voice" buttons {"Để sau", (item 2 of argv)} default button 2 with icon note
    return button returned of d
  on error
    return ""
  end try
end run
EOF
)
  [ "$r" = "$2" ]
}

is_running() { curl -s -m 2 "$URL/api/ping" 2>/dev/null | grep -q "omnivoice-studio"; }

open_window() {
  local b exe
  for b in "Google Chrome" "Microsoft Edge" "Brave Browser" "Chromium" "Cốc Cốc" "CocCoc"; do
    for exe in "/Applications/$b.app/Contents/MacOS/$b" "$HOME/Applications/$b.app/Contents/MacOS/$b"; do
      if [ -x "$exe" ]; then
        nohup "$exe" --app="$URL" --user-data-dir="$APP/webview" --window-size=1440,920 \
          --disk-cache-size=52428800 --no-first-run --no-default-browser-check --disable-component-update >/dev/null 2>&1 &
        return
      fi
    done
  done
  open "$URL"
}

# 1) Dang chay roi -> chi mo lai cua so
if is_running; then open_window; exit 0; fi

# 2) Chi ho tro Mac chip Apple (M1, M2, M3, M4...)
if [ "$(sysctl -n hw.optional.arm64 2>/dev/null)" != "1" ]; then
  say_box "BAMBOO Voice cần máy Mac dùng chip Apple (M1, M2, M3, M4…).

Máy Mac chip Intel không chạy được vì thư viện AI (PyTorch) không còn hỗ trợ Mac Intel." stop
  exit 1
fi

# 3) Chua cai (hoac cai do dang) -> mo trinh cai dat trong Terminal
LOCK="$APP/setup/installing.pid"
if [ ! -f "$APP/models.ok" ] || [ ! -x "$PY" ]; then
  if [ -f "$LOCK" ] && kill -0 "$(cat "$LOCK" 2>/dev/null)" 2>/dev/null; then
    say_box "BAMBOO Voice đang được cài đặt trong cửa sổ Terminal.

Hãy chờ tới khi Terminal báo CÀI ĐẶT XONG, ứng dụng sẽ tự mở." note
    exit 0
  fi
  if ! ask_box "Chào mừng bạn đến với BAMBOO Voice $VER!

Lần đầu cần cài đặt thư viện AI và model giọng nói:
• Cần Internet, tải khoảng 8–10 GB, mất 15–40 phút.
• Ổ đĩa cần trống ít nhất 15 GB. Nên có RAM từ 16 GB.
• Dữ liệu (giọng, file tạo ra, model) nằm trong thư mục:
   $APP

Bấm \"Cài đặt\" để mở cửa sổ cài đặt (Terminal). Trong lúc chờ bạn vẫn dùng máy bình thường." "Cài đặt"; then
    exit 0
  fi
  mkdir -p "$APP/setup"
  cp -f "$RES/install_mac.sh" "$RES/download_models.py" "$APP/setup/"
  CMD="$APP/setup/Cai-dat-OmniVoice.command"
  {
    echo '#!/bin/bash'
    printf 'exec /bin/bash %q %q %q\n' "$APP/setup/install_mac.sh" "$APP" "$BUNDLE"
  } > "$CMD"
  chmod +x "$CMD" "$APP/setup/install_mac.sh"
  open -a Terminal "$CMD"
  exit 0
fi

# 4) Cap nhat ma nguon giao dien tu ban app moi (giu nguyen giong, file, model).
#    Chi chep khi ban trong app MOI HON ban dang cai (ban cai qua "Cap nhat tu GitHub" co the moi hon app).
ver_gt() { [ "$1" != "$2" ] && [ "$(printf '%s\n%s\n' "$1" "$2" | sort -V | tail -n 1)" = "$1" ]; }
CUR="$(cat "$APP/studio/.version" 2>/dev/null | tr -d '[:space:]')"
# (CUR >= 2.x la so phien ban cu thoi "OmniVoice Studio" -> luon thay bang ban BAMBOO Voice)
if [ ! -f "$APP/studio/server.py" ] || [ -z "$CUR" ] || [ "$VER" = "dev" ] || [ "${CUR%%.*}" -ge 2 ] 2>/dev/null || ver_gt "$VER" "$CUR"; then
  rm -rf "$APP/studio.new"
  cp -R "$RES/studio" "$APP/studio.new" && rm -rf "$APP/studio" && mv "$APP/studio.new" "$APP/studio"
  echo "$VER" > "$APP/studio/.version"
  cp -f "$RES/install_mac.sh" "$RES/download_models.py" "$APP/setup/" 2>/dev/null
fi

echo "$VER" > "$APP/launcher_version.txt" 2>/dev/null

# Ban cap nhat tu GitHub vua cai ma may chu khong chay -> chep studio.prev ve (quay lai ban truoc)
rollback_update() {
  [ -f "$APP/update_pending.json" ] && [ -f "$APP/studio.prev/server.py" ] || return 1
  rsync -a --exclude '__pycache__' "$APP/studio.prev/" "$APP/studio/" 2>/dev/null || cp -R "$APP/studio.prev/." "$APP/studio/"
  rm -f "$APP/update_pending.json"
  mkdir -p "$APP/update" && date > "$APP/update/rolled_back.txt"
  return 0
}

# 5) Chay may chu (an) roi doi san sang; may chu tu mo cua so (--open)
export HF_HOME="$APP/models" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
export PYTHONIOENCODING=utf-8 PYTHONNOUSERSITE=1 PYTHONUNBUFFERED=1
export PYTORCH_ENABLE_MPS_FALLBACK=1
mkdir -p "$APP/logs"
cd "$APP" || exit 1
start_server() {
  nohup "$PY" "$APP/studio/server.py" --port "$PORT" --open --data-dir "$APP" \
    --model "$APP/models/OmniVoice" --asr-model "$APP/models/whisper-large-v3-turbo" \
    --log-file "$APP/logs/studio.log" >"$APP/logs/console.log" 2>"$APP/logs/console-err.log" </dev/null &
  PID=$!
  disown 2>/dev/null
}
start_server
for _ in $(seq 1 240); do
  sleep 0.5
  if ! kill -0 "$PID" 2>/dev/null && rollback_update; then start_server; continue; fi
  if ! kill -0 "$PID" 2>/dev/null; then
    TAIL="$(tail -n 12 "$APP/logs/console-err.log" 2>/dev/null)"
    say_box "BAMBOO Voice không khởi động được.

$TAIL

Xem thêm trong thư mục $APP/logs" stop
    exit 1
  fi
  if is_running; then exit 0; fi
done
exit 0

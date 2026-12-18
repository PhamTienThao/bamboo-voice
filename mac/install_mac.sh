#!/bin/bash
# BAMBOO Voice (macOS) - cai dat / sua loi moi truong chay.
# Dung: bash install_mac.sh [thu_muc_cai] [duong_dan_app_de_mo_lai]
APP="${1:-$HOME/OmniVoice}"
BUNDLE="${2:-}"
SETUP="$APP/setup"
SRC="$APP/app"
UVDIR="$APP/uv"
UV="$UVDIR/uv"
LOG="$APP/install.log"

mkdir -p "$APP" "$SETUP" "$UVDIR"
exec > >(tee -a "$LOG") 2>&1
echo "$$" > "$SETUP/installing.pid"
# Khong cho may ngu trong luc cai
caffeinate -dimsu -w $$ >/dev/null 2>&1 &

export UV_PYTHON_INSTALL_DIR="$APP/python"
export UV_CACHE_DIR="$APP/cache"
export HF_HOME="$APP/models"
export UV_HTTP_TIMEOUT=600
export PYTHONIOENCODING=utf-8 PYTHONUNBUFFERED=1
export HF_HUB_DISABLE_SYMLINKS_WARNING=1

C='\033[1;36m'; G='\033[1;32m'; Y='\033[1;33m'; R='\033[1;31m'; N='\033[0m'
step() { printf "\n${C}==> %s${N}\n" "$1"; }
warn() { printf "${Y}%s${N}\n" "$1"; }
fail() {
  printf "\n${R}LỖI: %s${N}\n" "$1"
  printf "${R}Xem chi tiết trong: %s${N}\n" "$LOG"
  printf "Sửa xong (VD: kiểm tra mạng) thì mở lại BAMBOO Voice để cài tiếp – phần đã tải được giữ lại.\n"
  rm -f "$SETUP/installing.pid"
  read -r -p "Nhấn Enter để đóng cửa sổ này… " _
  exit 1
}
dl() {  # dl URL FILE
  curl -fL --retry 5 --retry-delay 3 --connect-timeout 30 -o "$2" "$1"
}

clear
printf "${G}BAMBOO Voice – cài đặt cho macOS${N}\n"
echo "Thư mục cài: $APP"
echo "Bắt đầu: $(date)"

# --- Kiem tra may -----------------------------------------------------------------
step "Kiểm tra máy"
[ "$(sysctl -n hw.optional.arm64 2>/dev/null)" = "1" ] || fail "Cần Mac chip Apple (M1/M2/M3/M4). Mac Intel không được hỗ trợ."
OSV="$(sw_vers -productVersion)"
CHIP="$(sysctl -n machdep.cpu.brand_string 2>/dev/null)"
RAM_GB=$(( $(sysctl -n hw.memsize) / 1073741824 ))
FREE_GB=$(( $(df -k "$APP" | awk 'NR==2{print $4}') / 1048576 ))
echo "  macOS $OSV · $CHIP · RAM ${RAM_GB} GB · ổ đĩa còn trống ${FREE_GB} GB"
MAJ="${OSV%%.*}"
if [ "$MAJ" -lt 13 ] 2>/dev/null; then
  warn "  macOS $OSV đã cũ – nên cập nhật lên macOS 13 trở lên để chạy bằng GPU ổn định."
fi
if [ "$RAM_GB" -lt 16 ]; then
  warn "  RAM ${RAM_GB} GB: vẫn chạy được nhưng sẽ chậm. Nên đóng bớt ứng dụng khác khi tạo giọng."
fi
if [ "$FREE_GB" -lt 15 ] && [ ! -f "$APP/models/OmniVoice/config.json" ]; then
  warn "  Ổ đĩa chỉ còn ${FREE_GB} GB – cần khoảng 15 GB."
  read -r -p "  Vẫn tiếp tục? (c/k) " a
  [ "$a" = "c" ] || [ "$a" = "C" ] || fail "Không đủ dung lượng ổ đĩa"
fi
# Tat may chu OmniVoice cu neu dang chay
pkill -f "$APP/studio/server.py" >/dev/null 2>&1 && { echo "  Đã tắt OmniVoice đang chạy"; sleep 2; }

# --- 1. uv ----------------------------------------------------------------------------
step "[1/5] Tải uv (trình quản lý Python)"
if [ ! -x "$UV" ]; then
  TMP="$(mktemp -d)"
  dl "https://github.com/astral-sh/uv/releases/latest/download/uv-aarch64-apple-darwin.tar.gz" "$TMP/uv.tgz" || fail "Không tải được uv (kiểm tra Internet)"
  tar -xzf "$TMP/uv.tgz" -C "$TMP" || fail "File uv tải về bị lỗi"
  find "$TMP" -type f \( -name uv -o -name uvx \) -exec cp -f {} "$UVDIR/" \;
  chmod +x "$UVDIR"/uv*
  xattr -dr com.apple.quarantine "$UVDIR" >/dev/null 2>&1
  rm -rf "$TMP"
fi
"$UV" --version || fail "Không chạy được uv"

# --- 2. Ma nguon OmniVoice --------------------------------------------------------
step "[2/5] Tải mã nguồn OmniVoice từ GitHub"
TMP="$(mktemp -d)"
if dl "https://github.com/k2-fsa/OmniVoice/archive/refs/tags/v0.2.1.zip" "$TMP/src.zip"; then
  echo "  Dùng OmniVoice v0.2.1"
else
  dl "https://github.com/k2-fsa/OmniVoice/archive/refs/heads/master.zip" "$TMP/src.zip" || fail "Không tải được mã nguồn OmniVoice"
  echo "  Dùng OmniVoice bản mới nhất (master)"
fi
unzip -q "$TMP/src.zip" -d "$TMP/x" || fail "File mã nguồn bị lỗi"
INNER="$(find "$TMP/x" -mindepth 1 -maxdepth 1 -type d | head -n 1)"
mkdir -p "$SRC"
# giu lai .venv de cap nhat nhanh
find "$SRC" -mindepth 1 -maxdepth 1 ! -name .venv -exec rm -rf {} +
cp -R "$INNER"/. "$SRC"/
rm -rf "$TMP"

# --- 3. Python + PyTorch + thu vien ------------------------------------------------
step "[3/5] Cài Python 3.11 + PyTorch (GPU Apple) + thư viện (~2–4 GB, 10–30 phút)"
cd "$SRC" || fail "Không vào được thư mục $SRC"
VPY="$SRC/.venv/bin/python"
CHECK="import torch, torchaudio, transformers, soundfile, librosa, starlette, uvicorn, multipart, omnivoice"
if [ -x "$VPY" ] && ! "$VPY" -c "$CHECK" >/dev/null 2>&1; then
  warn "  Môi trường Python cũ bị lỗi → tạo lại (dùng lại file đã tải)."
  rm -rf "$SRC/.venv"
fi
if ! "$UV" sync --python 3.11; then
  warn "  Python tải về bị lỗi → xoá và tải lại Python 3.11…"
  rm -rf "$SRC/.venv" "$UV_PYTHON_INSTALL_DIR"
  "$UV" python install 3.11 && "$UV" sync --python 3.11 || fail "Không cài được môi trường Python. Kiểm tra mạng rồi mở lại app để cài tiếp."
fi
[ -x "$VPY" ] || fail "Không tạo được môi trường Python (.venv)"
if ! "$VPY" -c "import starlette, uvicorn, multipart, soundfile" >/dev/null 2>&1; then
  "$UV" pip install --python "$VPY" starlette uvicorn python-multipart soundfile || fail "Không cài được thư viện giao diện"
fi
if ! "$VPY" -c "import onnxruntime, harmochrono, einops, rotary_embedding_torch" >/dev/null 2>&1; then
  "$UV" pip install --python "$VPY" "onnxruntime>=1.18.0" "harmochrono>=1.0.0" "einops>=0.6" "rotary-embedding-torch==0.8.3" || warn "  Chưa cài được thư viện lọc ồn – ứng dụng sẽ tự cài khi dùng lần đầu."
fi
"$VPY" -c "import torch; print('  PyTorch', torch.__version__, '- GPU Apple (MPS):', 'có' if torch.backends.mps.is_available() else 'KHÔNG (chạy CPU, chậm)')"

# --- 4. Model ---------------------------------------------------------------------------
step "[4/5] Tải model OmniVoice + Whisper (~4–5 GB)"
rm -f "$APP/models.ok"
for i in 1 2 3; do
  "$VPY" "$SETUP/download_models.py" "$APP" && break
  warn "  Tải model bị gián đoạn (lần $i) → thử lại sau 10 giây…"
  sleep 10
done
[ -f "$APP/models.ok" ] || fail "Chưa tải được model. Kiểm tra mạng rồi mở lại app để tải tiếp (phần đã tải được giữ lại)."

# --- 5. Giao dien + don dep -----------------------------------------------------------
step "[5/5] Cài giao diện BAMBOO Voice"
RES=""
[ -n "$BUNDLE" ] && RES="$BUNDLE/Contents/Resources"
if [ -n "$RES" ] && [ -d "$RES/studio" ]; then
  rm -rf "$APP/studio"
  cp -R "$RES/studio" "$APP/studio"
  cat "$RES/VERSION" > "$APP/studio/.version" 2>/dev/null
fi
echo "  Dọn bộ nhớ tạm cài đặt để tiết kiệm ổ đĩa…"
"$UV" cache clean >/dev/null 2>&1

rm -f "$SETUP/installing.pid"
printf "\n${G}==================================================${N}\n"
printf "${G} CÀI ĐẶT XONG! Đang mở BAMBOO Voice…${N}\n"
printf "${G} Lần sau: mở BAMBOO Voice trong Applications / Launchpad.${N}\n"
printf "${G} Thư mục dữ liệu: %s${N}\n" "$APP"
printf "${G}==================================================${N}\n"
if [ -n "$BUNDLE" ] && [ -d "$BUNDLE" ]; then
  open "$BUNDLE"
fi
echo "Có thể đóng cửa sổ Terminal này."

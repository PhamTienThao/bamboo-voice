# -*- coding: utf-8 -*-
"""Giong cam xuc: Fish Audio Drama-3 (35.9B MoE) chay bang Orbiq Engine (C++/CUDA, ban nen 2-bit OQ2_M).

- Engine: https://github.com/OrbiqLabs/orbiq-engine (Apache-2.0), ban dung san cho Windows/Linux x64.
- Model: https://huggingface.co/OrbiqProject/drama-3-OMOE (Fish Audio Research License - chi nghien cuu /
  phi thuong mai; dung cho muc dich thuong mai can giay phep cua Fish Audio).
- Chay orbiq-server (API kieu OpenAI: POST /v1/audio/speech) la tien trinh rieng, chi bat khi can,
  tat di de tra GPU cho OmniVoice.
- Cach dieu khien cam xuc (Drama-3): [mo ta cach doc] o dau doan, the cap <whisper>..</whisper>,
  am thanh [laughs] [sigh] [short pause].
"""
import base64
import hashlib
import io
import json
import logging
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile
import tarfile

import numpy as np

log = logging.getLogger("studio.orbiq")

ENGINE_VER = "v0.1.0"
ENGINE_REPO = "OrbiqLabs/orbiq-engine"
MODEL_REPO = "OrbiqProject/drama-3-OMOE"
QUANT = "OQ2_M"
SR = 44100
UA = {"User-Agent": "OmniVoiceStudio/2"}

# (ten file, kich thuoc byte, sha256 hoac None)
MODEL_FILES = [
    ("config.json", 5534, None),
    ("chat_template.jinja", 7756, None),
    ("special_tokens_map.json", 102779, None),
    ("tokenizer_config.json", 103580, None),
    ("manifest.sha256.json", 2531, None),
    ("LICENSE", 19685, None),
    ("tokenizer.json", 20791070, "0e9b9db76b2f0389b04b6ef057a2ac3b89100b7e96f2dd7034d19580a09654d6"),
    ("codec.pth", 1871099728, "74fc41c5a7151c6f350af8bd7e5d6e3accfcc7f3dfbfac23afd35af07052bb2f"),
    ("drama-3-OQ2_M.omoe", 10391898496, "8b80cc963e5b16f62ceb0c37768fa13d98ec9d7cbbdf16c20e1214cc0cddbeb3"),
]
MODEL_BYTES = sum(f[1] for f in MODEL_FILES)

# Nut cam xuc tren giao dien: ten tieng Viet -> loi chi dan (Drama-3 hieu loi chi dan tu do, tieng Anh on dinh nhat)
DIRECTIONS = {
    "vui vẻ": "cheerful, upbeat",
    "hào hứng": "excited and energetic",
    "ấm áp": "warm and friendly",
    "nhẹ nhàng": "calm and gentle",
    "trầm buồn": "sad, quiet, slow",
    "xúc động": "emotional, voice slightly trembling",
    "nghiêm túc": "serious and confident",
    "ngạc nhiên": "surprised",
    "tò mò": "curious",
    "tức giận": "angry",
    "thuyết phục": "persuasive salesperson, confident and lively",
    "kể chuyện": "storyteller, warm and expressive",
    "thì thầm": "whispering",
    "hài hước": "playful and humorous, teasing, holding back a laugh",
    "truyền cảm hứng": "inspiring and uplifting, motivational, heartfelt",
    "bí ẩn": "mysterious and suspenseful, low tense voice, slow",
    "dõng dạc": "confident event host, clear, formal and resonant",
    "thân mật": "casual and intimate, like chatting with a close friend",
}
SOUNDS = {"cười": "laughs", "cười khẽ": "chuckles", "thở dài": "sigh", "hít thở": "breath",
          "ngừng ngắn": "short pause", "ngừng dài": "long pause"}
PAIRED = ("whisper", "emphasis", "soft", "fast", "slow", "stress", "forceful")
PAIRED_VI = {"thì thầm": "whisper", "nhấn mạnh": "emphasis", "nhẹ": "soft", "nhanh": "fast", "chậm": "slow",
             "nhấn": "stress", "dứt khoát": "forceful"}

CUSTOM_DIRECTIONS = {}   # cam xuc nguoi dung tu them trong bang quy tac: ten -> mo ta cho model

TOKEN_RE = re.compile(r"(\[[^\[\]\n]{1,80}\]|</?[a-zA-ZÀ-ỹ ]{2,20}>)")


def _key(s):
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def split_tokens(text):
    """Tach chu thuong va the dieu khien -> [(is_tag, chuoi)]."""
    out = []
    for i, p in enumerate(TOKEN_RE.split(text or "")):
        if p:
            out.append((i % 2 == 1, p))
    return out


def convert_tag(tag):
    """Doi the tieng Viet ([vui vẻ], <chậm>) sang the Drama-3 hieu; the khac giu nguyen."""
    if tag.startswith("["):
        k = _key(tag[1:-1])
        if k in CUSTOM_DIRECTIONS:
            return f"[{CUSTOM_DIRECTIONS[k]}]"
        if k in DIRECTIONS:
            return f"[{DIRECTIONS[k]}]"
        if k in SOUNDS:
            return f"[{SOUNDS[k]}]"
        return tag
    close = tag.startswith("</")
    k = _key(tag[2:-1] if close else tag[1:-1])
    k = PAIRED_VI.get(k, k)
    if k in PAIRED:
        return f"</{k}>" if close else f"<{k}>"
    return tag


def _snap_paired(text):
    """Dua the cap ra ranh gioi tu: '<b>12.500.000</b>đ' -> '<b>12.500.000đ</b>' de doc so/don vi dung."""
    text = re.sub(r"(</[^<>\n]{2,20}>)([\wÀ-ỹ%]+)", r"\2\1", text)
    text = re.sub(r"(?<=[\wÀ-ỹ])(<[^/<>\n][^<>\n]{1,19}>)", r" \1", text)
    return text


def prepare(text, plain_fn=None):
    """Chuan hoa chu (so, tu dien...) nhung giu nguyen va quy doi cac the cam xuc."""
    tags = []
    parts = []
    for is_tag, p in split_tokens(_snap_paired(_move_trailing_dirs(text or ""))):
        if is_tag:
            tags.append(convert_tag(p))
            parts.append(f"[{len(tags) - 1}§]")
        else:
            parts.append(p)
    s = "".join(parts)
    if plain_fn:
        s = plain_fn(s)
    s = re.sub(r"\[(\d+)§\]", lambda m: tags[int(m.group(1))], s)
    s = re.sub(r"\](?=[\wÀ-ỹ<])", "] ", s)            # [the] dinh chu -> them khoang trang
    s = re.sub(r"(?<=[\wÀ-ỹ,.!?;:>])\[", " [", s)
    s = re.sub(r"[ \t]{2,}", " ", s)
    return s.strip()


def strip_tags(text):
    return re.sub(r"\s{2,}", " ", TOKEN_RE.sub(" ", text or "")).strip()


# ---------------------------------------------------------------------------
def _sha256(path, progress=None, label=""):
    h = hashlib.sha256()
    size = os.path.getsize(path)
    done, last = 0, 0.0
    with open(path, "rb") as f:
        while True:
            b = f.read(8 << 20)
            if not b:
                break
            h.update(b)
            done += len(b)
            if progress and time.time() - last > 0.5:
                last = time.time()
                progress(label, done, size)
    return h.hexdigest()


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def total_ram_gb():
    try:
        if sys.platform == "win32":
            import ctypes

            class MS(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            m = MS()
            m.dwLength = ctypes.sizeof(MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            return round(m.ullTotalPhys / 1024 ** 3, 1), round(m.ullAvailPhys / 1024 ** 3, 1)
        if os.path.isfile("/proc/meminfo"):
            d = {}
            for line in open("/proc/meminfo"):
                k, v = line.split(":", 1)
                d[k] = int(v.split()[0]) * 1024
            return round(d["MemTotal"] / 1024 ** 3, 1), round(d.get("MemAvailable", 0) / 1024 ** 3, 1)
    except Exception:  # noqa: BLE001
        pass
    return None, None


_GPU = []


def gpu_info():
    """(ten, VRAM GB, compute capability) cua GPU NVIDIA, hoac None."""
    if _GPU:
        return _GPU[0]
    try:
        import torch
        if torch.cuda.is_available():
            p = torch.cuda.get_device_properties(0)
            _GPU.append((p.name, round(p.total_memory / 1024 ** 3, 1), (p.major, p.minor)))
            return _GPU[0]
    except Exception:  # noqa: BLE001
        pass
    _GPU.append(None)
    return None


class OrbiqTTS:
    def __init__(self, models_dir):
        self.root = os.path.join(models_dir, "orbiq")
        self.engine_dir = os.path.join(self.root, "engine-" + ENGINE_VER)
        self.model_dir = os.path.join(self.root, "drama-3-OMOE")
        self.log_path = os.path.join(self.root, "server.log")
        self.proc = None
        self.port = None
        self.lock = threading.RLock()
        self.dl = None            # {"label","done","total","error","running"}
        self.dl_cancel = False
        self.last_used = 0.0
        self.starting = False

    # ---- trang thai -------------------------------------------------------
    def server_exe(self):
        name = "orbiq-server.exe" if sys.platform == "win32" else "orbiq-server"
        if not os.path.isdir(self.engine_dir):
            return None
        for r, _d, fs in os.walk(self.engine_dir):
            if name in fs:
                return os.path.join(r, name)
        return None

    def model_ok(self):
        return all(os.path.isfile(os.path.join(self.model_dir, f)) and
                   os.path.getsize(os.path.join(self.model_dir, f)) == size for f, size, _ in MODEL_FILES)

    def installed(self):
        return bool(self.server_exe()) and self.model_ok()

    def running(self):
        return self.proc is not None and self.proc.poll() is None

    def status(self):
        have = 0
        for f, size, _ in MODEL_FILES:
            p = os.path.join(self.model_dir, f)
            if os.path.isfile(p):
                have += min(os.path.getsize(p), size)
            elif os.path.isfile(p + ".part"):
                have += min(os.path.getsize(p + ".part"), size)
        ram, ram_free = total_ram_gb()
        g = gpu_info()
        try:
            os.makedirs(self.root, exist_ok=True)
            disk_free = round(shutil.disk_usage(self.root).free / 1024 ** 3, 1)
        except OSError:
            disk_free = None
        return {
            "installed": self.installed(), "engine": bool(self.server_exe()), "model": self.model_ok(),
            "have_bytes": have, "total_bytes": MODEL_BYTES, "running": self.running(), "starting": self.starting,
            "download": dict(self.dl) if self.dl else None,
            "ram_gb": ram, "ram_free_gb": ram_free, "disk_free_gb": disk_free,
            "gpu": {"name": g[0], "vram": g[1], "cc": f"{g[2][0]}.{g[2][1]}"} if g else None,
            "gpu_ok": bool(g and g[2] >= (7, 5)), "platform_ok": sys.platform in ("win32", "linux"),
            "folder": self.root,
        }

    # ---- tai ve -------------------------------------------------------------
    def _get(self, url, dest, size=None, label="", progress=None, resume=True):
        tmp = dest + ".part"
        pos = os.path.getsize(tmp) if (resume and os.path.isfile(tmp)) else 0
        if size and pos > size:
            os.remove(tmp)
            pos = 0
        for attempt in range(6):
            try:
                hdr = dict(UA)
                if pos:
                    hdr["Range"] = f"bytes={pos}-"
                req = urllib.request.Request(url, headers=hdr)
                with urllib.request.urlopen(req, timeout=60) as r:
                    if pos and r.status != 206:      # may chu khong ho tro tai tiep -> tai lai tu dau
                        pos = 0
                    total = size or (pos + int(r.headers.get("Content-Length") or 0))
                    with open(tmp, "ab" if pos else "wb") as fh:
                        last = 0.0
                        while True:
                            if self.dl_cancel:
                                raise InterruptedError("Đã huỷ tải")
                            b = r.read(1 << 20)
                            if not b:
                                break
                            fh.write(b)
                            pos += len(b)
                            if progress and time.time() - last > 0.4:
                                last = time.time()
                                progress(label, pos, total)
                if size and pos < size:
                    raise IOError(f"Tải thiếu dữ liệu ({pos}/{size})")
                os.replace(tmp, dest)
                return dest
            except InterruptedError:
                raise
            except (urllib.error.URLError, IOError, socket.timeout, ConnectionError) as e:
                log.warning("Tai %s loi (lan %d): %s", url, attempt + 1, e)
                if attempt == 5:
                    raise RuntimeError(f"Không tải được {os.path.basename(dest)}: {e}") from e
                time.sleep(3 + attempt * 3)
                pos = os.path.getsize(tmp) if os.path.isfile(tmp) else 0

    def install(self, progress=None):
        """Tai engine (GitHub Release, kiem tra SHA256) + model (Hugging Face, kiem tra SHA256). Tai tiep duoc."""
        self.dl_cancel = False
        self.dl = {"label": "Chuẩn bị…", "done": 0, "total": 0, "running": True, "error": None}

        def prog(label, done, total):
            self.dl.update(label=label, done=done, total=total)
            if progress:
                progress(label, done, total)
        try:
            os.makedirs(self.root, exist_ok=True)
            if not self.server_exe():
                self._install_engine(prog)
            os.makedirs(self.model_dir, exist_ok=True)
            for f, size, sha in MODEL_FILES:
                dest = os.path.join(self.model_dir, f)
                if os.path.isfile(dest) and os.path.getsize(dest) == size:
                    continue
                url = f"https://huggingface.co/{MODEL_REPO}/resolve/main/{f}"
                self._get(url, dest, size, f"Tải model: {f}", prog)
                if sha:
                    got = _sha256(dest, prog, f"Kiểm tra {f}")
                    if got != sha:
                        os.remove(dest)
                        raise RuntimeError(f"File {f} tải về bị lỗi (sai mã kiểm tra), hãy tải lại.")
            self.dl.update(label="Hoàn tất", running=False)
            return self.status()
        except Exception as e:
            self.dl.update(running=False, error=str(e))
            raise

    def _install_engine(self, prog):
        is_win = sys.platform == "win32"
        asset = f"orbiq-engine-{ENGINE_VER}-" + ("windows-x64.zip" if is_win else "linux-x64.tar.gz")
        base = f"https://github.com/{ENGINE_REPO}/releases/download/{ENGINE_VER}/"
        sums_path = os.path.join(self.root, "SHA256SUMS.txt")
        self._get(base + "SHA256SUMS.txt", sums_path, None, "Tải engine", prog, resume=False)
        want = None
        for line in open(sums_path, encoding="utf-8", errors="ignore"):
            parts = line.strip().split()
            if len(parts) >= 2 and parts[-1].lstrip("*").endswith(asset):
                want = parts[0].lower()
        if not want:
            raise RuntimeError("Không tìm thấy mã kiểm tra của engine Orbiq, đã dừng cài đặt để an toàn.")
        arc = os.path.join(self.root, asset)
        self._get(base + asset, arc, None, "Tải engine Orbiq", prog)
        if _sha256(arc) != want:
            os.remove(arc)
            raise RuntimeError("Engine Orbiq tải về sai mã kiểm tra, đã dừng cài đặt để an toàn.")
        tmp = self.engine_dir + ".tmp"
        shutil.rmtree(tmp, ignore_errors=True)
        os.makedirs(tmp)
        root_real = os.path.realpath(tmp)
        if is_win:
            with zipfile.ZipFile(arc) as z:
                for n in z.namelist():
                    if not os.path.realpath(os.path.join(tmp, n)).startswith(root_real):
                        raise RuntimeError("Gói engine không hợp lệ")
                z.extractall(tmp)
        else:
            with tarfile.open(arc) as t:
                for m in t.getmembers():
                    if not os.path.realpath(os.path.join(tmp, m.name)).startswith(root_real) or m.issym() or m.islnk():
                        raise RuntimeError("Gói engine không hợp lệ")
                t.extractall(tmp)
            for r, _d, fs in os.walk(tmp):
                for f in fs:
                    if f.startswith("orbiq-"):
                        os.chmod(os.path.join(r, f), 0o755)
        shutil.rmtree(self.engine_dir, ignore_errors=True)
        os.replace(tmp, self.engine_dir)
        os.remove(arc)
        if not self.server_exe():
            raise RuntimeError("Gói engine Orbiq không có orbiq-server")

    def cancel_download(self):
        self.dl_cancel = True

    def uninstall(self):
        self.stop()
        shutil.rmtree(self.root, ignore_errors=True)

    # ---- chay server ----------------------------------------------------------
    def start(self, progress=None, timeout=900):
        with self.lock:
            if self.running() and self._alive():
                return
            self.stop()
            exe = self.server_exe()
            if not exe or not self.model_ok():
                raise RuntimeError("Chưa cài giọng cảm xúc (Drama-3). Hãy tải model trong trang Giọng cảm xúc.")
            self.port = _free_port()
            cmd = [exe, "--model", self.model_dir, "--quant", QUANT, "--host", "127.0.0.1", "--port", str(self.port)]
            log.info("Khoi dong Orbiq: %s", " ".join(cmd))
            flags = 0x08000000 if sys.platform == "win32" else 0   # CREATE_NO_WINDOW
            self._logf = open(self.log_path, "ab")
            self.starting = True
            self.proc = subprocess.Popen(cmd, cwd=os.path.dirname(exe), stdout=self._logf, stderr=subprocess.STDOUT,
                                         stdin=subprocess.DEVNULL, creationflags=flags)
            try:
                with open(self.pid_path, "w") as f:
                    f.write(str(self.proc.pid))
            except OSError:
                pass
            t0 = time.time()
            try:
                while time.time() - t0 < timeout:
                    if self.proc.poll() is not None:
                        raise RuntimeError("Engine Orbiq dừng đột ngột khi khởi động: " + self.tail_log())
                    if self._alive():
                        log.info("Orbiq san sang sau %.0fs", time.time() - t0)
                        self.last_used = time.time()
                        return
                    if progress:
                        progress(time.time() - t0)
                    time.sleep(1.0)
                raise RuntimeError("Engine Orbiq khởi động quá lâu. " + self.tail_log())
            except Exception:
                self.stop()
                raise
            finally:
                self.starting = False

    @property
    def pid_path(self):
        return os.path.join(self.root, "server.pid")

    def cleanup_stale(self):
        """Tat engine con sot lai tu lan chay truoc (app bi tat dot ngot) de khong giu GPU."""
        try:
            pid = int(open(self.pid_path).read().strip())
        except (OSError, ValueError):
            return
        try:
            if sys.platform == "win32":
                out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"], capture_output=True,
                                     text=True, creationflags=0x08000000).stdout.lower()
                if "orbiq-server" in out:
                    subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, creationflags=0x08000000)
                    log.info("Da tat engine Orbiq con sot (pid %d)", pid)
            else:
                cmdline = open(f"/proc/{pid}/cmdline", "rb").read().decode("utf-8", "ignore")
                if "orbiq-server" in cmdline:
                    os.kill(pid, 9)
        except Exception:  # noqa: BLE001
            pass
        try:
            os.remove(self.pid_path)
        except OSError:
            pass

    def _alive(self):
        try:
            with socket.create_connection(("127.0.0.1", self.port), timeout=1.0):
                return True
        except OSError:
            return False

    def stop(self):
        with self.lock:
            p, self.proc = self.proc, None
            try:
                os.remove(self.pid_path)
            except OSError:
                pass
            if p is not None and p.poll() is None:
                log.info("Tat Orbiq de tra GPU")
                try:
                    p.terminate()
                    p.wait(timeout=15)
                except Exception:  # noqa: BLE001
                    try:
                        p.kill()
                    except Exception:  # noqa: BLE001
                        pass
            f = getattr(self, "_logf", None)
            if f:
                try:
                    f.close()
                except Exception:  # noqa: BLE001
                    pass
                self._logf = None

    def tail_log(self, n=600):
        try:
            with open(self.log_path, "rb") as f:
                f.seek(max(0, os.path.getsize(self.log_path) - n))
                s = f.read().decode("utf-8", "ignore").strip()
            return ("Chi tiết: " + s[-n:]) if s else ""
        except OSError:
            return ""

    # ---- tao giong ----------------------------------------------------------
    def synth(self, text, ref_wav_bytes, ref_text, temperature=0.5, top_k=30, top_p=0.8, rep_penalty=1.05,
              seed=None, cancel=None):
        """Tra ve (wav float32, sr)."""
        if not self.running():
            raise RuntimeError("Engine Orbiq chưa chạy")
        body = {"model": "drama-3", "input": text, "response_format": "wav", "temperature": float(temperature),
                "voice_ref_base64": base64.b64encode(ref_wav_bytes).decode("ascii"), "ref_text": ref_text}
        extra = {"top_k": int(top_k), "top_p": float(top_p), "repetition_penalty": float(rep_penalty)}
        if seed is not None:
            extra["seed"] = int(seed)
        data = None
        for with_extra in (True, False):
            b = dict(body, **(extra if with_extra else {}))
            req = urllib.request.Request(f"http://127.0.0.1:{self.port}/v1/audio/speech",
                                         data=json.dumps(b).encode("utf-8"),
                                         headers={"Content-Type": "application/json"}, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=3600) as r:
                    buf = io.BytesIO()
                    while True:
                        if cancel and cancel():
                            raise InterruptedError("Đã huỷ")
                        chunk = r.read(1 << 16)
                        if not chunk:
                            break
                        buf.write(chunk)
                    data = buf.getvalue()
                break
            except urllib.error.HTTPError as e:
                msg = e.read().decode("utf-8", "ignore")[:300]
                if with_extra and e.code in (400, 422):
                    log.info("Orbiq khong nhan tham so phu (%s), thu lai: %s", e.code, msg)
                    continue
                raise RuntimeError(f"Engine Orbiq báo lỗi {e.code}: {msg}") from e
        self.last_used = time.time()
        import soundfile as sf
        wav, sr = sf.read(io.BytesIO(data), dtype="float32", always_2d=False)
        if wav.ndim > 1:
            wav = wav.mean(axis=1)
        return np.asarray(wav, dtype=np.float32), int(sr)


class MockOrbiqTTS(OrbiqTTS):
    """Gia lap de thu giao dien: khong can GPU / model."""
    _inst = False

    def installed(self):
        return MockOrbiqTTS._inst

    def server_exe(self):
        return "mock" if MockOrbiqTTS._inst else None

    def model_ok(self):
        return MockOrbiqTTS._inst

    def install(self, progress=None):
        self.dl_cancel = False
        self.dl = {"label": "", "done": 0, "total": MODEL_BYTES, "running": True, "error": None}
        for i in range(1, 11):
            if self.dl_cancel:
                self.dl.update(running=False, error="Đã huỷ tải")
                raise InterruptedError("Đã huỷ tải")
            time.sleep(0.15)
            self.dl.update(label="Tải model: drama-3-OQ2_M.omoe", done=MODEL_BYTES * i // 10)
            if progress:
                progress(self.dl["label"], self.dl["done"], MODEL_BYTES)
        MockOrbiqTTS._inst = True
        self.dl.update(label="Hoàn tất", running=False)
        return self.status()

    def uninstall(self):
        MockOrbiqTTS._inst = False

    def start(self, progress=None, timeout=900):
        if not self.installed():
            raise RuntimeError("Chưa cài giọng cảm xúc (Drama-3). Hãy tải model trong trang Giọng cảm xúc.")
        self._run = True
        self.last_used = time.time()
        time.sleep(0.3)

    def running(self):
        return getattr(self, "_run", False)

    def stop(self):
        self._run = False

    def synth(self, text, ref_wav_bytes, ref_text, temperature=0.5, seed=None, cancel=None, **kw):
        n = max(1, len(strip_tags(text).split()))
        dur = min(23.2, 0.32 * n)          # gia lap gioi han ~23 giay/lan cua engine that
        t = np.arange(int(SR * dur)) / SR
        f0 = 150 + 40 * np.sin(2 * np.pi * 0.7 * t) * (1 + temperature)
        wav = 0.2 * np.sin(2 * np.pi * np.cumsum(f0) / SR) * (0.6 + 0.4 * np.sin(2 * np.pi * 3 * t) ** 2)
        time.sleep(min(2.0, dur / 4))
        self.last_used = time.time()
        return wav.astype(np.float32), SR


# ---------------------------------------------------------------------------
# Tu chen cam xuc: phan tich tung cau theo tu ngu, dau cau va phong cach noi dung
# ---------------------------------------------------------------------------
LEX = {
    "hào hứng": ["siêu", "cực kỳ", "cực", "tuyệt vời", "đỉnh", "xịn", "giảm giá", "giảm", "ưu đãi", "khuyến mãi", "sale",
                 "miễn phí", "free", "quà tặng", "tặng", "chỉ còn", "mới về", "hàng mới", "hot", "nhanh tay", "đừng bỏ lỡ",
                 "duy nhất", "bùng nổ", "săn", "deal", "ngay hôm nay", "chốt", "ngay"],
    "thuyết phục": ["nên chọn", "hãy chọn", "chọn ngay", "đáng", "giải pháp", "phù hợp", "bền", "bảo hành", "chất lượng",
                    "cam kết", "đảm bảo", "tiết kiệm", "giá chỉ", "giá", "lý tưởng", "hoàn hảo", "đầu tư", "lựa chọn",
                    "nên", "hãy", "sang trọng", "đẳng cấp", "chắc chắn", "an tâm", "yên tâm", "uy tín"],
    "ấm áp": ["gia đình", "cảm ơn", "yêu thương", "quây quần", "ấm cúng", "thân thương", "xin chào", "chào", "mời",
              "ghé", "hẹn gặp", "tổ ấm", "người thân", "con cái", "bố mẹ", "ông bà", "đón", "chào đón", "thân thiện"],
    "nhẹ nhàng": ["nhẹ nhàng", "êm ái", "êm", "thư giãn", "dịu", "thông thoáng", "thoáng", "tinh tế", "mềm mại",
                  "thoải mái", "bình yên", "nghỉ ngơi", "tối giản", "trang nhã", "hài hoà", "hài hòa", "màu kem",
                  "pastel", "mộc", "tự nhiên", "thanh lịch"],
    "vui vẻ": ["vui", "thích", "hạnh phúc", "xinh", "đẹp", "dễ thương", "ưng", "mê", "hài lòng", "rạng rỡ", "tươi",
               "sáng bừng", "rộng rãi", "rộng", "sang"],
    "tò mò": ["bạn có biết", "có biết", "liệu", "tại sao", "vì sao", "bí quyết", "làm sao", "thế nào", "bí mật",
              "điều gì", "cái gì", "phải không", "đúng không", "có phải"],
    "ngạc nhiên": ["wow", "oa", "ồ", "không ngờ", "bất ngờ", "thật không", "trời ơi", "ôi chao", "chưa từng"],
    "nghiêm túc": ["lưu ý", "quan trọng", "cần biết", "kích thước", "thông số", "chất liệu", "cấu tạo", "khung",
                   "gỗ", "inox", "cm", "mét", "kg", "tiêu chuẩn", "kiểm định", "quy trình", "chính sách", "điều kiện"],
    "trầm buồn": ["buồn", "tiếc", "khó khăn", "vất vả", "cô đơn", "lo lắng", "nỗi lo", "mệt mỏi", "chật chội", "bí bách",
                  "xuống cấp", "cũ kỹ", "nhức mỏi", "đau lưng"],
    "xúc động": ["xúc động", "biết ơn", "trân trọng", "kỷ niệm", "cảm động", "ý nghĩa", "nghẹn ngào", "rưng rưng",
                 "nhớ mãi", "món quà", "tri ân"],
    "kể chuyện": ["hôm ấy", "hôm đó", "ngày xưa", "câu chuyện", "kể", "lần đầu", "khi ấy", "rồi một ngày",
                  "chị ấy", "anh ấy", "cô ấy", "gia đình chị", "gia đình anh", "vợ chồng"],
    "tức giận": ["bực", "tức", "khó chịu", "bực mình", "quá đáng"],
    "hài hước": ["haha", "đùa", "vui tính", "lầy", "troll", "chọc", "hài", "buồn cười", "cười xỉu", "bá đạo",
                 "xỉu", "khóc thét", "đỉnh của chóp", "hết nước chấm", "ối dồi ôi", "ủa", "ơ kìa", "toang"],
    "truyền cảm hứng": ["ước mơ", "mục tiêu", "cố gắng", "thành công", "vượt qua", "tin vào", "hành trình", "nỗ lực",
                        "bắt đầu", "thay đổi", "khát vọng", "kiên trì", "dám", "không bỏ cuộc", "phiên bản tốt hơn",
                        "tương lai", "bản thân", "đứng dậy", "tin tưởng"],
    "bí ẩn": ["bí ẩn", "sự thật", "không ai biết", "ít ai biết", "đằng sau", "bóng tối", "kỳ lạ", "rùng rợn", "ma",
              "đêm khuya", "nửa đêm", "bỗng nhiên", "đột nhiên", "biến mất", "tiếng động", "lạnh sống lưng", "ám ảnh",
              "không thể giải thích"],
    "dõng dạc": ["kính thưa", "xin trân trọng", "trân trọng", "chào mừng", "quý vị", "quý khách", "chính thức",
                 "khai trương", "ra mắt", "sự kiện", "công bố", "chương trình", "xin mời", "tràng pháo tay", "khai mạc"],
    "thân mật": ["tụi mình", "bọn mình", "bạn ơi", "mọi người ơi", "nè", "hông", "nhỉ", "bật mí", "kể nghe",
                 "thú thật", "nói thật", "công nhận", "đúng không nè"],
}
NEW_EMOTIONS_V2 = ("hài hước", "truyền cảm hứng", "bí ẩn", "dõng dạc", "thân mật")
STYLES = {
    # mo dau, mac dinh, cam xuc duoc uu tien (+0.5)
    "ban_hang": ("hào hứng", "thuyết phục", {"hào hứng", "thuyết phục"}),
    "review": ("vui vẻ", "ấm áp", {"vui vẻ", "nhẹ nhàng", "thuyết phục"}),
    "ke_chuyen": ("kể chuyện", "kể chuyện", {"kể chuyện", "ấm áp", "xúc động"}),
    "tam_su": ("ấm áp", "nhẹ nhàng", {"nhẹ nhàng", "xúc động", "ấm áp"}),
    "tu_van": ("ấm áp", "ấm áp", {"ấm áp", "thuyết phục", "nghiêm túc"}),
    "mc_su_kien": ("dõng dạc", "dõng dạc", {"dõng dạc", "hào hứng", "ấm áp"}),
    "tin_tuc": ("nghiêm túc", "nghiêm túc", {"nghiêm túc"}),
    "huong_dan": ("thân mật", "thân mật", {"thân mật", "nghiêm túc", "tò mò"}),
    "vlog": ("vui vẻ", "thân mật", {"thân mật", "vui vẻ", "hài hước", "ngạc nhiên"}),
    "podcast": ("ấm áp", "thân mật", {"thân mật", "tò mò", "nhẹ nhàng", "xúc động"}),
    "hai_huoc": ("hài hước", "vui vẻ", {"hài hước", "vui vẻ", "ngạc nhiên"}),
    "truyen_cam_hung": ("truyền cảm hứng", "truyền cảm hứng", {"truyền cảm hứng", "xúc động", "ấm áp"}),
    "tom_tat_phim": ("tò mò", "kể chuyện", {"kể chuyện", "bí ẩn", "ngạc nhiên", "xúc động", "tò mò"}),
    "kinh_di": ("bí ẩn", "bí ẩn", {"bí ẩn", "thì thầm", "ngạc nhiên", "trầm buồn"}),
    "thieu_nhi": ("kể chuyện", "kể chuyện", {"kể chuyện", "vui vẻ", "ngạc nhiên", "ấm áp"}),
}
# the loai trang nghiem: khong tu chen tieng cuoi
NO_LAUGH_STYLES = {"tin_tuc", "kinh_di", "tu_van"}
# the loai hoi hop: ngung dai truoc cau ngoat
SUSPENSE_STYLES = {"kinh_di", "tom_tat_phim"}
SUSPENSE_WORDS = ["bỗng nhiên", "đột nhiên", "bất ngờ", "và rồi", "rồi bỗng", "sự thật", "không ngờ", "nhưng rồi",
                  "ngay lúc đó", "lúc ấy", "khi quay lại", "cuối cùng", "hóa ra", "hoá ra", "ai ngờ"]
CLOSING = ["ghé", "liên hệ", "inbox", "nhắn tin", "gọi ngay", "hotline", "hẹn gặp", "showroom", "theo dõi", "đặt hàng",
           "mua ngay", "đến ngay"]
LAUGH_RE = re.compile(r"[,\s]*\b(ha ?ha+|hi ?hi+|he ?he+|kaka+|hihi|hehe)\b([!.]*)", re.I)
SIGH_RE = re.compile(r"\b(haiz+|hây+|ôi trời)\b", re.I)
EMPH_RE = re.compile(r"(?:chỉ(?: còn)?|giảm(?: tới| đến| ngay)?|tới|lên đến|tặng)\s+(\d[\d.,]*\s?(?:%|triệu|nghìn|ngàn|k|đ|đồng|tr)?)"
                     r"|(miễn phí|duy nhất|trọn đời)", re.I)
SENT_RE = re.compile(r"(?:[^.!?…\n]|\.(?=[^\s.!?…]))+(?:[.!?…]+[\"”')]*)?|\n")   # "12.500.000", "1.5m" khong bi tach cau


def _score(sent, style, rules):
    low = " " + sent.lower() + " "
    sc = {}
    for emo, conf in rules["emotions"].items():
        for w in conf.get("words", []):
            w = (w or "").strip().lower()
            if w and re.search(r"(?<![\wÀ-ỹ])" + re.escape(w) + r"(?![\wÀ-ỹ])", low):
                sc[emo] = sc.get(emo, 0) + (1.5 if " " in w else 1.0)
    s = sent.strip()
    q_emo = rules.get("question_emotion") or ""
    if s.endswith("?") and q_emo:
        sc[q_emo] = sc.get(q_emo, 0) + 1.5
    ex_emo = rules.get("exclaim_emotion") or ""
    if s.endswith("!") and ex_emo:
        for e in list(sc):
            sc[e] += 0.3
        sc[ex_emo] = sc.get(ex_emo, 0) + 0.6
    pref = set((rules["styles"].get(style) or {}).get("prefer", []))
    for e in list(sc):
        if e in pref:
            sc[e] += 0.5
    return sc


def _move_trailing_dirs(text):
    """'Cau van. [vui vẻ]' (chi dan dat cuoi dong) -> '[vui vẻ] Cau van.'"""
    out = []
    for line in (text or "").split("\n"):
        m = re.match(r"^(.*?\S)\s*((?:\[[^\[\]\n]{1,80}\]\s*)+)$", line)
        if m and m.group(1).strip() and not TOKEN_RE.fullmatch(m.group(1).strip()):
            tags = re.findall(r"\[[^\[\]\n]{1,80}\]", m.group(2))
            dirs = [t for t in tags if _key(t[1:-1]) not in SOUNDS and _key(t[1:-1]) not in SOUNDS.values()
                    and "pause" not in t.lower()]
            snds = [t for t in tags if t not in dirs]
            if dirs:
                line = " ".join(dirs) + " " + m.group(1).strip() + ("" if not snds else " " + " ".join(snds))
        out.append(line)
    return "\n".join(out)


NEG_RE = r"(?:không|chẳng|chả|hết|bớt|đỡ|khỏi|không còn|chẳng còn|không thấy|không lo|không hề)\s+(?:[\wÀ-ỹ]+\s+){0,1}"


def _has(low, words, neg=False):
    """Co tu trong cau. neg=True: bo qua khi tu bi phu dinh ('không thấy mỏi')."""
    for w in words:
        for m in re.finditer(r"(?<![\wÀ-ỹ])" + re.escape(w) + r"(?![\wÀ-ỹ])", low):
            if neg and re.search(NEG_RE + r"$", low[:m.start()]):
                continue
            return True
    return False


INTENSIFIER_RE = re.compile(r"(?<![\wÀ-ỹ])((?:siêu|cực kỳ|cực|vô cùng|cực kì|rất rất|quá)\s+[\wÀ-ỹ]+)", re.I)
SUPER_RE = re.compile(r"(?<![\wÀ-ỹ])([\wÀ-ỹ]+\s+nhất)(?![\wÀ-ỹ])", re.I)
NUM_RE = re.compile(r"(?:chỉ(?: còn)?|giảm(?: tới| đến| ngay)?|tới|lên đến|tặng)\s+(\d[\d.,]*\s?(?:%|triệu|nghìn|ngàn|k|đ|đồng|tr)?)", re.I)


def _words_re(words):
    ws = sorted({(w or "").strip() for w in words if (w or "").strip()}, key=len, reverse=True)
    if not ws:
        return None
    return re.compile(r"(?<![\wÀ-ỹ])(" + "|".join(re.escape(w) for w in ws) + r")(?![\wÀ-ỹ])", re.I)


def _emphasize(body, rules):
    """Nhan manh 1 cum quan trong nhat trong cau theo quy tac."""
    e = rules["emphasis"]
    rxs = []
    if e.get("numbers", True):
        rxs.append(NUM_RE)
    wr = _words_re(e.get("words", []))
    if wr:
        rxs.append(wr)
    if e.get("intensifiers", True):
        rxs.append(INTENSIFIER_RE)
    if e.get("superlative", True):
        rxs.append(SUPER_RE)
    for rx in rxs:
        m = rx.search(body)
        if not m:
            continue
        gi = next((i for i in range(1, (m.lastindex or 0) + 1) if m.group(i)), None)
        if gi is None:
            continue
        a, b = m.start(gi), m.end(gi)
        g = body[a:b].rstrip()
        b = a + len(g)
        if "<" in body[max(0, a - 12):b + 12]:
            continue
        return body[:a] + "<nhấn mạnh>" + g + "</nhấn mạnh>" + body[b:], True
    return body, False


# ---- Bang quy tac (nguoi dung sua duoc trong app) -----------------------------------
STYLE_NAMES = {"ban_hang": "Bán hàng", "review": "Review", "ke_chuyen": "Kể chuyện", "tam_su": "Tâm sự",
               "tu_van": "Tư vấn, CSKH", "mc_su_kien": "MC, sự kiện", "tin_tuc": "Tin tức, thông báo",
               "huong_dan": "Hướng dẫn, mẹo", "vlog": "Vlog đời thường", "podcast": "Podcast",
               "hai_huoc": "Hài hước", "truyen_cam_hung": "Truyền cảm hứng", "tom_tat_phim": "Tóm tắt phim",
               "kinh_di": "Kinh dị, bí ẩn", "thieu_nhi": "Truyện thiếu nhi"}
CLOSING_EMO = {"ban_hang": "thuyết phục", "review": "ấm áp", "ke_chuyen": "ấm áp", "tam_su": "ấm áp",
               "tu_van": "ấm áp", "mc_su_kien": "hào hứng", "tin_tuc": "nghiêm túc", "huong_dan": "ấm áp",
               "vlog": "vui vẻ", "podcast": "ấm áp", "hai_huoc": "vui vẻ", "truyen_cam_hung": "truyền cảm hứng",
               "tom_tat_phim": "tò mò", "kinh_di": "bí ẩn", "thieu_nhi": "ấm áp"}


def default_rules():
    return {
        "version": 2,
        "emotions": {k: {"words": list(v), "model": ""} for k, v in LEX.items()},
        "question_emotion": "tò mò",
        "exclaim_emotion": "hào hứng",
        "styles": {k: {"opener": v[0], "default": v[1], "prefer": sorted(v[2])} for k, v in STYLES.items()},
        "closing": {"words": list(CLOSING), "emotion": dict(CLOSING_EMO)},
        "sounds": {
            "laugh": {"on": True, "words": ["hời", "xịn", "thích", "tuyệt", "đẹp", "mê", "đỉnh", "êm", "sướng", "vui", "ưng",
                                            "hạnh phúc", "dễ thương", "quá trời", "bất ngờ", "không ngờ", "ngon", "chất",
                                            "yêu", "sang", "rẻ"],
                      "big_words": ["hời", "rẻ", "đỉnh", "xịn", "quá trời"], "every": 3, "closing": True},
            "sigh": {"on": True, "words": ["chật chội", "bí bách", "mệt", "mỏi", "lo", "khó", "vất vả", "đau lưng",
                                           "xuống cấp", "cũ kỹ", "tiếc", "buồn", "chán", "ngán", "phiền", "bực"]},
            "breath": {"on": True, "words": ["đặc biệt", "nhưng mà", "nhưng", "và đây", "bí mật", "bí quyết",
                                             "điều đặc biệt", "quan trọng nhất", "chưa hết", "thậm chí", "hơn thế nữa",
                                             "không chỉ vậy", "và điều"]},
            "pause_after_question": True,
            "min_gap": 2,
        },
        "emphasis": {"on": True, "numbers": True, "intensifiers": True, "superlative": True,
                     "words": ["miễn phí", "duy nhất", "trọn đời", "chính hãng"]},
        "custom": [],
    }


def normalize_rules(r):
    """Gop voi mac dinh, loc du lieu xau. Tra ve bo quy tac day du."""
    d = default_rules()
    if not isinstance(r, dict):
        return d

    def words(x):
        if isinstance(x, str):
            x = re.split(r"[,\n]", x)
        return [w.strip() for w in (x or []) if isinstance(w, str) and w.strip()][:300]
    if isinstance(r.get("emotions"), dict) and r["emotions"]:
        em = {}
        for k, v in r["emotions"].items():
            k = _key(k)
            if not k or len(k) > 40 or not isinstance(v, dict):
                continue
            em[k] = {"words": words(v.get("words")), "model": str(v.get("model") or "")[:120].strip()}
        if em:
            if int(r.get("version") or 1) < 2:      # bang quy tac cu: bo sung cac cam xuc moi cua ban 2.10
                for k in NEW_EMOTIONS_V2:
                    em.setdefault(k, d["emotions"][k])
            d["emotions"] = em
    for k in ("question_emotion", "exclaim_emotion"):
        if k in r:
            d[k] = _key(r.get(k) or "")
    if isinstance(r.get("styles"), dict):
        for k in d["styles"]:
            v = r["styles"].get(k)
            if isinstance(v, dict):
                d["styles"][k] = {"opener": _key(v.get("opener") or d["styles"][k]["opener"]),
                                  "default": _key(v.get("default") or ""),
                                  "prefer": [_key(x) for x in (v.get("prefer") or []) if isinstance(x, str)]}
    if isinstance(r.get("closing"), dict):
        c = r["closing"]
        d["closing"]["words"] = words(c.get("words", d["closing"]["words"]))
        if isinstance(c.get("emotion"), dict):
            for k in d["closing"]["emotion"]:
                if k in c["emotion"]:
                    d["closing"]["emotion"][k] = _key(c["emotion"][k] or "")
    if isinstance(r.get("sounds"), dict):
        so = r["sounds"]
        for k in ("laugh", "sigh", "breath"):
            if isinstance(so.get(k), dict):
                d["sounds"][k]["on"] = bool(so[k].get("on", True))
                d["sounds"][k]["words"] = words(so[k].get("words", d["sounds"][k]["words"]))
        lg = so.get("laugh") or {}
        if "big_words" in lg:
            d["sounds"]["laugh"]["big_words"] = words(lg["big_words"])
        try:
            d["sounds"]["laugh"]["every"] = max(1, min(20, int(lg.get("every", 3))))
            d["sounds"]["min_gap"] = max(1, min(10, int(so.get("min_gap", 2))))
        except (TypeError, ValueError):
            pass
        d["sounds"]["laugh"]["closing"] = bool(lg.get("closing", True))
        d["sounds"]["pause_after_question"] = bool(so.get("pause_after_question", True))
    if isinstance(r.get("emphasis"), dict):
        e = r["emphasis"]
        for k in ("on", "numbers", "intensifiers", "superlative"):
            if k in e:
                d["emphasis"][k] = bool(e[k])
        if "words" in e:
            d["emphasis"]["words"] = words(e["words"])
    cus = []
    for c in r.get("custom") or []:
        if not isinstance(c, dict):
            continue
        ws, tag = words(c.get("words")), str(c.get("tag") or "").strip()
        pos = c.get("pos") if c.get("pos") in ("start", "end", "wrap") else "start"
        if ws and tag:
            if not (tag.startswith("[") or tag.startswith("<")):
                tag = f"[{tag}]"
            cus.append({"words": ws, "tag": tag[:80], "pos": pos, "on": bool(c.get("on", True))})
    d["custom"] = cus[:100]
    return d


def apply_custom_directions(rules):
    CUSTOM_DIRECTIONS.clear()
    for k, v in rules["emotions"].items():
        if v.get("model"):
            CUSTOM_DIRECTIONS[k] = v["model"]


def auto_tag(text, style="ban_hang", extras=True, rules=None):
    """Tra ve (van ban da chen the tieng Viet, thong ke). Chen theo bang quy tac (rules)."""
    R = rules or default_rules()
    style = style if style in R["styles"] else "ban_hang"
    no_laugh = style in NO_LAUGH_STYLES
    plain = re.sub(r" *\n *", "\n", re.sub(r"[ \t]+", " ", TOKEN_RE.sub(" ", text or ""))).strip()
    sty = R["styles"][style]
    opener, default = sty.get("opener") or None, sty.get("default") or None
    so, em = R["sounds"], R["emphasis"]
    closing_re = _words_re(R["closing"]["words"])
    closing_emo = R["closing"]["emotion"].get(style)
    custom = [dict(c, rx=_words_re(c["words"])) for c in R.get("custom", []) if c.get("on", True)]
    cur = None
    out, n_dir, n_snd, n_emp = [], 0, 0, 0
    sents = [m.group(0) for m in SENT_RE.finditer(plain)]
    real = [x for x in sents if x.strip() and x != "\n"]
    idx, since = 0, 99
    gap = so.get("min_gap", 2)
    last_snd, last_laugh, laughs = -99, -99, 0
    max_laughs = max(1, -(-len(real) // max(1, so["laugh"].get("every", 3))))
    for s in sents:
        if s == "\n":
            out.append("\n")
            continue
        if not s.strip():
            continue
        body = s.strip()
        idx += 1
        low = body.lower()
        is_last = idx == len(real)
        # quy tac rieng cua nguoi dung
        forced, c_pre, c_post = None, [], []
        for c in custom:
            m = c["rx"].search(body) if c["rx"] else None
            if not m:
                continue
            t = c["tag"]
            if c["pos"] == "wrap" and t.startswith("<") and not t.startswith("</"):
                name = t[1:-1]
                body = body[:m.start()] + f"<{name}>" + m.group(0) + f"</{name}>" + body[m.end():]
            elif c["pos"] == "start":
                if _is_direction(t) and _key(t[1:-1]) not in SOUNDS:
                    forced = _key(t[1:-1])
                else:
                    c_pre.append(t)
            else:
                c_post.append(t)
        sc = _score(body, style, R)
        if is_last and closing_emo and closing_re and closing_re.search(body):
            sc[closing_emo] = sc.get(closing_emo, 0) + 2.5
        best = max(sc, key=sc.get) if sc else None
        want = best if best and sc[best] >= 1.0 else None
        if idx == 1 and opener:
            want = want if (want and sc[want] >= 2.0) else opener
        if want is None and since >= 3 and default:
            want = default
        if forced:
            want = forced
        tag = ""
        if want and want != cur:
            tag = f"[{want}] "
            cur = want
            n_dir += 1
            since = 0
        else:
            since += 1
        pre, post = "", ""
        if extras:
            emo = cur or ""
            if LAUGH_RE.search(body):
                body = LAUGH_RE.sub(lambda m: (m.group(2) or ".") + " [cười]", body).strip()
                n_snd += 1
                last_laugh, laughs = idx, laughs + 1
            elif SIGH_RE.search(body):
                body = SIGH_RE.sub(lambda m: m.group(0) + " [thở dài]", body, count=1)
                n_snd += 1
                last_snd = idx
            elif not c_pre and not c_post:
                can_laugh = so["laugh"]["on"] and not no_laugh and idx - last_laugh >= gap and laughs < max_laughs and idx > 1
                if so["sigh"]["on"] and idx - last_snd >= gap and not body.endswith("?") and (
                        _has(low, so["sigh"]["words"], neg=True) or emo == "trầm buồn"):
                    pre = "[thở dài] "
                elif style in SUSPENSE_STYLES and idx > 1 and idx - last_snd >= gap and _has(low, SUSPENSE_WORDS):
                    pre = "[ngừng dài] "
                elif so["breath"]["on"] and idx - last_snd >= gap and idx > 1 and _has(low, so["breath"]["words"]):
                    pre = "[hít thở] "
                elif idx - last_snd >= gap and emo == "ngạc nhiên":
                    pre = "[ngừng ngắn] "
                if not pre and can_laugh and body.endswith("!") and (
                        _has(low, so["laugh"]["words"], neg=True) or emo in ("hào hứng", "vui vẻ")):
                    post = " [cười]" if (emo == "hào hứng" or _has(low, so["laugh"].get("big_words", []))) \
                        else " [cười khẽ]"
                elif not pre and can_laugh and so["laugh"].get("closing", True) and is_last \
                        and emo in ("ấm áp", "thuyết phục", "vui vẻ") and re.search(r"(nhé|nha|nhá|ạ)[!.]*$", low):
                    post = " [cười khẽ]"
                if pre:
                    n_snd += 1
                    last_snd = idx
                if post:
                    n_snd += 1
                    laughs += 1
                    last_laugh = idx
            if em.get("on", True):
                body, e = _emphasize(body, R)
                n_emp += int(e)
            if so.get("pause_after_question", True) and body.endswith("?") and not is_last and not post and not c_post:
                post = " [ngừng ngắn]"
                n_snd += 1
                last_snd = idx
        if c_pre:
            pre = " ".join(c_pre) + " " + pre
            n_snd += len(c_pre)
        if c_post:
            post = post + " " + " ".join(c_post)
            n_snd += len(c_post)
        lead = "" if (not out or out[-1].endswith("\n")) else " "
        out.append(lead + tag + pre + body + post)
    res = re.sub(r"[ \t]{2,}", " ", "".join(out)).strip()
    return res, {"directions": n_dir, "sounds": n_snd, "emphasis": n_emp, "sentences": len(real)}


# ---------------------------------------------------------------------------
# Chia doan: engine chi sinh toi da ~23 giay/lan -> tach theo cau, moi doan <= ~13 giay
# ---------------------------------------------------------------------------
SOUND_EN = set(SOUNDS.values())


def _is_direction(tag):
    if not tag.startswith("["):
        return False
    k = _key(tag[1:-1])
    return k not in SOUND_EN and k not in SOUNDS and "pause" not in k


def _words(s):
    return len(strip_tags(s).split())


def chunk_text(text, max_words=38):
    """Tach van ban (da quy doi the) thanh cac doan ngan; moi doan mang theo cam xuc dang ap dung."""
    text = (text or "").strip()
    if _words(text) <= max_words:
        return [text] if strip_tags(text) else []
    # 1) tach cau, khong cat giua the cap <x>..</x>
    pieces, buf, depth = [], "", 0
    for tok in re.split(r"(</?[a-z]+>|(?<=[.!?…])\s+|\n+)", text):
        if tok is None or tok == "":
            continue
        if re.fullmatch(r"<[a-z]+>", tok):
            depth += 1
        elif re.fullmatch(r"</[a-z]+>", tok):
            depth = max(0, depth - 1)
        if (tok.isspace() or tok.startswith("\n")) and depth == 0:
            if buf.strip():
                pieces.append(buf.strip())
            buf = ""
        else:
            buf += tok
    if buf.strip():
        pieces.append(buf.strip())
    # 2) cau qua dai -> tach o dau phay (ngoai the cap), roi tach cung theo so tu
    sents = []
    for p in pieces:
        if _words(p) <= max_words:
            sents.append(p)
            continue
        parts, cur, d = [], "", 0
        for tok in re.split(r"(</?[a-z]+>|(?<=[,;:])\s+)", p):
            if not tok:
                continue
            if re.fullmatch(r"<[a-z]+>", tok):
                d += 1
            elif re.fullmatch(r"</[a-z]+>", tok):
                d = max(0, d - 1)
            if tok.isspace() and d == 0 and _words(cur) >= 8:
                parts.append(cur.strip())
                cur = ""
            else:
                cur += tok
        if cur.strip():
            parts.append(cur.strip())
        for q in parts:
            w = q.split(" ")
            while _words(" ".join(w)) > max_words:
                parts_n = max_words
                sents.append(" ".join(w[:parts_n]))
                w = w[parts_n:]
            if w:
                sents.append(" ".join(w))
    # 3) gom cau thanh doan
    chunks, cur = [], ""
    for s in sents:
        if cur and _words(cur) + _words(s) > max_words:
            chunks.append(cur)
            cur = s
        else:
            cur = (cur + " " + s).strip()
    if cur:
        chunks.append(cur)
    # 4) moi doan bat dau bang cam xuc dang ap dung
    out, active = [], None
    for c in chunks:
        toks = TOKEN_RE.split(c)
        first_tag = next((t for i, t in enumerate(toks) if i % 2 == 1 and t.strip()), None)
        starts_with_dir = bool(first_tag) and c.startswith(first_tag) and _is_direction(first_tag)
        out.append(c if (starts_with_dir or not active) else f"{active} {c}")
        for i, t in enumerate(toks):
            if i % 2 == 1 and _is_direction(t):
                active = t
    return [c for c in out if strip_tags(c)]


def join_audio(parts, sr, gap=0.22, layout=None):
    """Noi cac doan: cat bot lang dau/cuoi moi doan, chen khoang nghi deu, giao nhau mem 15 ms.
    layout (list): ghi lai (vi tri bat dau trong file ghep, so mau bi cat o dau, do dai) cua tung doan."""
    out = []
    pos = 0
    fade = int(sr * 0.015)
    for k, w in enumerate(parts):
        w = np.asarray(w, dtype=np.float32)
        if w.size == 0:
            if layout is not None:
                layout.append((pos, 0, 0))
            continue
        a = 0
        env = np.abs(w)
        thr = max(1e-3, float(np.percentile(env, 99)) * 0.02)
        idx = np.where(env > thr)[0]
        if idx.size:
            a = max(0, idx[0] - int(sr * 0.08))
            b = min(len(w), idx[-1] + int(sr * 0.12))
            w = w[a:b].copy()
        if w.size > 2 * fade:
            w[:fade] *= np.linspace(0, 1, fade, dtype=np.float32)
            w[-fade:] *= np.linspace(1, 0, fade, dtype=np.float32)
        if out:
            out.append(np.zeros(int(sr * gap), dtype=np.float32))
            pos += int(sr * gap)
        if layout is not None:
            layout.append((pos, a, len(w)))
        out.append(w)
        pos += len(w)
    return np.concatenate(out) if out else np.zeros(0, dtype=np.float32)


OMNI_SOUND = {"laughs": "[laughter]", "chuckles": "[laughter]", "sigh": "[sigh]"}


def to_omni(text):
    """Van ban da quy doi cho Drama-3 -> dang OmniVoice doc duoc (bo chi dan, giu am thanh model hieu)."""
    if "[" not in (text or "") and "<" not in (text or ""):
        return text
    import expressive

    def sub(m):
        t = m.group(0)
        if t.startswith("<"):
            return ""
        inner = t[1:-1]
        k = _key(inner)
        if k in OMNI_SOUND:
            return " " + OMNI_SOUND[k] + " "
        if re.fullmatch(r"[A-Z0-9 ]+", inner) or ("[" + k + "]") in expressive.MODEL_TAGS:
            return t
        return " "
    return re.sub(r"\s{2,}", " ", TOKEN_RE.sub(sub, text)).strip()

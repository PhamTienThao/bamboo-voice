# -*- coding: utf-8 -*-
"""Tinh nang nang cao: cham diem giong (WavLM-SV), khu on (Sidon), cat cau tu ban ghi dai, chinh chat giong."""
import json
import logging
import os
import shutil
import threading
import time
import urllib.request

import numpy as np

log = logging.getLogger("studio.addons")

HF = "https://huggingface.co"
SIM_REPO = "microsoft/wavlm-base-plus-sv"
SIM_FILES = ["config.json", "preprocessor_config.json", "pytorch_model.bin"]
SIDON_REPO = "sarulab-speech/sidon-v0.1"


# ---------------------------------------------------------------------------
# Tai model (1 lan)
# ---------------------------------------------------------------------------
def download(repo, files, dest, progress=None):
    os.makedirs(dest, exist_ok=True)
    sizes = {}
    for f in files:
        out = os.path.join(dest, f)
        if os.path.isfile(out) and os.path.getsize(out) > 0:
            continue
        url = f"{HF}/{repo}/resolve/main/{f}"
        tmp = out + ".part"
        req = urllib.request.Request(url, headers={"User-Agent": "OmniVoiceStudio/2"})
        with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as fh:
            total = int(r.headers.get("Content-Length") or 0)
            got, last = 0, 0.0
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                fh.write(chunk)
                got += len(chunk)
                if progress and time.time() - last > 0.5:
                    last = time.time()
                    progress(f, got, total)
        os.replace(tmp, out)
        sizes[f] = got
    return dest


def _resample(wav, sr, target):
    if sr == target:
        return np.asarray(wav, dtype=np.float32)
    try:
        import librosa
        return librosa.resample(np.asarray(wav, dtype=np.float32), orig_sr=sr, target_sr=target).astype(np.float32)
    except Exception:  # noqa: BLE001
        n = int(len(wav) * target / sr)
        return np.interp(np.linspace(0, len(wav) - 1, n), np.arange(len(wav)), wav).astype(np.float32)


# ---------------------------------------------------------------------------
# Cham diem giong: dau van giong (x-vector) + do tuong dong cosine
# ---------------------------------------------------------------------------
class SpeakerSim:
    def __init__(self, models_dir, device=None):
        self.dir = os.path.join(models_dir, "wavlm-base-plus-sv")
        self.device = device
        self.model = None
        self.fe = None
        self.lock = threading.RLock()

    def ready(self):
        return all(os.path.isfile(os.path.join(self.dir, f)) for f in SIM_FILES)

    def ensure(self, progress=None):
        with self.lock:
            if self.model is not None:
                return
            if not self.ready():
                download(SIM_REPO, SIM_FILES, self.dir, progress)
            import torch
            from transformers import AutoFeatureExtractor, WavLMForXVector
            dev = self.device or ("cuda" if torch.cuda.is_available() else "cpu")
            self.fe = AutoFeatureExtractor.from_pretrained(self.dir)
            self.model = WavLMForXVector.from_pretrained(self.dir).to(dev).eval()
            self.dev = dev

    def embed(self, wav, sr):
        import torch
        self.ensure()
        x = _resample(wav, sr, 16000)
        x = x[: 16000 * 20]
        if len(x) < 16000 * 0.8:
            x = np.pad(x, (0, int(16000 * 0.8) - len(x)))
        with self.lock, torch.inference_mode():
            inp = self.fe(x, sampling_rate=16000, return_tensors="pt", padding=True)
            inp = {k: v.to(self.dev) for k, v in inp.items()}
            e = self.model(**inp).embeddings[0].float().cpu().numpy()
        n = np.linalg.norm(e)
        return e / n if n > 0 else e

    def unload(self):
        with self.lock:
            self.model, self.fe = None, None


class MockSim(SpeakerSim):
    """Mo phong de kiem thu: dac trung pho tan so."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)

    def ready(self):
        return True

    def ensure(self, progress=None):
        pass

    def embed(self, wav, sr):
        x = np.asarray(wav, dtype=np.float32)[: sr * 10]
        spec = np.abs(np.fft.rfft(x, n=4096))
        bins = np.array_split(spec[:400], 32)
        e = np.log1p(np.array([b.mean() for b in bins]))
        e = e - e.mean()
        n = np.linalg.norm(e)
        return e / n if n > 0 else e


def cos(a, b):
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))


def pct(sim, baseline):
    """Diem % = do giong / do giong tu nhien cua chinh nguoi do (gioi han 0-100)."""
    if baseline is None or baseline <= 0.05:
        baseline = 0.9
    return int(round(max(0.0, min(1.0, sim / baseline)) * 100))


# ---------------------------------------------------------------------------
# Khu on giong mau (Sidon)
# ---------------------------------------------------------------------------
class Denoiser:
    def __init__(self, models_dir):
        self.dir = os.path.join(models_dir, "sidon-v0.1")
        self.proc = None

    def files(self):
        import torch
        suf = "cuda" if torch.cuda.is_available() else "cpu"
        return [f"feature_extractor_{suf}.pt", f"decoder_{suf}.pt"], suf

    def ensure(self, progress=None):
        files, suf = self.files()
        download(SIDON_REPO, files, self.dir, progress)
        if self.proc is None:
            from omnivoice.scripts.denoise_audio import SpeechDenoisingProcessor
            self.proc = SpeechDenoisingProcessor(os.path.join(self.dir, files[0]), os.path.join(self.dir, files[1]),
                                                 "cuda" if suf == "cuda" else "cpu")

    def process(self, wav, sr, out_sr=24000, progress=None, chunk_sec=20, overlap_sec=1.0):
        import torch
        self.ensure(progress)
        x = _resample(wav, sr, 16000)
        n16 = len(x)
        L, OV = int(16000 * chunk_sec), int(16000 * overlap_sec)
        step = max(1, L - OV)
        R = 48000
        y48 = np.zeros(int(round(n16 * R / 16000)), dtype=np.float32)
        starts = list(range(0, max(1, n16 - OV), step)) or [0]
        for i, k in enumerate(starts):
            seg = torch.from_numpy(x[k:k + L].copy())
            y = self.proc.process(seg, 16000).numpy().astype(np.float32)
            a = int(round(k * R / 16000))
            y = y[: max(0, len(y48) - a)]
            if i > 0 and OV > 0:  # chuyen mot o vung chong len -> khong "tach" o cho noi
                ov = min(int(OV * R / 16000), y.size)
                ramp = np.linspace(0.0, 1.0, ov, dtype=np.float32)
                y48[a:a + ov] = y48[a:a + ov] * (1 - ramp) + y[:ov] * ramp
                y48[a + ov:a + y.size] = y[ov:]
            else:
                y48[a:a + y.size] = y
            if progress:
                progress("khu_on", min(n16, k + L), n16)
        y = _resample(y48, R, out_sr) if out_sr != R else y48
        peak = float(np.abs(y).max() or 1.0)
        return (y / peak * 0.9).astype(np.float32) if peak > 0.99 else y.astype(np.float32)

    def unload(self):
        self.proc = None
        try:
            import torch
            torch.cuda.empty_cache()
        except Exception:  # noqa: BLE001
            pass


class MockDenoiser(Denoiser):
    def ensure(self, progress=None):
        pass

    def process(self, wav, sr, out_sr=24000, progress=None, chunk_sec=20):
        time.sleep(0.3)
        return _resample(wav, sr, out_sr)


# ---------------------------------------------------------------------------
# Loc on HarmoChrono (VoVanPhuc/HarmoChrono) - ONNX, chay CPU, 48 kHz
# Ma nguon Apache-2.0; trong so CC-BY-NC-SA-4.0 (phi thuong mai).
# ---------------------------------------------------------------------------
HARMO_REPO = "VoVanPhuc/HarmoChrono"
HARMO_PKGS = ["onnxruntime>=1.18.0", "harmochrono>=1.0.0"]
# che do -> (ban mo hinh, kieu so). FP32 = do chinh xac day du nhu ban demo; INT8 = ban nen (kem hon voi tieng nguoi noi chuyen xung quanh)
HARMO_MODES = {"max": ("pro", "fp32"), "pro": ("pro", "int8"), "base": ("base", "int8")}
HARMO_MODELS = {"max": "Pro FP32 – chất lượng tối đa", "pro": "Pro INT8 – cân bằng", "base": "Base INT8 – nhanh"}
HARMO_SIZE_MB = {"max": 92, "pro": 27, "base": 16}
FFMPEG_PKG = "imageio-ffmpeg>=0.5.1"


def _uv_exe(data_dir):
    for c in (os.path.join(data_dir, "uv", "uv.exe"), os.path.join(data_dir, "uv", "uv"), shutil.which("uv") or ""):
        if c and os.path.isfile(c):
            return c
    return None


def pip_install(data_dir, pkgs, progress=None):
    """Cai them goi vao moi truong Python dang chay (dung uv di kem ban cai)."""
    import subprocess
    import sys
    uv = _uv_exe(data_dir)
    if uv:
        cmd = [uv, "pip", "install", "--python", sys.executable, *pkgs]
    else:
        cmd = [sys.executable, "-m", "pip", "install", *pkgs]
    if progress:
        progress("cai_goi", 0, 0)
    flags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
    env = dict(os.environ)
    env.pop("HF_HUB_OFFLINE", None)
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=flags, env=env, timeout=1800)
    if r.returncode != 0:
        tail = (r.stderr or r.stdout or "").strip().splitlines()[-6:]
        raise RuntimeError("Không cài được thư viện (" + ", ".join(pkgs) + "). Kiểm tra Internet.\n" + "\n".join(tail))
    import importlib
    importlib.invalidate_caches()


def ffmpeg_exe(data_dir=None, install=False, progress=None):
    """Duong dan ffmpeg: co san tren may / imageio-ffmpeg (tu cai neu install=True)."""
    w = shutil.which("ffmpeg")
    if w:
        return w
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001
        if not install or not data_dir:
            return None
    pip_install(data_dir, [FFMPEG_PKG], progress)
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


class HarmoDenoiser:
    """Bo loc on giong noi HarmoChrono. Tai ~16–27 MB model ONNX 1 lan, sau do chay offline."""

    def __init__(self, models_dir, data_dir):
        self.dir = os.path.join(models_dir, "HarmoChrono")
        self.data_dir = data_dir
        self.isos = {}
        self.lock = threading.RLock()

    @staticmethod
    def has_packages():
        try:
            import onnxruntime  # noqa: F401
            import harmochrono  # noqa: F401
            return True
        except Exception:  # noqa: BLE001
            return False

    def _cfg(self):
        try:
            with open(os.path.join(self.dir, "config.json"), encoding="utf-8") as f:
                return json.load(f)
        except Exception:  # noqa: BLE001
            return {}

    def _onnx_rel(self, mode, cfg=None):
        preset, variant = HARMO_MODES.get(mode, HARMO_MODES["max"])
        cfg = cfg if cfg is not None else self._cfg()
        m = (cfg.get("models") or {}).get(preset, {}).get("onnx_files") or cfg.get("onnx_files") or {}
        return m.get(variant) or f"{preset}/{'model.onnx' if variant == 'fp32' else 'model_' + variant + '.onnx'}"

    def ready(self, model="max"):
        return self.has_packages() and os.path.isfile(os.path.join(self.dir, self._onnx_rel(model)))

    def status(self):
        return {"packages": self.has_packages(),
                "models": {m: os.path.isfile(os.path.join(self.dir, self._onnx_rel(m))) for m in HARMO_MODELS}}

    def ensure(self, model="max", progress=None):
        if model not in HARMO_MODES:
            model = "max"
        if not self.has_packages():
            pip_install(self.data_dir, HARMO_PKGS, progress)
        os.makedirs(self.dir, exist_ok=True)
        try:
            if not os.path.isfile(os.path.join(self.dir, "config.json")):
                download(HARMO_REPO, ["config.json"], self.dir, progress)
            rel = self._onnx_rel(model)
            os.makedirs(os.path.dirname(os.path.join(self.dir, rel)), exist_ok=True)
            download(HARMO_REPO, [rel], self.dir, progress)
        except OSError as e:
            raise RuntimeError("Không tải được mô hình lọc ồn HarmoChrono (cần Internet ở lần dùng đầu tiên). "
                               f"Kiểm tra mạng rồi thử lại. Chi tiết: {e}") from e
        return model

    @staticmethod
    def _plan():
        """(so doan chay song song, so luong CPU moi doan) theo so nhan may: 2 nhan -> 1x2, 8 -> 4x2, 12+ -> 6x2."""
        cores = os.cpu_count() or 2
        nw = max(1, min(6, cores // 2))
        return nw, max(1, min(2, cores // nw))

    def _pool(self, model, n, threads):
        """n bo xu ly doc lap de chay song song nhieu doan."""
        from harmochrono import VoiceIsolator
        lst = self.isos.setdefault((model, threads), [])
        while len(lst) < n:
            lst.append(VoiceIsolator(os.path.join(self.dir, self._onnx_rel(model)), threads=threads, config=self._cfg(),
                                     device="cpu"))
        return lst[:n]

    CHUNK_S = 15.0   # do dai moi doan xu ly song song
    PRE_S = 2.5      # doan "khoi dong" truoc moi doan (cho mo hinh nam ngu canh), bo di sau khi loc
    XF_S = 0.05      # chuyen mot giua 2 doan

    def process(self, wav, sr, model="max", level=100.0, progress=None, check=None, out_sr=None, passes=1):
        """wav mono float32 -> loc on, giu nguyen do dai/thoi diem (da bu tre). Tra ve (y, sr_ra).
        passes=2: loc them 1 luot tren ket qua (manh hon, sach hon voi tap am day dac)."""
        model = self.ensure(model, progress)
        from harmochrono import runtime as hr
        R = hr.SAMPLE_RATE
        x = np.asarray(wav, dtype=np.float32)
        if x.ndim > 1:
            x = x.mean(axis=-1)
        y48 = hr._resample_audio(x, int(sr), R).astype(np.float32)
        passes = max(1, min(3, int(passes or 1)))
        for k in range(passes):
            def prog(f, got, total, k=k):
                if progress:
                    if f == "loc_on":
                        progress(f, k * total + got, passes * total)
                    else:
                        progress(f, got, total)
            y48 = self._run48(model, y48, level, prog, check)
        osr = int(out_sr or sr)
        y = hr._resample_audio(y48, R, osr).astype(np.float32) if osr != R else y48
        n = int(round(x.size * osr / sr))
        y = np.pad(y, (0, max(0, n - y.size)))[:n]
        return np.clip(y, -1.0, 1.0).astype(np.float32), osr

    def _run48(self, model, x48, level, progress=None, check=None):
        from concurrent.futures import ThreadPoolExecutor
        from harmochrono import runtime as hr
        R = hr.SAMPLE_RATE
        n48 = x48.size
        wet = max(0.0, min(100.0, float(level))) / 100.0
        L, P, XF = int(self.CHUNK_S * R), int(self.PRE_S * R), int(self.XF_S * R)
        bounds = [(a, min(n48, a + L)) for a in range(0, n48, L)] or [(0, 0)]
        if len(bounds) > 1 and bounds[-1][1] - bounds[-1][0] < R * 3:  # doan cuoi qua ngan -> gop
            bounds[-2] = (bounds[-2][0], bounds[-1][1])
            bounds.pop()
        with self.lock:
            nw, th = self._plan()
            nw = min(nw, len(bounds))
            isos = self._pool(model, nw, th)
            for iso in isos:
                iso.wet = wet
            free = list(range(nw))
            flock = threading.Lock()
            done = [0]
            t_last = [0.0]

            def run(k):
                if check:
                    check()
                a, b = bounds[k]
                e0 = min(n48, b + (XF if k < len(bounds) - 1 else 0))
                if a == 0:
                    # Dau file chua co gi phia truoc: cho mo hinh "lam quen" bang doan dau dao nguoc
                    # (cung loai tap am) roi bo di -> khong lot on 0.3–0.5s dau.
                    pre = x48[:min(P, n48)][::-1]
                    seg = np.concatenate([pre, x48[:e0]])
                    cut = pre.size
                else:
                    s0 = max(0, a - P)
                    seg = x48[s0:e0]
                    cut = a - s0
                with flock:
                    w = free.pop()
                try:
                    y = isos[w].process_array(seg, R, preserve_sample_rate=True)
                finally:
                    with flock:
                        free.append(w)
                        done[0] += 1
                        if progress and (time.time() - t_last[0] > 0.4 or done[0] == len(bounds)):
                            t_last[0] = time.time()
                            progress("loc_on", done[0], len(bounds))
                return y[cut:]

            if progress:
                progress("loc_on", 0, len(bounds))
            with ThreadPoolExecutor(nw) as ex:
                parts = list(ex.map(run, range(len(bounds))))
        y48 = np.zeros(n48, dtype=np.float32)
        for k, ((a, b), part) in enumerate(zip(bounds, parts)):
            seg = part[: min(part.size, n48 - a)]
            if k > 0 and XF > 0:
                ov = min(XF, seg.size)
                ramp = np.linspace(0.0, 1.0, ov, dtype=np.float32)
                y48[a:a + ov] = y48[a:a + ov] * (1 - ramp) + seg[:ov] * ramp
                y48[a + ov:a + seg.size] = seg[ov:]
            else:
                y48[a:a + seg.size] = seg
        return y48

    def unload(self):
        with self.lock:
            self.isos.clear()


# ---------------------------------------------------------------------------
# Khu on manh: MossFormer2_SE_48K (ClearerVoice-Studio, Alibaba) - Apache-2.0, dung duoc cho thuong mai.
# 55M tham so, mat na pho 48 kHz. Chay GPU neu co (CPU van chay duoc nhung cham).
# ---------------------------------------------------------------------------
MOSS_REPO = "alibabasglab/MossFormer2_SE_48K"
MOSS_PKGS = ["einops>=0.6", "rotary-embedding-torch==0.8.3"]


class MossDenoiser:
    SR = 48000
    WIN, HOP, NFFT, MELS = 1920, 384, 1920, 60
    ONE_SHOT_S, WINDOW_S = 20, 4   # nhu ban goc: <=20s xu ly 1 lan, dai hon truot cua so 4s (buoc 3s)

    def __init__(self, models_dir, data_dir):
        self.dir = os.path.join(models_dir, "MossFormer2_SE_48K")
        self.data_dir = data_dir
        self.model = None
        self.device = None
        self.lock = threading.RLock()

    @staticmethod
    def has_packages():
        try:
            import einops  # noqa: F401
            import rotary_embedding_torch  # noqa: F401
            return True
        except Exception:  # noqa: BLE001
            return False

    def _ckpt_name(self):
        try:
            with open(os.path.join(self.dir, "last_best_checkpoint"), encoding="utf-8") as f:
                return f.readline().strip() or None
        except OSError:
            return None

    def ready(self):
        n = self._ckpt_name()
        return self.has_packages() and bool(n) and os.path.isfile(os.path.join(self.dir, n))

    def ensure(self, progress=None):
        if not self.has_packages():
            pip_install(self.data_dir, MOSS_PKGS, progress)
        try:
            os.makedirs(self.dir, exist_ok=True)
            if not self._ckpt_name():
                download(MOSS_REPO, ["last_best_checkpoint"], self.dir, progress)
            name = self._ckpt_name()
            if not name:
                raise OSError("thiếu tên checkpoint")
            download(MOSS_REPO, [name], self.dir, progress)
        except OSError as e:
            raise RuntimeError("Không tải được mô hình lọc ồn MossFormer2 (cần Internet ở lần dùng đầu tiên). "
                               f"Kiểm tra mạng rồi thử lại. Chi tiết: {e}") from e
        if self.model is None:
            import torch
            from mossformer2.mossformer2_se_wrapper import MossFormer2_SE_48K
            m = MossFormer2_SE_48K(None).model
            ck = torch.load(os.path.join(self.dir, self._ckpt_name()), map_location="cpu", weights_only=False)
            pre = ck["model"] if isinstance(ck, dict) and "model" in ck else ck
            st = m.state_dict()
            miss = 0
            for k in st:  # giong cach nap cua ClearerVoice (bo/them tien to 'module.')
                for kk in (k, k.replace("module.", ""), "module." + k):
                    if kk in pre and st[k].shape == pre[kk].shape:
                        st[k] = pre[kk]
                        break
                else:
                    miss += 1
            if miss > len(st) * 0.05:
                raise RuntimeError(f"Mô hình MossFormer2 tải về không khớp ({miss}/{len(st)} tham số) – xoá thư mục {self.dir} rồi thử lại")
            m.load_state_dict(st)
            if torch.cuda.is_available():
                dev = "cuda"
            elif getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
                dev = "mps"
            else:
                dev = "cpu"
            self.model, self.device = m.eval().to(dev), dev
        return self.model

    def _one(self, seg):
        """seg: tensor 1-D (thang int16) -> tensor 1-D da khu on, cung do dai."""
        import torch
        import torchaudio
        fb = torchaudio.compliance.kaldi.fbank(seg.unsqueeze(0), dither=1.0, frame_length=self.WIN / self.SR * 1000,
                                               frame_shift=self.HOP / self.SR * 1000, num_mel_bins=self.MELS,
                                               sample_frequency=self.SR, window_type="hamming")
        tr = fb.transpose(0, 1)
        d1 = torchaudio.functional.compute_deltas(tr)
        d2 = torchaudio.functional.compute_deltas(d1)
        feats = torch.cat([fb, d1.transpose(0, 1), d2.transpose(0, 1)], dim=1).unsqueeze(0).to(self.device)
        with torch.inference_mode():
            mask = self.model(feats)[-1][0].float().cpu()          # [T, 961]
        win = torch.hamming_window(self.WIN, periodic=False)
        spec = torch.stft(seg, self.NFFT, self.HOP, self.WIN, center=False, window=win, return_complex=True)  # [961, T]
        t = min(spec.shape[1], mask.shape[0])
        out = spec[:, :t] * mask[:t].transpose(0, 1)
        return torch.istft(out, self.NFFT, self.HOP, self.WIN, window=win, center=False, length=seg.shape[0])

    def process(self, wav, sr, progress=None, check=None, out_sr=None):
        import torch
        with self.lock:
            self.ensure(progress)
            x = _resample(np.asarray(wav, dtype=np.float32), sr, self.SR).astype(np.float64)
            n = x.size
            x = x * 32768.0
            if n <= self.SR * self.ONE_SHOT_S:
                if progress:
                    progress("loc_on", 0, 1)
                y = self._one(torch.from_numpy(x).float()).numpy()
                if progress:
                    progress("loc_on", 1, 1)
            else:
                win = int(self.SR * self.WINDOW_S)
                stride = int(win * 0.75)
                t = n
                if t < win + stride:
                    x = np.concatenate([x, np.zeros(win + stride - t)])
                elif (t - win) % stride != 0:
                    x = np.concatenate([x, np.zeros(t - (t - win) // stride * stride)])
                audio = torch.from_numpy(x).float()
                t = audio.shape[0]
                y = np.zeros(t)
                give = (win - stride) // 2
                idx, steps, k = 0, max(1, (t - win) // stride + 1), 0
                while idx + win <= t:
                    if check:
                        check()
                    o = self._one(audio[idx:idx + win]).numpy()
                    if idx == 0:
                        y[:win - give] = o[:-give]
                    else:
                        y[idx + give:idx + win - give] = o[give:-give]
                    idx += stride
                    k += 1
                    if progress:
                        progress("loc_on", k, steps)
                y = y[:n]
            y = (y / 32768.0).astype(np.float32)
        osr = int(out_sr or sr)
        y = _resample(y, self.SR, osr) if osr != self.SR else y
        m = int(round(n * osr / self.SR))
        y = np.pad(y, (0, max(0, m - y.size)))[:m]
        return np.clip(y, -1.0, 1.0).astype(np.float32), osr

    def unload(self):
        with self.lock:
            self.model = None
            try:
                import torch
                torch.cuda.empty_cache()
            except Exception:  # noqa: BLE001
                pass


class MockMossDenoiser(MossDenoiser):
    @staticmethod
    def has_packages():
        return True

    def ready(self):
        return True

    def ensure(self, progress=None):
        return None

    def process(self, wav, sr, progress=None, check=None, out_sr=None):
        for k in range(5):
            time.sleep(0.05)
            if check:
                check()
            if progress:
                progress("loc_on", k + 1, 5)
        osr = int(out_sr or sr)
        return _resample(np.asarray(wav, dtype=np.float32) * 0.8, sr, osr), osr


def voice_polish(y, sr, hp=True, norm=True, target_lufs=-16.0):
    """Sau loc on: cat u tram duoi ~70 Hz va dua giong ve do to chuan (-16 LUFS, dinh -1 dB)."""
    y = np.asarray(y, dtype=np.float64)
    if hp:
        y = highpass(y, sr, 70.0)
    if norm:
        cur = lufs(y, sr)
        if cur > -60:
            g = 10 ** ((target_lufs - cur) / 20)
            y = limit(y * min(g, 10 ** (24 / 20)), sr, -1.0)
    return np.clip(y, -1.0, 1.0).astype(np.float32)


# Pho trung binh cua giong thu studio (dB, tuong doi so voi trung binh 300–3000 Hz), dai 1/3 octave.
STUDIO_BANDS = [63, 80, 100, 125, 160, 200, 250, 315, 400, 500, 630, 800, 1000, 1250, 1600, 2000, 2500, 3150,
                4000, 5000, 6300, 8000, 10000, 12500]
STUDIO_TARGET = [-14, -8, -3, 1, 4, 6, 6.5, 6.5, 6, 5.5, 4.5, 2.5, 0, -2.5, -5, -7, -9.5, -12,
                 -15, -18, -21, -25, -29, -34]


def _ltas_bands(x, sr):
    """Pho trung binh dai han (chi khung co tieng) theo dai 1/3 octave, chuan hoa theo 300–3000 Hz."""
    n, hop = 4096, 2048
    if len(x) < n * 2:
        return None
    w = np.hanning(n)
    fr = np.lib.stride_tricks.sliding_window_view(x, n)[::hop] * w
    F = np.abs(np.fft.rfft(fr, axis=1)) ** 2
    e = F.sum(1)
    act = e > np.percentile(e, 40)
    if act.sum() < 4:
        return None
    P = F[act].mean(0)
    f = np.fft.rfftfreq(n, 1 / sr)
    b = np.array(STUDIO_BANDS, dtype=float)
    out = np.array([10 * np.log10(P[(f >= c / 2 ** (1 / 6)) & (f < c * 2 ** (1 / 6))].mean() + 1e-20) for c in b])
    return out - out[(b >= 300) & (b <= 3000)].mean()


def dehum(y, sr, max_tones=6, min_prom_db=14.0):
    """Cat u tram doc (bac 4, 75 Hz) + tu do va loc tieng u don tan 40–400 Hz
    (dien 50/60 Hz, quat, motor, tieng u ma bo tong hop giong cua Sidon sinh ra)."""
    from scipy.ndimage import median_filter
    from scipy.signal import butter, filtfilt, iirnotch, sosfiltfilt
    y = sosfiltfilt(butter(4, 75.0, "high", fs=sr, output="sos"), np.asarray(y, dtype=np.float64))
    n = min(len(y), int(sr * 30))
    if n < sr:
        return y
    F = np.abs(np.fft.rfft(y[:n] * np.hanning(n)))
    f = np.fft.rfftfreq(n, 1 / sr)
    db = 20 * np.log10(F + 1e-12)
    k = max(5, int(len(f) / (sr / 2) * 8))
    prom = db - median_filter(db, size=2 * k + 1)
    m = (f > 40) & (f < 400)
    found = []
    for i in np.argsort(prom * m)[::-1][:30]:
        if prom[i] < min_prom_db:
            break
        if all(abs(f[i] - g) > 4 for g in found):
            found.append(float(f[i]))
    for f0 in found[:max_tones]:
        b, a = iirnotch(f0, 30.0, sr)
        y = filtfilt(b, a, y)
    return y


def studio_polish(y, sr, gate=True, eq=True, dyn=True, target_lufs=-16.0):
    """Hoan thien "giong studio" sau loc on / phuc hoi:
    1) cat u < 70 Hz;  2) lam sach khoang lang (expander - xoa tieng xi nen giua cac cau);
    3) can mau giong theo pho giong thu studio: chi cat phan tram thua gay duc (<250 Hz), bu do ro 1–5 kHz;
    4) khu xi, nen nhe cho giong day - deu;  5) do to -16 LUFS, dinh -1 dB."""
    from scipy.ndimage import maximum_filter1d, uniform_filter1d
    from scipy.signal import firwin2, oaconvolve
    y = dehum(y, sr)
    if gate and len(y) > sr:
        hop = max(1, int(sr * 0.01))
        n = len(y) // hop
        env = 20 * np.log10(np.sqrt((y[: n * hop].reshape(n, hop) ** 2).mean(1)) + 1e-9)
        thr = np.percentile(env, 95) - 38
        g_db = np.clip((env - thr) * 2.0, -30, 0)
        g_db = uniform_filter1d(maximum_filter1d(g_db, 9), 5)   # giu tron dau/cuoi chu
        g = np.repeat(10 ** (g_db / 20), hop)
        y = y * np.pad(g, (0, len(y) - len(g)), mode="edge")
    if eq:
        b = np.array(STUDIO_BANDS, dtype=float)
        t = np.array(STUDIO_TARGET, dtype=float)
        for _ in range(2):  # 2 vong de hoi tu
            m = _ltas_bands(y, sr)
            if m is None:
                break
            d = t - m
            # Tram (<250 Hz): cat phan u/duc thua toi 10 dB, bu "than" giong toi 6 dB (giong dien thoai thieu tram -> day hon)
            corr = np.where(b < 250, np.clip(d, -10, 6) * 0.7, np.clip(d, -6, 8) * 0.8)
            corr = np.convolve(np.pad(corr, 1, mode="edge"), [0.25, 0.5, 0.25], mode="valid")  # lam muot
            nyq = sr / 2
            ok = b < nyq * 0.95
            fb = np.concatenate([[0], b[ok], [nyq]])
            gb = np.concatenate([[corr[ok][0]], corr[ok], [corr[ok][-1]]])
            fir = firwin2(4097, fb / nyq, 10 ** (gb / 20))
            y = oaconvolve(y, fir, mode="same")
    if dyn:
        y = deess(y, sr)
        y = compress(y, sr, threshold_db=-26.0, ratio=2.5, attack=0.006, release=0.14)
    cur = lufs(y, sr)
    if cur > -60:
        y = limit(y * min(10 ** ((target_lufs - cur) / 20), 10 ** (24 / 20)), sr, -1.0)
    return np.clip(y, -1.0, 1.0).astype(np.float32)


class MockHarmoDenoiser(HarmoDenoiser):
    @staticmethod
    def has_packages():
        return True

    def ready(self, model="max"):
        return True

    def ensure(self, model="max", progress=None):
        return model if model in HARMO_MODES else "max"

    def process(self, wav, sr, model="max", level=100.0, progress=None, check=None, out_sr=None, passes=1):
        n = 10
        for k in range(n):
            time.sleep(0.05)
            if check:
                check()
            if progress:
                progress("loc_on", k + 1, n)
        x = np.asarray(wav, dtype=np.float32)
        # "loc on" gia: giam nhe tieng nho (noise gate) de nghe thay khac biet
        env = np.convolve(np.abs(x), np.ones(480) / 480, mode="same")
        g = np.clip(env / (env.max() * 0.08 + 1e-9), 0, 1) ** (level / 100.0)
        y = x * g
        osr = int(out_sr or sr)
        return _resample(y, sr, osr).astype(np.float32), osr


# ---------------------------------------------------------------------------
# Cat ban ghi dai thanh cac cau 3-14 giay + danh gia chat luong
# ---------------------------------------------------------------------------
def split_speech(wav, sr, min_s=3.0, max_s=14.0):
    hop = int(sr * 0.02)
    n = len(wav) // hop
    if n < 10:
        return []
    fr = np.sqrt((wav[: n * hop].reshape(n, hop) ** 2).mean(axis=1) + 1e-12)
    db = 20 * np.log10(fr + 1e-9)
    thr = max(np.percentile(db, 95) - 35, np.percentile(db, 10) + 6)
    voiced = db > thr
    # khoang lang >= 0.25s la diem ngat
    segs, start, silence = [], None, 0
    for i, v in enumerate(voiced):
        if v:
            if start is None:
                start = i
            silence = 0
        elif start is not None:
            silence += 1
            if silence * 0.02 >= 0.25:
                segs.append((start, i - silence + 1))
                start, silence = None, 0
    if start is not None:
        segs.append((start, n))
    # gop doan ngan, chia doan dai
    out, cur = [], None
    for a, b in segs:
        if cur is None:
            cur = [a, b]
        elif (b - cur[0]) * 0.02 <= max_s and (cur[1] - cur[0]) * 0.02 < min_s + 3:
            cur[1] = b
        else:
            out.append(cur)
            cur = [a, b]
    if cur:
        out.append(cur)
    res = []
    for a, b in out:
        dur = (b - a) * 0.02
        if dur < min_s:
            continue
        if dur > max_s:
            # cat tai cho im nhat trong khoang max_s
            while (b - a) * 0.02 > max_s:
                lo, hi = a + int(6 / 0.02), a + int(max_s / 0.02)
                cut = lo + int(np.argmin(db[lo:hi])) if hi > lo else a + int(max_s / 0.02)
                res.append((a, cut))
                a = cut
            if (b - a) * 0.02 >= min_s:
                res.append((a, b))
        else:
            res.append((a, b))
    pad = int(0.08 / 0.02)
    return [(max(0, a - pad) * hop, min(n, b + pad) * hop) for a, b in res]


def clip_quality(x, sr):
    """Diem chat luong 0-1: du to, khong vo tieng, it tap am (ti le tieng noi/nen)."""
    if len(x) < sr:
        return 0.0, {}
    hop = int(sr * 0.02)
    n = len(x) // hop
    fr = np.sqrt((x[: n * hop].reshape(n, hop) ** 2).mean(axis=1) + 1e-12)
    db = 20 * np.log10(fr + 1e-9)
    snr = float(np.percentile(db, 90) - np.percentile(db, 10))
    level = float(np.percentile(db, 90))
    clip = float((np.abs(x) > 0.985).mean())
    q = min(1.0, max(0.0, (snr - 12) / 30))
    q *= 1.0 if level > -38 else 0.6
    q *= 1.0 if clip < 0.001 else 0.3
    return q, {"snr_db": round(snr, 1), "level_db": round(level, 1), "clip": round(clip * 100, 2)}


# ---------------------------------------------------------------------------
# Chat giong: am hon / sang hon (bo loc shelf kieu RBJ)
# ---------------------------------------------------------------------------
def _shelf(x, sr, f0, gain_db, kind):
    from scipy.signal import lfilter
    A = 10 ** (gain_db / 40)
    w0 = 2 * np.pi * f0 / sr
    alpha = np.sin(w0) / 2 * np.sqrt(2)
    c = np.cos(w0)
    sq = 2 * np.sqrt(A) * alpha
    if kind == "low":
        b = [A * ((A + 1) - (A - 1) * c + sq), 2 * A * ((A - 1) - (A + 1) * c), A * ((A + 1) - (A - 1) * c - sq)]
        a = [(A + 1) + (A - 1) * c + sq, -2 * ((A - 1) + (A + 1) * c), (A + 1) + (A - 1) * c - sq]
    else:
        b = [A * ((A + 1) + (A - 1) * c + sq), -2 * A * ((A - 1) + (A + 1) * c), A * ((A + 1) + (A - 1) * c - sq)]
        a = [(A + 1) - (A - 1) * c + sq, 2 * ((A - 1) - (A + 1) * c), (A + 1) - (A - 1) * c - sq]
    return lfilter(np.array(b) / a[0], np.array(a) / a[0], x)


def apply_tone(wav, sr, tone, amount=1.0):
    if not tone or tone == "natural" or len(wav) == 0 or amount <= 0:
        return wav
    x = np.asarray(wav, dtype=np.float64)
    peak0 = float(np.abs(x).max() or 1.0)
    if tone == "warm":
        x = _shelf(x, sr, 220, 3.5 * amount, "low")
        x = _shelf(x, sr, 6000, -2.5 * amount, "high")
    elif tone == "bright":
        x = _shelf(x, sr, 4500, 3.5 * amount, "high")
        x = _shelf(x, sr, 160, -1.5 * amount, "low")
    peak = float(np.abs(x).max() or 1.0)
    x = x * (peak0 / peak)
    return np.clip(x, -0.99, 0.99).astype(np.float32)


# ---------------------------------------------------------------------------
# Nhip doc: thoi luong co tieng noi (bo khoang lang) de tinh so tieng / giay
# ---------------------------------------------------------------------------
def active_speech(w, sr, gap_s=0.12):
    """So giay co tieng noi, bo cac khoang lang >= gap_s (ngat cau, dau phay) va lang dau/cuoi."""
    w = np.asarray(w, dtype=np.float32).reshape(-1)
    hop = max(1, int(sr * 0.02))
    n = len(w) // hop
    if n < 3:
        return len(w) / sr
    e = np.sqrt((w[: n * hop].reshape(n, hop) ** 2).mean(axis=1) + 1e-12)
    peak = float(np.percentile(e, 95))
    if peak <= 1e-5:
        return 0.0
    v = e > max(peak * 0.1, 1e-4)
    idx = np.flatnonzero(v)
    if not len(idx):
        return 0.0
    v = v[idx[0]: idx[-1] + 1].copy()
    # lap cac khoang lang ngan (giua cac am tiet) -> van tinh la dang noi
    maxgap = int(round(gap_s / 0.02))
    run = 0
    for i in range(len(v)):
        if not v[i]:
            run += 1
        else:
            if 0 < run < maxgap:
                v[i - run:i] = True
            run = 0
    return float(v.sum() * hop / sr)


def trim_edges(w, sr, keep_lead=0.02, keep_trail=0.04, thresh_db=-45.0):
    """Cat khoang lang dau/cuoi cau (model tu chen ~0.2 giay moi dau) -> khoang nghi giua cac cau dung bang so nguoi dung nhap."""
    w = np.asarray(w, dtype=np.float32).reshape(-1)
    if len(w) < sr // 10:
        return w
    hop = max(1, int(sr * 0.01))
    n = len(w) // hop
    e = np.sqrt((w[: n * hop].reshape(n, hop) ** 2).mean(axis=1) + 1e-12)
    peak = float(e.max())
    if peak <= 1e-5:
        return w
    thr = max(peak * (10 ** (thresh_db / 20.0)), 1e-5)
    idx = np.flatnonzero(e > thr)
    if not len(idx):
        return w
    a = max(0, idx[0] * hop - int(keep_lead * sr))
    b = min(len(w), (idx[-1] + 1) * hop + int(keep_trail * sr))
    out = w[a:b].copy()
    f = min(len(out) // 4, int(0.008 * sr))
    if f > 1:
        ramp = np.linspace(0.0, 1.0, f, dtype=np.float32)
        out[:f] *= ramp
        out[-f:] *= ramp[::-1]
    return out


# ---------------------------------------------------------------------------
# Hau ky: do do to (LUFS, chuan ITU-R BS.1770), loc tram, de-esser, nen, chan dinh
# ---------------------------------------------------------------------------
def _biquad(b, a, x):
    from scipy.signal import lfilter
    return lfilter(b, a, x)


def _k_weight(x, sr):
    """Bo loc K-weighting cua BS.1770 (shelf cao + loc thong cao)."""
    import math
    # shelf
    f0, G, Q = 1681.974450955533, 3.999843853973347, 0.7071752369554196
    K = math.tan(math.pi * f0 / sr)
    Vh = 10 ** (G / 20)
    Vb = Vh ** 0.4996667741545416
    a0 = 1 + K / Q + K * K
    b = [(Vh + Vb * K / Q + K * K) / a0, 2 * (K * K - Vh) / a0, (Vh - Vb * K / Q + K * K) / a0]
    a = [1, 2 * (K * K - 1) / a0, (1 - K / Q + K * K) / a0]
    y = _biquad(b, a, x)
    # high-pass
    f0, Q = 38.13547087602444, 0.5003270373238773
    K = math.tan(math.pi * f0 / sr)
    a0 = 1 + K / Q + K * K
    b = [1, -2, 1]
    a = [1, 2 * (K * K - 1) / a0, (1 - K / Q + K * K) / a0]
    return _biquad(b, a, y)


def lufs(x, sr):
    """Do to tich hop (LUFS) co cong -70/-10 LU. Tra ve -70 neu im lang."""
    x = np.asarray(x, dtype=np.float64).reshape(-1)
    if len(x) < sr * 0.4:
        x = np.pad(x, (0, int(sr * 0.4) - len(x)))
    y = _k_weight(x, sr)
    blk, hop = int(sr * 0.4), int(sr * 0.1)
    n = 1 + (len(y) - blk) // hop
    if n <= 0:
        return -70.0
    idx = np.arange(blk)[None, :] + hop * np.arange(n)[:, None]
    ms = (y[idx] ** 2).mean(axis=1)
    l = -0.691 + 10 * np.log10(ms + 1e-12)
    g = ms[l > -70]
    if not len(g):
        return -70.0
    rel = -0.691 + 10 * np.log10(g.mean()) - 10
    g2 = ms[(l > -70) & (l > rel)]
    if not len(g2):
        return -70.0
    return float(-0.691 + 10 * np.log10(g2.mean()))


def highpass(x, sr, fc=80.0):
    from scipy.signal import butter, sosfilt
    sos = butter(2, fc / (sr / 2), btype="high", output="sos")
    return sosfilt(sos, x)


def compress(x, sr, threshold_db=-20.0, ratio=3.0, attack=0.005, release=0.12, makeup_db=0.0, knee_db=6.0):
    """Nen dai dong (feed-forward, RMS ~10ms)."""
    from scipy.signal import lfilter
    x = np.asarray(x, dtype=np.float64)
    w = max(1, int(sr * 0.01))
    p = lfilter(np.ones(w) / w, [1], x * x)
    lev = 10 * np.log10(p + 1e-12)
    over = lev - threshold_db
    gr = np.where(over <= -knee_db / 2, 0.0,
                  np.where(over >= knee_db / 2, over * (1 - 1 / ratio),
                           (1 - 1 / ratio) * (over + knee_db / 2) ** 2 / (2 * knee_db)))
    # lam muot giam am (bat nhanh, nha cham)
    aa, ra = np.exp(-1.0 / (sr * attack)), np.exp(-1.0 / (sr * release))
    g = np.empty_like(gr)
    prev = 0.0
    # vong lap nhanh bang khoi 1ms de khong qua cham
    step = max(1, int(sr * 0.001))
    out = np.empty_like(gr)
    for i in range(0, len(gr), step):
        tgt = gr[i:i + step].max()
        c = aa if tgt > prev else ra
        c = c ** step
        prev = c * prev + (1 - c) * tgt
        out[i:i + step] = prev
    g = 10 ** ((-out + makeup_db) / 20)
    return x * g


def deess(x, sr, amount_db=6.0, f_lo=5000.0, f_hi=9000.0):
    """Giam am 'xi' (s, x, ch): nen rieng dai tan 5-9 kHz khi no noi troi."""
    from scipy.signal import butter, sosfiltfilt
    if sr < 2 * f_hi + 1000:
        return x
    sos = butter(2, [f_lo / (sr / 2), f_hi / (sr / 2)], btype="band", output="sos")
    band = sosfiltfilt(sos, x)
    w = max(1, int(sr * 0.005))
    from scipy.signal import lfilter
    eb = np.sqrt(lfilter(np.ones(w) / w, [1], band * band) + 1e-12)
    ef = np.sqrt(lfilter(np.ones(w) / w, [1], x * x) + 1e-12)
    ratio_db = 20 * np.log10(eb / ef)
    red_db = np.clip(ratio_db + 8.0, 0.0, amount_db)  # khi dai xi gan bang ca tin hieu -> giam
    g = 10 ** (-red_db / 20)
    return x - band * (1 - g)


def limit(x, sr, ceiling_db=-1.0, lookahead=0.005, release=0.05):
    """Chan dinh co nhin truoc - khong de vuot ceiling (xap xi true peak bang du phong 0.3 dB)."""
    from scipy.ndimage import maximum_filter1d
    from scipy.signal import lfilter
    x = np.asarray(x, dtype=np.float64)
    c = 10 ** ((ceiling_db - 0.3) / 20)
    la = max(1, int(sr * lookahead))
    pk = maximum_filter1d(np.abs(x), size=2 * la + 1)
    need = np.minimum(1.0, c / np.maximum(pk, 1e-9))
    ra = np.exp(-1.0 / (sr * release))
    # giam ngay, hoi phuc tu tu
    g = need.copy()
    sm = lfilter([1 - ra], [1, -ra], need - 1.0) + 1.0
    g = np.minimum(need, sm)
    y = x * g
    return np.clip(y, -c, c)


MASTER_PRESETS = {
    "none":      None,
    "social":    {"label": "TikTok / Reels / Facebook", "lufs": -14.0, "hp": 80, "deess": 5.0, "comp": (-20, 3.0), "ceiling": -1.0},
    "youtube":   {"label": "YouTube", "lufs": -14.0, "hp": 70, "deess": 4.0, "comp": (-22, 2.2), "ceiling": -1.0},
    "ads":       {"label": "Quảng cáo (to, rõ)", "lufs": -12.0, "hp": 90, "deess": 6.0, "comp": (-18, 4.0), "ceiling": -1.0},
    "podcast":   {"label": "Podcast", "lufs": -16.0, "hp": 70, "deess": 4.0, "comp": (-22, 2.5), "ceiling": -1.0},
    "audiobook": {"label": "Sách nói", "lufs": -18.0, "hp": 60, "deess": 3.0, "comp": (-24, 2.0), "ceiling": -3.0},
}


def master(x, sr, preset):
    """Chuoi hau ky: loc tram -> de-esser -> nen -> chuan do to (LUFS) -> chan dinh. Tra (am thanh, thong tin)."""
    p = MASTER_PRESETS.get(preset or "none")
    x = np.asarray(x, dtype=np.float64).reshape(-1)
    if not p or len(x) < sr // 4:
        return x.astype(np.float32), None
    y = highpass(x, sr, p["hp"])
    y = deess(y, sr, p["deess"])
    # nen tuong doi theo muc to hien tai de an dinh voi moi muc dau vao
    cur = lufs(y, sr)
    if cur > -60:
        y = y * 10 ** ((-20.0 - cur) / 20)
    th, ra = p["comp"]
    y = compress(y, sr, th, ra)
    cur = lufs(y, sr)
    if cur > -60:
        y = y * 10 ** ((p["lufs"] - cur) / 20)
    y = limit(y, sr, p["ceiling"])
    # bu lai do to bi mat do chan dinh (1 vong)
    cur = lufs(y, sr)
    if cur > -60 and p["lufs"] - cur > 0.3:
        y = limit(y * 10 ** ((p["lufs"] - cur) / 20), sr, p["ceiling"])
    info = {"preset": preset, "lufs": round(lufs(y, sr), 1),
            "peak_db": round(float(20 * np.log10(max(1e-9, float(np.abs(y).max())))), 1)}
    return y.astype(np.float32), info


# ---------------------------------------------------------------------------
# Nhac nen tu ha am khi co giong (ducking)
# ---------------------------------------------------------------------------
def voice_activity(x, sr, thresh_rel_db=-35.0, hold=0.35):
    """Mang 0/1 theo tung mau: dang co giong noi (gop khoang lang ngan < hold giay)."""
    x = np.asarray(x, dtype=np.float64).reshape(-1)
    hop = max(1, int(sr * 0.02))
    n = int(np.ceil(len(x) / hop))
    pad = np.pad(x, (0, n * hop - len(x)))
    e = np.sqrt((pad.reshape(n, hop) ** 2).mean(axis=1) + 1e-12)
    peak = np.percentile(e, 95) if n else 0
    v = e > max(peak * 10 ** (thresh_rel_db / 20), 1e-4)
    h = int(round(hold / 0.02))
    idx = np.flatnonzero(v)
    for a, b in zip(idx[:-1], idx[1:]):
        if 1 < b - a <= h:
            v[a:b] = True
    return np.repeat(v.astype(np.float64), hop)[: len(x)]


def mix_music(voice, sr, music, msr, under_db=-12.0, open_db=-3.0, tail=2.5, fade_out=1.4, ramp=0.6,
              loop_xfade=0.8, ref_lufs=None):
    """Tron nhac nen duoi giong: khi co giong nhac thap hon giong 'under_db' (theo LUFS),
    khi giong nghi dai thi nhac len 'open_db'. Nhac lap neu ngan, keo dai 'tail' giay sau giong roi fade."""
    from scipy.signal import lfilter, resample_poly
    v = np.asarray(voice, dtype=np.float64).reshape(-1)
    m = np.asarray(music, dtype=np.float64).reshape(-1)
    if msr != sr:
        from math import gcd
        g = gcd(int(msr), int(sr))
        m = resample_poly(m, sr // g, msr // g)
    total = len(v) + int(sr * tail)
    # lap bai (cross-fade)
    if len(m) < total:
        xf = int(sr * loop_xfade)
        out = m.copy()
        while len(out) < total:
            nxt = m.copy()
            if xf and len(out) > xf and len(nxt) > xf:
                r = np.linspace(0, 1, xf)
                out[-xf:] = out[-xf:] * (1 - r) + nxt[:xf] * r
                out = np.concatenate([out, nxt[xf:]])
            else:
                out = np.concatenate([out, nxt])
        m = out
    m = m[:total]
    vl = ref_lufs if ref_lufs is not None else lufs(v, sr)
    ml = lufs(m, sr)
    if ml <= -60:
        return np.pad(v, (0, total - len(v))).astype(np.float32)
    base = 10 ** ((vl - ml) / 20)  # nhac = cung do to voi giong
    act = np.pad(voice_activity(v, sr), (0, total - len(v)))
    g_under, g_open = 10 ** (under_db / 20), 10 ** (open_db / 20)
    tgt = g_open + (g_under - g_open) * act
    # lam muot (ha nhanh hon len)
    a = np.exp(-1.0 / (sr * ramp / 3))
    sm = lfilter([1 - a], [1, -a], tgt - g_open) + g_open
    gain = np.minimum(sm, np.maximum(tgt, sm))
    gain[:int(sr * 0.05)] = gain[int(sr * 0.05)] if total > int(sr * 0.05) else gain[:int(sr * 0.05)]
    mm = m * base * gain
    fo = int(sr * fade_out)
    if fo and len(mm) > fo:
        mm[-fo:] *= np.linspace(1, 0, fo)
    fi = int(sr * 0.3)
    mm[:fi] *= np.linspace(0, 1, fi)
    vv = np.pad(v, (0, total - len(v)))
    return (vv + mm).astype(np.float32)


def time_stretch(wav, sr, speed):
    """Doi toc do doc (speed > 1: nhanh hon) ma giu cao do. Dung ffmpeg atempo (on dinh cho giong noi)."""
    speed = float(speed)
    if abs(speed - 1.0) < 0.01 or len(wav) == 0:
        return wav
    speed = min(2.0, max(0.5, speed))
    exe = ffmpeg_exe()
    if exe:
        import subprocess
        try:
            p = subprocess.run([exe, "-v", "error", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "pipe:0",
                                "-filter:a", f"atempo={speed:.4f}", "-f", "f32le", "-ar", str(sr), "-ac", "1", "pipe:1"],
                               input=np.asarray(wav, dtype=np.float32).tobytes(), capture_output=True, timeout=120,
                               creationflags=0x08000000 if os.name == "nt" else 0)
            if p.returncode == 0 and p.stdout:
                return np.frombuffer(p.stdout, dtype=np.float32).copy()
        except Exception as e:  # noqa: BLE001
            log.warning("atempo loi: %s", e)
    try:
        import librosa
        return librosa.effects.time_stretch(np.asarray(wav, dtype=np.float32), rate=speed).astype(np.float32)
    except Exception as e:  # noqa: BLE001
        log.warning("Khong doi duoc toc do: %s", e)
        return wav


# ---------------------------------------------------------------------------
# EQ rieng cho tung giong (8 dai). Cong thuc giong het BiquadFilterNode cua trinh duyet
# (RBJ: shelf S=1, peaking Q) va thiet ke o 48 kHz -> nghe thu tren giao dien = ket qua that.
# ---------------------------------------------------------------------------
EQ_BANDS = ((100, "low"), (200, "peak"), (400, "peak"), (800, "peak"), (1600, "peak"),
            (3200, "peak"), (6400, "peak"), (10000, "high"))
EQ_Q = 1.2
EQ_SR = 48000
EQ_MAX_DB = 12.0


def eq_norm(eq):
    """Chuan hoa cau hinh EQ -> {"bands":[8 so dB], "preset":..} hoac None neu phang/khong hop le."""
    if not eq:
        return None
    bands = eq.get("bands") if isinstance(eq, dict) else eq
    try:
        g = [round(max(-EQ_MAX_DB, min(EQ_MAX_DB, float(x))), 1) for x in list(bands)[:len(EQ_BANDS)]]
    except (TypeError, ValueError):
        return None
    g += [0.0] * (len(EQ_BANDS) - len(g))
    if all(abs(x) < 0.05 for x in g):
        return None
    out = {"bands": g}
    if isinstance(eq, dict) and eq.get("preset"):
        out["preset"] = str(eq["preset"])[:40]
    return out


def _eq_coefs(f0, kind, gain_db, sr):
    A = 10 ** (gain_db / 40)
    w0 = 2 * np.pi * f0 / sr
    c, s = np.cos(w0), np.sin(w0)
    if kind == "peak":
        al = s / (2 * EQ_Q)
        b = [1 + al * A, -2 * c, 1 - al * A]
        a = [1 + al / A, -2 * c, 1 - al / A]
    else:
        al = s / 2 * np.sqrt(2)
        sq = 2 * np.sqrt(A) * al
        if kind == "low":
            b = [A * ((A + 1) - (A - 1) * c + sq), 2 * A * ((A - 1) - (A + 1) * c), A * ((A + 1) - (A - 1) * c - sq)]
            a = [(A + 1) + (A - 1) * c + sq, -2 * ((A - 1) + (A + 1) * c), (A + 1) + (A - 1) * c - sq]
        else:
            b = [A * ((A + 1) + (A - 1) * c + sq), -2 * A * ((A - 1) + (A + 1) * c), A * ((A + 1) + (A - 1) * c - sq)]
            a = [(A + 1) - (A - 1) * c + sq, 2 * ((A - 1) - (A + 1) * c), (A + 1) - (A - 1) * c - sq]
    return np.array(b) / a[0], np.array(a) / a[0]


def eq_apply(wav, sr, eq, invert=False):
    """Ap EQ cua giong len am thanh. Giu nguyen do to (RMS) de so sanh cong bang; chan dinh 0.98.
    invert=True: go bo dung EQ do (dung cho ngu canh cau truoc khi tao lai cau)."""
    eq = eq_norm(eq)
    if eq is None or wav is None or len(wav) == 0:
        return wav
    from scipy.signal import lfilter, resample_poly
    import math
    x = np.asarray(wav, dtype=np.float64).reshape(-1)
    sr = int(sr)
    up = sr != EQ_SR
    if up:
        g = math.gcd(sr, EQ_SR)
        y = resample_poly(x, EQ_SR // g, sr // g)
    else:
        y = x.copy()
    for (f0, kind), gain in zip(EQ_BANDS, eq["bands"]):
        if abs(gain) < 0.05:
            continue
        b, a = _eq_coefs(f0, kind, -gain if invert else gain, EQ_SR)
        y = lfilter(b, a, y)
    if up:
        y = resample_poly(y, sr // g, EQ_SR // g)[: len(x)]
        if len(y) < len(x):
            y = np.pad(y, (0, len(x) - len(y)))
    r0 = float(np.sqrt(np.mean(x ** 2)) or 0)
    r1 = float(np.sqrt(np.mean(y ** 2)) or 0)
    if r0 > 1e-6 and r1 > 1e-6:
        y = y * (r0 / r1)
    pk = float(np.abs(y).max() or 0)
    if pk > 0.98:
        y = y * (0.98 / pk)
    return y.astype(np.float32)

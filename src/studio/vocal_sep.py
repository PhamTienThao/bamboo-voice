# -*- coding: utf-8 -*-
"""Tach giong noi khoi nhac nen / tieng on nen bang Demucs (htdemucs_ft - mo hinh chuyen tach giong, MIT).

Mo hinh ~80 MB tai 1 lan tu may chu Meta. Chay GPU neu co (vai giay cho moi phut am thanh), CPU van chay duoc (cham hon).
"""
import logging
import os
import threading
import time
import urllib.request
import warnings

import numpy as np

log = logging.getLogger("studio.sep")

MODEL_FILE = "04573f0d-f3cf25b2.th"        # htdemucs_ft: mo hinh chuyen cho nguon "vocals"
MODEL_URL = "https://dl.fbaipublicfiles.com/demucs/hybrid_transformer/" + MODEL_FILE
MODEL_MIN_BYTES = 50_000_000


def _resample(x, sr, to):
    from audio_edit import resample
    return resample(x, sr, to)


class VocalSeparator:
    def __init__(self, models_dir):
        self.dir = os.path.join(models_dir, "demucs")
        self.path = os.path.join(self.dir, MODEL_FILE)
        self.model = None
        self.dev = "cpu"
        self.lock = threading.RLock()

    def ready(self):
        return os.path.isfile(self.path) and os.path.getsize(self.path) > MODEL_MIN_BYTES

    def download(self, progress=None):
        os.makedirs(self.dir, exist_ok=True)
        tmp = self.path + ".part"
        pos = os.path.getsize(tmp) if os.path.isfile(tmp) else 0
        for attempt in range(5):
            try:
                hdr = {"User-Agent": "OmniVoiceStudio/2"}
                if pos:
                    hdr["Range"] = f"bytes={pos}-"
                with urllib.request.urlopen(urllib.request.Request(MODEL_URL, headers=hdr), timeout=60) as r:
                    if pos and r.status != 206:
                        pos = 0
                    total = pos + int(r.headers.get("Content-Length") or 0)
                    with open(tmp, "ab" if pos else "wb") as f:
                        last = 0
                        while True:
                            b = r.read(1 << 20)
                            if not b:
                                break
                            f.write(b)
                            pos += len(b)
                            if progress and time.time() - last > 0.4:
                                last = time.time()
                                progress(pos, total)
                os.replace(tmp, self.path)
                return
            except Exception as e:  # noqa: BLE001
                log.warning("Tai mo hinh tach giong loi (lan %d): %s", attempt + 1, e)
                if attempt == 4:
                    raise RuntimeError(f"Không tải được mô hình tách giọng: {e}") from e
                time.sleep(3 + 3 * attempt)
                pos = os.path.getsize(tmp) if os.path.isfile(tmp) else 0

    def ensure(self, progress=None):
        with self.lock:
            if self.model is not None:
                return
            if not self.ready():
                self.download(progress)
            import torch
            from demucs.states import set_state  # noqa: F401  (dam bao goi demucs nay duoc nap)
            from demucs.states import load_model
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                try:
                    pkg = torch.load(self.path, map_location="cpu", weights_only=False)
                except TypeError:          # torch cu khong co weights_only
                    pkg = torch.load(self.path, map_location="cpu")
                model = load_model(pkg)
            model.eval()
            self.dev = "cuda" if torch.cuda.is_available() else "cpu"
            self.model = model.to(self.dev)
            log.info("Nap mo hinh tach giong (%s) tren %s", MODEL_FILE, self.dev)

    def unload(self):
        with self.lock:
            self.model = None
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:  # noqa: BLE001
            pass

    def process(self, wav, sr, progress=None, check=None, overlap=0.25):
        """Tra ve (giong_noi, nhac_nen) mono, cung sr voi dau vao."""
        import torch
        self.ensure()
        m = self.model
        msr = int(m.samplerate)
        x = _resample(np.asarray(wav, dtype=np.float32), sr, msr)
        n = len(x)
        mix = torch.from_numpy(np.stack([x, x])).float()             # [2, T] (mo hinh can stereo)
        ref = mix.mean(0)
        mean, std = float(ref.mean()), float(ref.std()) + 1e-8
        mix = (mix - mean) / std
        seg = int(float(m.segment) * msr)
        stride = max(1, int(seg * (1 - overlap)))
        vi = list(m.sources).index("vocals") if "vocals" in m.sources else len(m.sources) - 1
        out = torch.zeros(n)
        wsum = torch.zeros(n)
        # cua so tam giac de noi cac khuc muot
        w = torch.cat([torch.arange(1, seg // 2 + 1), torch.arange(seg - seg // 2, 0, -1)]).float()
        w = w / w.max()
        starts = list(range(0, max(1, n - seg + stride), stride)) or [0]
        dev = self.dev
        for i, s0 in enumerate(starts):
            if check:
                check()
            chunk = mix[:, s0:s0 + seg]
            L = chunk.shape[-1]
            if L < seg:
                chunk = torch.nn.functional.pad(chunk, (0, seg - L))
            with torch.inference_mode():
                try:
                    y = m(chunk[None].to(dev))[0, vi]            # [2, seg]
                except RuntimeError as e:
                    if "out of memory" not in str(e).lower() or dev == "cpu":
                        raise
                    log.warning("Het VRAM khi tach giong -> chuyen sang CPU")
                    torch.cuda.empty_cache()
                    dev = self.dev = "cpu"
                    self.model = m = m.to("cpu")
                    y = m(chunk[None])[0, vi]
            y = y.float().mean(0).cpu()[:L]
            out[s0:s0 + L] += y * w[:L]
            wsum[s0:s0 + L] += w[:L]
            if progress:
                progress(i + 1, len(starts))
        voc = (out / wsum.clamp_min(1e-6)) * std + mean
        voc = voc.numpy().astype(np.float32)
        voc = _resample(voc, msr, sr)[: len(wav)]
        if len(voc) < len(wav):
            voc = np.pad(voc, (0, len(wav) - len(voc)))
        music = np.asarray(wav, dtype=np.float32) - voc
        return voc, music


class MockVocalSeparator(VocalSeparator):
    """Gia lap de thu giao dien: loc thong thap/thong cao thay cho mo hinh."""

    def ready(self):
        return True

    def ensure(self, progress=None):
        pass

    def process(self, wav, sr, progress=None, check=None, overlap=0.25):
        from scipy.signal import butter, sosfiltfilt
        x = np.asarray(wav, dtype=np.float32)
        sos = butter(4, [120, 3800], btype="band", fs=sr, output="sos")
        v = sosfiltfilt(sos, x).astype(np.float32)
        for i in range(5):
            if check:
                check()
            time.sleep(0.1)
            if progress:
                progress(i + 1, 5)
        return v, x - v

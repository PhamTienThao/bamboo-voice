# -*- coding: utf-8 -*-
"""Lop boc model OmniVoice (that) va model gia lap (de kiem thu giao dien)."""
import json
import logging
import os
import math
import random
import threading
import time

import numpy as np

import asr_clean

log = logging.getLogger("studio.engine")

QUALITY_STEPS = {"fast": 16, "balanced": 24, "standard": 32}

WHISPER_LANG = {
    "vi": "vietnamese", "en": "english", "zh": "chinese", "yue": "cantonese", "ja": "japanese",
    "ko": "korean", "th": "thai", "id": "indonesian", "ms": "malay", "fr": "french",
    "de": "german", "es": "spanish", "pt": "portuguese", "it": "italian", "ru": "russian",
    "hi": "hindi", "km": "khmer", "lo": "lao", "tl": "tagalog", "fil": "tagalog",
    "nl": "dutch", "pl": "polish", "tr": "turkish", "uk": "ukrainian", "ar": "arabic",
}


def _asr_call(pipe, audio, lang=None, **kw):
    """Goi Whisper voi cac nguong chong 'bia' (bo qua doan khong co tieng, thu lai khi lap/kem tin cay).
    Neu ban transformers khong ho tro cac tham so nay thi goi kieu cu."""
    gk = {"task": "transcribe"}
    if lang:
        gk["language"] = lang
    strict = dict(gk, no_speech_threshold=0.6, logprob_threshold=-1.0, compression_ratio_threshold=1.8,
                  temperature=(0.0, 0.2, 0.4, 0.6), condition_on_prev_tokens=False)
    for g in (strict, gk):
        try:
            return pipe(audio, generate_kwargs=g, **kw)
        except Exception as e:  # noqa: BLE001
            log.warning("ASR (%s) loi: %s", "chong bia" if g is strict else "thuong", e)
            if g is gk:
                if lang:
                    return pipe(audio, **kw)
                raise


class BaseEngine:
    offloaded = False

    def transcribe_words_batch(self, segs, sr, language=None, cpu=False):
        return [self.transcribe_words(x, sr, language, cpu) for x in segs]

    def transcribe_words(self, wav, sr, language=None, cpu=False):
        """[{'w','a','b'}] - tung chu kem moc thoi gian (giay)."""
        text = self.transcribe(wav, sr, language)
        ws = text.split()
        d = len(wav) / sr
        if not ws:
            return []
        step = d / len(ws)
        return [{"w": w, "a": round(i * step, 3), "b": round((i + 0.85) * step, 3)} for i, w in enumerate(ws)]

    def transcribe_cpu(self, wav, sr, language=None):
        return self.transcribe(wav, sr, language)

    def drop_cpu_asr(self):
        pass

    def offload(self):
        pass

    def restore(self):
        pass

    sr = 24000
    ready = False
    status = "Đang khởi động…"
    device_label = ""
    error = None

    def __init__(self):
        self.ready_event = threading.Event()
        self.lock = threading.RLock()

    def wait_ready(self, timeout=None):
        return self.ready_event.wait(timeout)


class Engine(BaseEngine):
    """Model OmniVoice that."""

    def __init__(self, model_path, asr_path=None, device=None, warmup=True):
        super().__init__()
        self.model_path = model_path
        self.asr_path = asr_path
        self.req_device = device
        self.warmup = warmup
        self.model = None
        self.torch = None
        self.asr_loaded = False

    def load(self):
        try:
            self.status = "Đang nạp thư viện…"
            import torch
            from omnivoice import OmniVoice
            from omnivoice.utils.common import get_best_device

            self.torch = torch
            try:
                import transformers
                transformers.logging.set_verbosity_error()
            except Exception:  # noqa: BLE001
                pass
            self.device = self.req_device or get_best_device()
            dtype = torch.float16 if self.device != "cpu" else torch.float32
            if str(self.device).startswith("mps") and os.environ.get("OVS_MPS_FP32") == "1":
                dtype = torch.float32
            self.status = "Đang nạp model giọng nói vào " + ("GPU" if self.device != "cpu" else "CPU") + "…"
            kw = dict(device_map=self.device, dtype=dtype, load_asr=False)
            if self.asr_path:
                kw["asr_model_name"] = self.asr_path
            t0 = time.time()
            self.model = OmniVoice.from_pretrained(self.model_path, **kw)
            self.sr = int(self.model.sampling_rate)
            self.device_label = self._label()
            log.info("Model loaded in %.1fs on %s", time.time() - t0, self.device_label)
            if self.warmup or str(self.device).startswith("mps"):
                self.status = "Đang khởi động nhanh GPU…"
                bad = False
                try:
                    with self.lock:
                        out = self.model.generate(text="Xin chào các bạn.", language="vi", num_step=8)
                    a = np.asarray(out[0], dtype=np.float32)
                    bad = a.size == 0 or not np.isfinite(a).all() or float(np.abs(a).max()) < 1e-4
                except Exception as e:  # noqa: BLE001
                    log.warning("Warmup failed: %s", e)
                    bad = str(self.device).startswith("mps")
                if bad and dtype == torch.float16 and str(self.device).startswith("mps"):
                    # Chip Apple: neu fp16 cho ket qua hong -> nap lai bang fp32 (cham hon chut nhung chac chan)
                    log.warning("MPS fp16 output invalid -> reload in float32")
                    self.status = "Đang nạp lại model ở chế độ chính xác cao…"
                    del self.model
                    self.free_memory()
                    kw["dtype"] = torch.float32
                    self.model = OmniVoice.from_pretrained(self.model_path, **kw)
            self.ready = True
            self.status = "Sẵn sàng"
        except Exception as e:  # noqa: BLE001
            log.exception("Load model failed")
            self.error = f"{type(e).__name__}: {e}"
            self.status = "Lỗi nạp model"
        finally:
            self.ready_event.set()

    def _label(self):
        t = self.torch
        if str(self.device).startswith("cuda") and t.cuda.is_available():
            name = t.cuda.get_device_name(0).replace("NVIDIA ", "").replace("GeForce ", "")
            try:
                mem = t.cuda.get_device_properties(0).total_memory / 1024 ** 3
                return f"GPU {name} · {mem:.0f} GB"
            except Exception:  # noqa: BLE001
                return f"GPU {name}"
        if str(self.device).startswith("mps"):
            chip, mem = "Apple Silicon", ""
            try:
                import subprocess
                chip = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True).stdout.strip() or chip
                gb = int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True).stdout.strip()) / 1024 ** 3
                mem = f" · {gb:.0f} GB"
            except Exception:  # noqa: BLE001
                pass
            return f"{chip} (GPU){mem}"
        return {"cpu": "CPU (chậm)", "xpu": "Intel GPU"}.get(str(self.device), str(self.device))

    # --- ASR ---------------------------------------------------------------
    def _ensure_asr(self):
        if not self.asr_loaded:
            self.status = "Đang nạp bộ nhận dạng lời nói (lần đầu)…"
            self.model.load_asr_model()
            self.asr_loaded = True
            self.status = "Sẵn sàng"

    _cpu_asr = None
    _cpu_asr_lock = threading.Lock()

    def transcribe_cpu(self, wav, sr, language=None):
        """Nhan dang loi tren CPU (dung khi GPU dang danh cho giong Drama-3)."""
        with self._cpu_asr_lock:
            if self._cpu_asr is None:
                import torch
                from transformers import pipeline
                src = self.asr_path or "openai/whisper-large-v3-turbo"
                log.info("Nap Whisper tren CPU de tu nghe lai trong khi GPU chay Drama-3: %s", src)
                self._cpu_asr = pipeline("automatic-speech-recognition", model=src, device="cpu",
                                         torch_dtype=torch.float32)
            return self._run_asr(self._cpu_asr, wav, sr, language)

    def transcribe_words_batch(self, segs, sr, language=None, cpu=False, batch_size=4):
        """Chep loi nhieu khuc (<= 30 giay) cung luc tren GPU, kem moc thoi gian tung chu.
        Giai ma nhanh 1 luot (khong thu lai) - cac khuc da duoc cat theo cho co tieng noi nen it bi 'bia'."""
        if cpu:
            self.transcribe_cpu(np.zeros(1600, dtype=np.float32), 16000, language)
            pipe, lock = self._cpu_asr, self._cpu_asr_lock
            batch_size = 1
        else:
            with self.lock:
                self._ensure_asr()
                pipe = self.model._asr_pipe
            lock = self.lock
        lang = WHISPER_LANG.get((language or "").lower())
        gk = {"task": "transcribe"}
        if lang:
            gk["language"] = lang
        items, idx = [], []
        for i, w in enumerate(segs):
            x, ok = asr_clean.prep(w, sr, squeeze=False)
            if ok:
                items.append({"array": x, "sampling_rate": 16000})
                idx.append(i)
        out = [[] for _ in segs]
        if not items:
            return out
        with lock:
            try:
                res = pipe(items, batch_size=batch_size, return_timestamps="word", generate_kwargs=gk)
            except Exception as e:  # noqa: BLE001
                log.warning("Chep loi theo lo loi (%s) -> chep tung khuc", e)
                res = [pipe(it, return_timestamps="word", generate_kwargs=gk) for it in items]
        for i, r in zip(idx, res):
            dur = len(items[idx.index(i)]["array"]) / 16000
            ws = []
            for c in r.get("chunks") or []:
                t = (c.get("text") or "").strip()
                a, b = (c.get("timestamp") or (None, None))
                if not t or a is None:
                    continue
                if b is None:
                    b = min(dur, a + 0.4)
                ws.append({"w": t, "a": round(float(a), 3), "b": round(float(max(b, a + 0.05)), 3)})
            out[i] = asr_clean.clean_words(ws)
        return out

    def transcribe_words(self, wav, sr, language=None, cpu=False):
        """Nhan dang loi kem moc thoi gian tung chu (Whisper word timestamps)."""
        if cpu:
            self.transcribe_cpu(np.zeros(1600, dtype=np.float32), 16000, language)   # dam bao da nap
            pipe = self._cpu_asr
            lock = self._cpu_asr_lock
        else:
            with self.lock:
                self._ensure_asr()
                pipe = self.model._asr_pipe
            lock = self.lock
        x, ok = asr_clean.prep(wav, sr, squeeze=False)    # giu truc thoi gian, chi chuan am luong
        if not ok:
            return []
        audio = {"array": x, "sampling_rate": 16000}
        lang = WHISPER_LANG.get((language or "").lower())
        with lock:
            try:
                r = _asr_call(pipe, audio, lang, return_timestamps="word", chunk_length_s=30)
            except Exception as e:  # noqa: BLE001
                log.warning("Word timestamps loi (%s) -> thu khong chia khuc", e)
                r = _asr_call(pipe, audio, lang, return_timestamps="word")
        out = []
        dur = len(x) / 16000
        for c in r.get("chunks") or []:
            w = (c.get("text") or "").strip()
            a, b = (c.get("timestamp") or (None, None))
            if not w or a is None:
                continue
            if b is None:
                b = min(dur, a + 0.4)
            out.append({"w": w, "a": round(float(a), 3), "b": round(float(max(b, a + 0.05)), 3)})
        return asr_clean.clean_words(out)

    def drop_cpu_asr(self):
        if self._cpu_asr is not None:
            self._cpu_asr = None
            import gc
            gc.collect()

    def _run_asr(self, pipe, wav, sr, language=None):
        x, ok = asr_clean.prep(wav, sr)          # bo khoang lang + chuan am luong (nguyen nhan chinh gay 'bia')
        if not ok:
            return ""
        audio = {"array": x, "sampling_rate": 16000}
        kw = {"return_timestamps": True} if len(x) / 16000 > 28 else {}
        r = _asr_call(pipe, audio, WHISPER_LANG.get((language or "").lower()), **kw)
        return asr_clean.clean_text(r["text"])

    def transcribe(self, wav, sr, language=None):
        with self.lock:
            self._ensure_asr()
            return self._run_asr(self.model._asr_pipe, wav, sr, language)

    # --- prompt ------------------------------------------------------------
    def make_prompt(self, wav, sr, ref_text):
        import torch
        with self.lock:
            if not ref_text:
                # tu nhan dang (da bo lang + loc cau bia) thay vi de OmniVoice tu nghe
                self._ensure_asr()
                ref_text = self._run_asr(self.model._asr_pipe, wav, sr) or None
            return self.model.create_voice_clone_prompt(
                ref_audio=(torch.from_numpy(np.asarray(wav, dtype=np.float32)), sr),
                ref_text=ref_text or None,
                preprocess_prompt=True,
            )

    def vram_note(self):
        """' · VRAM 4.1/6.0 GB' (dinh cao tu lan do truoc) - de nhan biet tran VRAM."""
        try:
            t = self.torch
            if t is None or not t.cuda.is_available() or not str(self.device).startswith("cuda"):
                return ""
            peak = t.cuda.max_memory_reserved() / 1073741824
            total = t.cuda.get_device_properties(0).total_memory / 1073741824
            t.cuda.reset_peak_memory_stats()
            return f" · VRAM {peak:.1f}/{total:.1f} GB" + (" (GAN DAY!)" if peak > total * 0.92 else "")
        except Exception:  # noqa: BLE001
            return ""

    def estimate_duration(self, text, prompt=None, speed=1.0):
        """Do dai (giay) ma model tu uoc luong cho cau nay (theo so chu cai so voi giong mau)."""
        try:
            m = self.model
            rt = prompt.ref_text if prompt is not None else None
            n = prompt.ref_audio_tokens.size(-1) if prompt is not None else None
            tok = m._estimate_target_tokens(text, rt, n, speed=speed)
            return float(tok) / float(m.audio_tokenizer.config.frame_rate)
        except Exception:  # noqa: BLE001
            return None

    def context_prompt(self, base, wav, sr, text):
        """Giong mau + cau lien truoc (am thanh + loi) -> cau moi noi tiep dung tong va nhip."""
        import torch
        from omnivoice.models.omnivoice import VoiceClonePrompt
        with self.lock:
            p2 = self.model.create_voice_clone_prompt(
                ref_audio=(torch.from_numpy(np.asarray(wav, dtype=np.float32)), sr), ref_text=text, preprocess_prompt=True)
        dev = p2.ref_audio_tokens.device
        toks = torch.cat([base.ref_audio_tokens.to(dev), p2.ref_audio_tokens], dim=-1)
        return VoiceClonePrompt(ref_audio_tokens=toks, ref_text=base.ref_text.rstrip() + " " + p2.ref_text.strip(),
                                ref_rms=base.ref_rms)

    def save_prompt(self, prompt, path):
        prompt.save(path)

    @staticmethod
    def prompt_set_text(path, text):
        """Sua loi thoai mau ben trong prompt.pt (giu nguyen phan am thanh)."""
        import torch
        d = torch.load(path, map_location="cpu", weights_only=True)
        d["ref_text"] = text
        tmp = path + ".tmp"
        torch.save(d, tmp)
        os.replace(tmp, path)

    @staticmethod
    def prompt_check(path):
        """True neu prompt.pt doc duoc (dung khi nhap giong)."""
        import torch
        d = torch.load(path, map_location="cpu", weights_only=True)
        return isinstance(d, dict) and "ref_audio_tokens" in d

    def load_prompt(self, path):
        from omnivoice.models.omnivoice import VoiceClonePrompt
        p = VoiceClonePrompt.load(path)
        # Dua san len GPU 1 lan -> cac lan tao sau khong phai chep lai
        try:
            p.ref_audio_tokens = p.ref_audio_tokens.to(self.model.device)
        except Exception:  # noqa: BLE001
            pass
        return p

    @staticmethod
    def prompt_info(prompt):
        try:
            frames = int(prompt.ref_audio_tokens.shape[-1])
        except Exception:  # noqa: BLE001
            frames = 0
        return {"ref_text": getattr(prompt, "ref_text", ""), "ref_sec": round(frames / 25.0, 1)}

    # --- tao giong ---------------------------------------------------------
    def generate(self, texts, prompts=None, instructs=None, language=None, speeds=None,
                 durations=None, quality="standard", seed=None, advanced=None):
        from omnivoice import OmniVoiceGenerationConfig
        adv = advanced or {}
        cfg = OmniVoiceGenerationConfig(
            num_step=int(adv.get("num_step") or QUALITY_STEPS.get(quality, 32)),
            guidance_scale=float(adv.get("guidance_scale", 2.0)),
            denoise=bool(adv.get("denoise", True)),
            postprocess_output=bool(adv.get("postprocess", True)),
        )
        n = len(texts)
        kw = dict(text=list(texts), generation_config=cfg)
        if language:
            kw["language"] = language
        if prompts and any(p is not None for p in prompts):
            kw["voice_clone_prompt"] = list(prompts)
        if instructs and any(instructs):
            kw["instruct"] = [i or None for i in instructs]
        if durations and any(d for d in durations):
            kw["duration"] = [float(d) if d else None for d in durations]
        if speeds and any(s and abs(float(s) - 1.0) > 1e-3 for s in speeds):
            kw["speed"] = [float(s or 1.0) for s in speeds]
        with self.lock:
            if seed is not None:
                random.seed(seed)
                np.random.seed(seed % (2 ** 32))
                self.torch.manual_seed(seed)
            out = self.model.generate(**kw)
        assert len(out) == n
        return [np.asarray(a, dtype=np.float32).reshape(-1) for a in out]

    # --- nhuong GPU cho model khac (giong cam xuc Drama-3) ---------------------
    offloaded = False

    def offload(self):
        """Chuyen model OmniVoice sang RAM de GPU trong cho engine khac."""
        with self.lock:
            if self.model is None or self.offloaded or not str(self.device).startswith("cuda"):
                return
            t0 = time.time()
            if self.asr_loaded:
                try:
                    del self.model._asr_pipe
                except Exception:  # noqa: BLE001
                    pass
                self.asr_loaded = False
            self.model.to("cpu")
            self.offloaded = True
            self.free_memory()
            self.status = "Đang nhường GPU cho giọng cảm xúc"
            log.info("OmniVoice -> RAM (%.1fs)", time.time() - t0)

    def restore(self):
        with self.lock:
            if not self.offloaded:
                return
            t0 = time.time()
            self.status = "Đang nạp lại model giọng nói vào GPU…"
            try:
                self.model.to(self.device)
            except Exception as e:  # noqa: BLE001
                log.warning("Dua model ve GPU loi (%s) -> nap lai tu dau", e)
                self.model = None
                self.free_memory()
                self.ready = False
                self.ready_event.clear()
                self.offloaded = False
                self.load()
                return
            self.offloaded = False
            self.status = "Sẵn sàng"
            log.info("OmniVoice -> GPU (%.1fs)", time.time() - t0)

    def free_memory(self):
        try:
            import gc
            gc.collect()
            if self.torch.cuda.is_available():
                self.torch.cuda.empty_cache()
            elif hasattr(self.torch, "mps") and self.torch.backends.mps.is_available():
                self.torch.mps.empty_cache()
        except Exception:  # noqa: BLE001
            pass


# ---------------------------------------------------------------------------
class MockPrompt:
    def __init__(self, ref_text, ref_sec, pitch):
        self.ref_text, self.ref_sec, self.pitch = ref_text, ref_sec, pitch


class MockEngine(BaseEngine):
    """Gia lap model: tra ve am thanh tong hop de kiem thu giao dien khi khong co GPU."""

    def __init__(self, delay=1.0):
        super().__init__()
        self.delay = delay
        self.device_label = "Mô phỏng (không có model)"

    def load(self):
        self.status = "Đang nạp model giọng nói vào GPU…"
        time.sleep(self.delay * 2)
        self.ready = True
        self.status = "Sẵn sàng"
        self.ready_event.set()

    def transcribe(self, wav, sr, language=None):
        time.sleep(self.delay * 0.3)
        heard = getattr(self, "_heard", {}).get(id(wav))
        if heard is not None:
            return heard
        return "Đây là lời thoại được nhận dạng tự động từ giọng mẫu."

    def make_prompt(self, wav, sr, ref_text):
        time.sleep(self.delay * 2)
        pitch = 120 + (abs(hash(ref_text or "x")) % 140)
        return MockPrompt(ref_text or self.transcribe(wav, sr), round(len(wav) / sr, 1), pitch)

    def estimate_duration(self, text, prompt=None, speed=1.0):
        return max(1.0, len(text) * 0.065 / (speed or 1.0))

    def vram_note(self):
        return ""

    def context_prompt(self, base, wav, sr, text):
        time.sleep(self.delay * 0.1)
        return MockPrompt(base.ref_text + " " + text, base.ref_sec + len(wav) / sr, base.pitch)

    def save_prompt(self, prompt, path):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(prompt.__dict__, f, ensure_ascii=False)

    def load_prompt(self, path):
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return MockPrompt(d.get("ref_text", ""), d.get("ref_sec", 0), d.get("pitch", 180))

    @staticmethod
    def prompt_set_text(path, text):
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        d["ref_text"] = text
        with open(path, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)

    @staticmethod
    def prompt_check(path):
        with open(path, encoding="utf-8") as f:
            return isinstance(json.load(f), dict)

    @staticmethod
    def prompt_info(prompt):
        return {"ref_text": prompt.ref_text, "ref_sec": prompt.ref_sec}

    def generate(self, texts, prompts=None, instructs=None, language=None, speeds=None,
                 durations=None, quality="standard", seed=None, advanced=None):
        rng = random.Random(seed)
        outs = []
        steps = QUALITY_STEPS.get(quality, 32)
        time.sleep(self.delay * (0.5 + steps / 32.0) * (1 + 0.15 * len(texts)))
        for i, t in enumerate(texts):
            if "LOI" in t:
                raise RuntimeError("CUDA out of memory (mô phỏng)")
            sp = float((speeds or [1.0] * len(texts))[i] or 1.0)
            dur = (durations or [None] * len(texts))[i] or max(1.0, len(t) * 0.065 / sp)
            p = prompts[i] if prompts else None
            f0 = p.pitch if p is not None else rng.randint(110, 260)
            n = int(dur * self.sr)
            tt = np.arange(n) / self.sr
            env = 0.5 + 0.5 * np.sin(2 * math.pi * 3.0 * tt) ** 2
            wav = 0.25 * env * np.sin(2 * math.pi * f0 * tt * (1 + 0.02 * np.sin(2 * math.pi * 0.7 * tt)))
            wav = wav.astype(np.float32)
            # Mo phong loi doc thieu chu: van ban co "bỏ" bi mat chu do khi doc toc do binh thuong
            heard = t if not ("bỏ" in t and int((advanced or {}).get("num_step") or 32) < 40) else t.replace("bỏ", "")
            self._heard = getattr(self, "_heard", {})
            self._heard[id(wav)] = heard
            outs.append(wav)
        return outs

    def free_memory(self):
        pass

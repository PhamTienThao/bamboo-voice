# -*- coding: utf-8 -*-
"""OmniVoice Studio 2 - may chu web + giao dien tieng Viet cho model OmniVoice (k2-fsa).

Chay:  python studio/server.py --model <thu muc model> --asr-model <thu muc whisper> --data-dir <thu muc du lieu>
Kiem thu giao dien khong can GPU:  python studio/server.py --mock --data-dir /tmp/ovs
"""
import argparse
import asyncio
import collections
import datetime as dt
import difflib
import logging.handlers
import io
import json
import logging
import os
import queue
import math
import random
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
import unicodedata
import uuid
import zipfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import addons
import orbiq  # noqa: E402
import audio_edit  # noqa: E402
import vocal_sep  # noqa: E402
import expressive
import subtitles  # noqa: E402
import audio_io  # noqa: E402
from engine import QUALITY_STEPS  # noqa: E402
import vi_text  # noqa: E402
import slim  # noqa: E402
import updater  # noqa: E402

from starlette.applications import Starlette  # noqa: E402
from starlette.concurrency import run_in_threadpool  # noqa: E402
from starlette.requests import Request  # noqa: E402
from starlette.responses import FileResponse, JSONResponse, Response  # noqa: E402
from starlette.routing import Mount, Route  # noqa: E402
from starlette.staticfiles import StaticFiles  # noqa: E402

APP_VERSION = "1.0.1"


def _code_stamp():
    """Dau thoi gian cua ma nguon -> biet khi nao co ban cap nhat can khoi dong lai."""
    st = 0.0
    for r, _, files in os.walk(HERE):
        for f in files:
            if f.endswith((".py", ".js", ".css", ".html")):
                try:
                    st = max(st, os.path.getmtime(os.path.join(r, f)))
                except OSError:
                    pass
    return st


START_STAMP = _code_stamp()
APP_ID = "omnivoice-studio"
log = logging.getLogger("studio")

LANGUAGES = [
    ["vi", "Tiếng Việt"], ["", "Tự nhận diện"], ["en", "Tiếng Anh"], ["zh", "Tiếng Trung (Phổ thông)"],
    ["yue", "Tiếng Quảng Đông"], ["ja", "Tiếng Nhật"], ["ko", "Tiếng Hàn"], ["th", "Tiếng Thái"],
    ["id", "Tiếng Indonesia"], ["ms", "Tiếng Mã Lai"], ["km", "Tiếng Khmer"], ["lo", "Tiếng Lào"],
    ["fr", "Tiếng Pháp"], ["de", "Tiếng Đức"], ["es", "Tiếng Tây Ban Nha"], ["pt", "Tiếng Bồ Đào Nha"],
    ["it", "Tiếng Ý"], ["ru", "Tiếng Nga"], ["hi", "Tiếng Hindi"], ["ar", "Tiếng Ả Rập"],
    ["tr", "Tiếng Thổ Nhĩ Kỳ"], ["nl", "Tiếng Hà Lan"], ["pl", "Tiếng Ba Lan"], ["uk", "Tiếng Ukraina"],
]

DEFAULT_SETTINGS = {
    "language": "vi",
    "quality": "standard",
    "format": "wav",
    "normalize": True,
    "thousand": "nghìn",
    "odd": "lẻ",
    "batch_size": 2,
    "pause_ms": 400,
    "auto_trim": True,
    "preview_text": "Xin chào, đây là giọng đọc mẫu của tôi. Rất vui được làm việc cùng bạn.",
    "theme": "light",
    "output_dir": "",
    "auto_delete_days": 0,
    "check_words": True,
    "check_similarity": True,
    "min_similarity": 85,
    "tone": "natural",
    "after_done": "none",
    "sub_max_chars": 33,
    "sub_mode": "line",
    "sub_format": "srt",
    "denoise_engine": "harmo",   # khu on giong mau: harmo (HarmoChrono, nhe, CPU) | sidon (phuc hoi manh, GPU, ~1 GB)
    "denoise_model": "max",      # moss (MossFormer2, GPU) | max (HarmoChrono Pro FP32) | pro (Pro INT8) | base (Base INT8)
    "denoise_level": 100,        # muc loc 0–100
    "tts_engine": "drama",       # Doc van ban & Tao hang loat voi giong thu vien: drama (Drama-3 cam xuc) | omni (OmniVoice)
    "drama_temperature": 0.5,
    "sub_lines": "line1",        # phu de: line1 | line2 | line3 (so dong moi lan hien)
    "sub_words": 7,              # phu de: so tu toi da moi dong
    "update_repo": "",           # repo GitHub nhan cap nhat (de trong = mac dinh PhamTienThao/bamboo-voice)
    "update_token": "",          # ma truy cap GitHub (chi can khi repo rieng tu)
    "update_auto": True,         # tu kiem tra ban moi
}
# Tu ban 2.11: moi giong doc bang Drama-3, chat luong luon Chuan, file luon WAV
FORCED_SETTINGS = {"quality": "standard", "format": "wav", "tts_engine": "drama"}

AUTO = "__auto__"


# ---------------------------------------------------------------------------
# Tien ich
# ---------------------------------------------------------------------------
def now_iso():
    return dt.datetime.now().isoformat(timespec="seconds")


def slugify(text, maxlen=40):
    t = re.sub(r"\[[^\[\]\n]{0,80}\]|</?[^<>\n]{1,30}>", " ", text or "")   # bo the cam xuc [vui vẻ] <nhấn mạnh>
    t = t.replace("đ", "d").replace("Đ", "D")
    t = unicodedata.normalize("NFKD", t)
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"[^A-Za-z0-9]+", "_", t).strip("_")
    return (t[:maxlen].rstrip("_") or "audio")


def clean_name(name, maxlen=60):
    name = unicodedata.normalize("NFC", name or "")
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "", name).strip().strip(".")
    return name[:maxlen].strip()


def safe_filename(name, maxlen=80):
    n = clean_name(name, maxlen)
    return n or "audio"


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return default


def write_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def friendly_error(e):
    msg = str(e)
    low = msg.lower()
    if "out of memory" in low:
        return "Card đồ họa hết bộ nhớ. Hãy chia nhỏ văn bản, giảm 'Số đoạn xử lý cùng lúc' trong Cài đặt, hoặc tắt bớt phần mềm khác đang dùng GPU."
    if "unsupported instruct" in low or "conflicting instruct" in low:
        return "Mô tả giọng chưa hợp lệ. Hãy bỏ bớt một vài lựa chọn rồi thử lại."
    if "empty after silence removal" in low:
        return "Giọng mẫu gần như im lặng. Hãy chọn đoạn có tiếng nói rõ ràng."
    if "format not recognised" in low or "error opening" in low:
        return "Không đọc được file âm thanh. Hãy dùng file WAV, MP3, M4A hoặc video MP4."
    if isinstance(e, (ValueError, KeyError, FileNotFoundError, PermissionError)):
        return msg
    if msg.startswith(("Không ", "Chưa ")):  # thong bao da viet san bang tieng Viet
        return msg
    return f"{type(e).__name__}: {msg}"


# ---------------------------------------------------------------------------
# Kho du lieu
# ---------------------------------------------------------------------------
class Store:
    def __init__(self, data_dir):
        self.data_dir = os.path.abspath(data_dir)
        self.voice_dir = os.path.join(self.data_dir, "voices")
        self.default_out = os.path.join(self.data_dir, "outputs")
        self.settings_file = os.path.join(self.data_dir, "settings.json")
        self.out_dir = self.default_out
        custom = (read_json(self.settings_file, {}) or {}).get("output_dir") or ""
        if custom:
            try:
                os.makedirs(custom, exist_ok=True)
                self.out_dir = os.path.abspath(custom)
            except OSError:
                log.warning("Khong dung duoc thu muc ket qua %s, dung mac dinh", custom)
        self.tmp_dir = os.path.join(self.out_dir, ".tam")
        self.settings_file = os.path.join(self.data_dir, "settings.json")
        self.dict_file = os.path.join(self.data_dir, "tu_dien.json")
        self.stats_file = os.path.join(self.data_dir, "stats.json")
        for d in (self.voice_dir, self.out_dir, self.tmp_dir):
            os.makedirs(d, exist_ok=True)
        self.lock = threading.RLock()
        self._clean_tmp()

    def _clean_tmp(self):
        cutoff = time.time() - 1 * 86400
        for f in os.listdir(self.tmp_dir):
            p = os.path.join(self.tmp_dir, f)
            try:
                if os.path.getmtime(p) < cutoff:
                    os.remove(p) if os.path.isfile(p) else shutil.rmtree(p, ignore_errors=True)
            except OSError:
                pass

    # --- cai dat -----------------------------------------------------------
    def settings(self):
        s = dict(DEFAULT_SETTINGS)
        s.update(read_json(self.settings_file, {}) or {})
        s.update(FORCED_SETTINGS)
        return s

    def save_settings(self, data):
        s = self.settings()
        for k, v in (data or {}).items():
            if k in DEFAULT_SETTINGS:
                s[k] = v
        try:
            s["batch_size"] = max(1, min(8, int(s["batch_size"])))
            s["pause_ms"] = max(0, min(5000, int(s["pause_ms"])))
        except (TypeError, ValueError):
            s["batch_size"], s["pause_ms"] = 2, 400
        write_json(self.settings_file, s)
        return s

    def dictionary(self):
        d = read_json(self.dict_file, None)
        if d is None:
            d = list(vi_text.DEFAULT_DICTIONARY)
            write_json(self.dict_file, d)
        return d

    def save_dictionary(self, entries):
        clean = []
        for e in entries or []:
            a, b = (e.get("from") or "").strip(), (e.get("to") or "").strip()
            if a:
                clean.append({"from": a, "to": b})
        write_json(self.dict_file, clean)
        return clean

    # --- thong ke toc do ----------------------------------------------------
    def stats(self):
        return read_json(self.stats_file, {}) or {}

    def record_speed(self, chars, seconds, quality):
        if chars <= 0 or seconds <= 0:
            return
        with self.lock:
            st = self.stats()
            key = "sec_per_char_" + quality
            old = st.get(key)
            val = seconds / chars
            st[key] = val if old is None else old * 0.7 + val * 0.3
            st["count"] = int(st.get("count", 0)) + 1
            write_json(self.stats_file, st)

    # --- tu hay bi doc thieu (de goi y them vao tu dien) -------------------------
    def record_missing(self, phrases):
        with self.lock:
            st = self.stats()
            mw = st.get("missing_words", {})
            for ph in phrases or []:
                ph = (ph or "").strip().lower()
                if 0 < len(ph) <= 40:
                    mw[ph] = int(mw.get(ph, 0)) + 1
            st["missing_words"] = dict(sorted(mw.items(), key=lambda kv: -kv[1])[:300])
            write_json(self.stats_file, st)

    def dict_suggestions(self):
        st = self.stats()
        ign = set(st.get("ignored_words", []))
        have = {(e.get("from") or "").strip().lower() for e in self.dictionary()}
        out = [{"word": w, "count": c} for w, c in (st.get("missing_words") or {}).items()
               if c >= 2 and w not in ign and w not in have]
        return out[:40]

    def ignore_word(self, word):
        with self.lock:
            st = self.stats()
            ig = set(st.get("ignored_words", []))
            ig.add((word or "").strip().lower())
            st["ignored_words"] = sorted(ig)
            write_json(self.stats_file, st)

    # --- thu vien giong -----------------------------------------------------
    def vpath(self, name, *parts):
        name = clean_name(name)
        if not name:
            raise ValueError("Tên giọng không hợp lệ")
        return os.path.join(self.voice_dir, name, *parts)

    def voice_exists(self, name):
        return os.path.isfile(self.vpath(name, "prompt.pt"))

    def voice_meta(self, name):
        return read_json(self.vpath(name, "meta.json"), {}) or {}

    def set_voice_meta(self, name, meta):
        write_json(self.vpath(name, "meta.json"), meta)

    def voices(self):
        out = []
        for d in os.listdir(self.voice_dir):
            if d.startswith("."):
                continue
            p = os.path.join(self.voice_dir, d)
            if not os.path.isfile(os.path.join(p, "prompt.pt")):
                continue
            m = read_json(os.path.join(p, "meta.json"), {}) or {}
            ref = os.path.join(p, "ref.wav")
            ref_sec = m.get("ref_sec")
            if ref_sec is None and os.path.isfile(ref):
                ref_sec = round(audio_io.duration_of(ref), 1)
            out.append({
                "name": d,
                "source": m.get("source", "clone"),
                "ref_text": m.get("ref_text", ""),
                "language": m.get("language", ""),
                "instruct": m.get("instruct", ""),
                "note": m.get("note", ""),
                "favorite": bool(m.get("favorite", False)),
                "created": m.get("created", ""),
                "last_used": m.get("last_used", ""),
                "use_count": int(m.get("use_count", 0)),
                "ref_sec": ref_sec,
                "optimized": bool(m.get("optimized", False)),
                "has_preview": os.path.isfile(os.path.join(p, "preview.wav")),
                "eq": m.get("eq"),
                "sim_score": m.get("sim_score"), "pro": bool(m.get("pro")),
                "has_ref": os.path.isfile(ref),
                "pending": bool(m.get("pending")), "batch_file": m.get("batch_file", ""),
                "candidates": m.get("candidates") if m.get("pending") else None,
            })
        out.sort(key=lambda v: (not v["favorite"], -(dt.datetime.fromisoformat(v["last_used"] or v["created"] or "2000-01-01").timestamp())))
        return out

    def touch_voice(self, name):
        try:
            m = self.voice_meta(name)
            m["last_used"] = now_iso()
            m["use_count"] = int(m.get("use_count", 0)) + 1
            self.set_voice_meta(name, m)
        except Exception:  # noqa: BLE001
            pass

    # --- ket qua ------------------------------------------------------------
    def rel(self, path):
        """Duong dan ao: 'outputs/...' (thu muc ket qua, co the nam o o khac) hoac tuong doi voi thu muc cai."""
        p = os.path.abspath(path)
        if (p + os.sep).lower().startswith(self.out_dir.lower() + os.sep):
            sub = os.path.relpath(p, self.out_dir).replace("\\", "/")
            return "outputs" if sub == "." else "outputs/" + sub
        return os.path.relpath(p, self.data_dir).replace("\\", "/")

    def resolve(self, rel):
        rel = (rel or "").replace("\\", "/").lstrip("/")
        if rel == "outputs" or rel.startswith("outputs/"):
            base, sub = self.out_dir, rel[8:]
        else:
            base, sub = self.data_dir, rel
        p = os.path.abspath(os.path.join(base, sub))
        if not (p + os.sep).lower().startswith(base.lower() + os.sep) and p.lower() != base.lower():
            raise PermissionError("Đường dẫn không hợp lệ")
        return p

    def new_output_path(self, voice, text):
        ts = dt.datetime.now()
        base = f"{ts:%Y%m%d_%H%M%S}_{slugify(voice or 'giong', 16)}_{slugify(text, 32)}"
        p = os.path.join(self.out_dir, base)
        i = 1
        while any(os.path.exists(p + e) for e in (".wav", ".mp3")):
            i += 1
            p = os.path.join(self.out_dir, f"{base}_{i}")
        return p + ".wav"

    def history(self, q="", limit=300):
        q = (q or "").lower().strip()
        items = []
        for f in os.listdir(self.out_dir):
            p = os.path.join(self.out_dir, f)
            if f.startswith("."):
                continue
            if os.path.isdir(p):
                pj = read_json(os.path.join(p, "project.json"))
                if pj:
                    items.append({
                        "type": "project", "id": f, "time": pj.get("time", ""), "text": pj.get("text", ""),
                        "voice": pj.get("voice", ""), "file": pj.get("final"), "duration": pj.get("duration", 0),
                        "count": len(pj.get("segments", [])), "elapsed": pj.get("elapsed"),
                        "edits": sum(max(0, len(x.get("versions", [])) - 1) for x in pj.get("segments", [])),
                    })
                    continue
                m = read_json(os.path.join(p, "batch.json"))
                if not m:
                    continue
                items.append({
                    "type": "batch", "id": f, "time": m.get("time", ""), "title": m.get("title", f),
                    "count": m.get("count", 0), "ok": m.get("ok", 0), "merged": m.get("merged"),
                    "srt": m.get("srt"), "voices": m.get("voices", []), "text": m.get("title", ""),
                    "duration": m.get("duration", 0),
                })
            elif f.lower().endswith((".wav", ".mp3")):
                m = read_json(os.path.splitext(p)[0] + ".json", {}) or {}
                items.append({
                    "type": "single", "id": f, "file": self.rel(p), "time": m.get("time", ""),
                    "text": m.get("text", f), "voice": m.get("voice", ""), "mode": m.get("mode", ""),
                    "duration": m.get("duration") or round(audio_io.duration_of(p), 1),
                    "language": m.get("language", ""), "speed": m.get("speed", 1.0),
                    "quality": m.get("quality", ""), "seed": m.get("seed"), "elapsed": m.get("elapsed"),
                    "instruct": m.get("instruct", ""),
                })
        if q:
            items = [i for i in items if q in (i.get("text", "") + " " + str(i.get("voice", "")) + " " + i.get("title", "")).lower()]
        items.sort(key=lambda i: i.get("time") or "", reverse=True)
        return items[:limit]


# ---------------------------------------------------------------------------
# Hang doi cong viec
# ---------------------------------------------------------------------------
class Cancelled(Exception):
    pass


_YIELD = threading.local()


class no_yield:
    """Vung khong duoc nhuong cho tac vu uu tien (vd. dang nap/chuyen model GPU)."""
    def __enter__(self):
        _YIELD.depth = getattr(_YIELD, "depth", 0) + 1

    def __exit__(self, *a):
        _YIELD.depth = getattr(_YIELD, "depth", 1) - 1


class Job:
    def __init__(self, kind, title, fn):
        self.id = uuid.uuid4().hex[:12]
        self.kind, self.title, self.fn = kind, title, fn
        self.status = "queued"
        self.progress = 0.0
        self.message = "Đang chờ…"
        self.result = None
        self.error = None
        self.items = None
        self.created = time.time()
        self.started = None
        self.finished = None
        self.cancel_flag = False
        self.eta = None
        self.meta = {}
        self.worker = None
        self.paused_for = None     # id tac vu dang chay xen (khi bi tam dung de uu tien)

    def check(self):
        if self.cancel_flag:
            raise Cancelled()
        w = self.worker
        if w is not None and w.yield_to and w.current is self and getattr(_YIELD, "depth", 0) == 0 \
                and threading.current_thread() is w.thread:
            w.run_priority(self)
            if self.cancel_flag:
                raise Cancelled()

    def to_dict(self):
        return {
            "id": self.id, "kind": self.kind, "title": self.title, "status": self.status,
            "progress": round(self.progress, 4), "message": self.message, "result": self.result,
            "error": self.error, "items": self.items, "eta": self.eta, "meta": self.meta,
            "elapsed": round((self.finished or time.time()) - self.started, 1) if self.started else 0,
            "lane": self.worker.name if self.worker else "", "paused_for": self.paused_for,
            "pos": self.worker.position(self) if self.worker and self.status == "queued" else None,
        }


class Worker:
    """Hang doi tac vu. Thu tu chinh duoc (len/xuong/len dau). 'Uu tien chay ngay': tac vu dang chay
    tam dung o diem kiem tra ke tiep (job.check), tac vu uu tien chay xen, xong thi chay tiep tu cho dung."""

    def __init__(self, engine, jobs=None, wait_model=True, name="worker"):
        self.engine = engine
        self.name = name
        self.pend = []                       # tac vu dang cho, theo thu tu
        self.cv = threading.Condition()
        self.jobs = jobs if jobs is not None else collections.OrderedDict()
        self.current = None
        self.stack = []                      # cac tac vu dang tam dung (nhuong cho tac vu uu tien)
        self.yield_to = None
        self.on_idle = None
        self.before_job = None
        self.gpu_snapshot = None             # () -> trang thai GPU; dung de tra lai sau khi chay xen
        self.gpu_restore = None              # (job, trang_thai) -> None
        self.wait_model = wait_model  # hang doi phu (loc on chay CPU) khong can model giong noi
        self.thread = threading.Thread(target=self._loop, daemon=True, name=name)
        self.thread.start()

    def submit(self, kind, title, fn):
        job = Job(kind, title, fn)
        job.worker = self
        self.jobs[job.id] = job
        while len(self.jobs) > 200:
            self.jobs.popitem(last=False)
        with self.cv:
            self.pend.append(job)
            self.cv.notify()
        return job

    def pending(self):
        return sum(1 for j in self.jobs.values() if j.status in ("queued", "running", "paused"))

    def idle(self):
        with self.cv:
            return self.current is None and not any(not j.cancel_flag for j in self.pend)

    def position(self, job):
        with self.cv:
            live = [j for j in self.pend if not j.cancel_flag]
            return live.index(job) + 1 if job in live else None

    def move(self, job_id, to):
        """Doi thu tu 1 tac vu dang cho. to: 'up' | 'down' | 'top' | so thu tu (0 = dau)."""
        with self.cv:
            live = [j for j in self.pend if not j.cancel_flag]
            job = next((j for j in live if j.id == job_id), None)
            if job is None:
                return False
            i = live.index(job)
            n = {"up": i - 1, "down": i + 1, "top": 0, "bottom": len(live) - 1}.get(to, to)
            try:
                n = max(0, min(len(live) - 1, int(n)))
            except (TypeError, ValueError):
                return False
            live.pop(i)
            live.insert(n, job)
            self.pend = live
            return True

    def prioritize(self, job_id):
        """Len dau hang doi va tam dung tac vu dang chay de chay ngay."""
        if not self.move(job_id, "top"):
            return False
        cur = self.current
        if cur is not None and cur.status == "running":
            self.yield_to = job_id
            cur.message = "Đang tạm dừng để chạy tác vụ ưu tiên…"
        return True

    def run_priority(self, paused):
        """Goi tu paused.check(): chay xen tac vu uu tien ngay trong luong nay roi tra lai."""
        jid, self.yield_to = self.yield_to, None
        with self.cv:
            job = next((j for j in self.pend if j.id == jid and not j.cancel_flag), None)
            if job is None:
                return
            self.pend.remove(job)
        snap = None
        try:
            snap = self.gpu_snapshot() if self.gpu_snapshot else None
        except Exception:  # noqa: BLE001
            pass
        msg, prog = paused.message, paused.progress
        paused.status, paused.paused_for = "paused", job.id
        paused.message = f"Tạm dừng, nhường cho: {job.title}"
        self.stack.append(paused)
        log.info("Tam dung '%s' de chay uu tien '%s'", paused.title, job.title)
        try:
            self._run(job, nested=True)
        finally:
            self.stack.pop()
            self.current = paused
            paused.status, paused.paused_for = "running", None
            paused.message = "Đang chạy tiếp…" if msg.startswith("Đang tạm dừng") else msg
            paused.progress = prog
            if self.gpu_restore and not paused.cancel_flag:
                try:
                    paused.message = "Đang chạy tiếp, chuẩn bị lại model…"
                    with no_yield():
                        self.gpu_restore(paused, snap)
                    paused.message = msg if not msg.startswith("Đang tạm dừng") else "Đang chạy tiếp…"
                except Exception as e:  # noqa: BLE001
                    log.warning("Khoi phuc GPU sau khi chay xen: %s", e)

    def _loop(self):
        while True:
            with self.cv:
                while not self.pend:
                    self.cv.wait()
                job = self.pend.pop(0)
            if job.cancel_flag:
                job.status, job.message = "cancelled", "Đã hủy"
                continue
            self._run(job)
            with self.cv:
                empty = not any(not j.cancel_flag for j in self.pend)
            if empty and self.on_idle:
                try:
                    self.on_idle(job)
                except Exception as e:  # noqa: BLE001
                    log.warning("on_idle: %s", e)

    def _run(self, job, nested=False):
        if self.wait_model:
            self.engine.wait_ready()
            if not self.engine.ready:
                job.status, job.error = "error", "Model chưa nạp được: " + str(self.engine.error)
                return
        self.current = job
        job.status, job.started, job.message = "running", time.time(), "Đang xử lý…"
        try:
            if self.before_job:
                with no_yield():
                    self.before_job(job)
            job.result = job.fn(job)
            job.status, job.progress = "done", 1.0
            if not job.message or job.message.endswith("…"):
                job.message = "Hoàn tất"
        except Cancelled:
            job.status, job.message = "cancelled", "Đã dừng theo yêu cầu"
        except Exception as e:  # noqa: BLE001
            log.error("Job %s failed: %s\n%s", job.kind, e, traceback.format_exc())
            job.status, job.error = "error", friendly_error(e)
            if self.wait_model and not nested:
                self.engine.free_memory()
        finally:
            job.finished = time.time()
            self.current = None
            if self.yield_to == job.id:
                self.yield_to = None


# ---------------------------------------------------------------------------
# Kiem tra thieu chu: nghe lai bang Whisper va so voi van ban
# ---------------------------------------------------------------------------
TEST_SENTENCES = [
    "Xin chào, cảm ơn bạn đã dành thời gian lắng nghe. Hôm nay mình sẽ chia sẻ một vài điều thú vị.",
]


def fmt_t(sec):
    sec = int(sec)
    return f"{sec // 60}:{sec % 60:02d}"


# Cac cach tao lai lan luot khi phat hien thieu chu: cham hon mot chut (them thoi gian cho moi chu),
# tang so buoc giai ma va do bam van ban.
FIX_PLAN = [
    {"speed": 1.0},
    {"speed": 1.0, "steps": 40, "cfg": 2.5},
    {"speed": 0.95, "steps": 48, "cfg": 3.0},
    {"speed": 0.93, "steps": 48, "cfg": 2.5},
]


PACE_TOL = 0.2  # cau lech nhip qua 20% so voi trung binh -> tu chinh (khi tao lai tung cau)
PACE_FIX_TOL = 0.25  # luot cuoi cua doan van: chi chinh cau lech that su ro (> 25%)


def syl_count(t):
    """So tieng (am tiet) - tieng Viet moi tieng doc gan bang nhau."""
    return len(re.findall(r"[^\W_]+", expressive.strip_tags(t or "")))


def punct_count(t):
    """So cho ngat ben trong cau (dau phay, cham...) - khong tinh dau cuoi cau."""
    return len(re.findall(r"[,;:.!?…]+", (t or "").strip().rstrip(".!?…")))


def _median(xs):
    xs = sorted(xs)
    return xs[len(xs) // 2] if len(xs) % 2 else (xs[len(xs) // 2 - 1] + xs[len(xs) // 2]) / 2


def pace_stats(entries):
    """entries: [{syl, act, req}] -> (toc do trung binh tieng/giay, he so act/req)."""
    good = [e for e in entries if e and e.get("syl", 0) >= 4 and e.get("act", 0) > 0.3]
    rates = [e["syl"] / e["act"] / float(e.get("tempo") or 1.0) for e in good]  # bo phan toc do rieng nguoi dung chon
    ks = [e["act"] / e["req"] for e in good if e.get("req")]
    R = _median(rates) if len(rates) >= 2 else None
    k = _median(ks) if ks else None
    return R, k


def pace_dev(e, R):
    if not R or not e or e.get("syl", 0) < 3 or not e.get("act"):
        return None
    return e["syl"] / e["act"] / (R * float(e.get("tempo") or 1.0)) - 1.0


def speech_rms(w, sr):
    hop = max(1, int(sr * 0.02))
    n = len(w) // hop
    if n < 3:
        return float(np.sqrt(np.mean(w ** 2))) if len(w) else 0.0
    fr = np.sqrt((w[: n * hop].reshape(n, hop) ** 2).mean(axis=1))
    act = fr[fr > fr.max() * 0.15]
    return float(np.sqrt(np.mean(act ** 2))) if len(act) else 0.0


def _phon(x):
    x = x.replace("ph", "f").replace("gi", "z").replace("tr", "ch").replace("ng", "n").replace("nh", "n")
    for a, b in (("q", "k"), ("c", "k"), ("d", "z"), ("x", "s"), ("y", "i"), ("w", "u"), ("oo", "u"), ("ee", "i")):
        x = x.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", x.replace("h", ""))


def _sounds_alike(a, b):
    if not a or not b:
        return False
    a, b = _phon(a), _phon(b)
    return a == b or difflib.SequenceMatcher(a=a, b=b).ratio() >= 0.75


def _plain(w):
    w = w.replace("đ", "d")
    w = unicodedata.normalize("NFKD", w)
    return "".join(c for c in w if not unicodedata.combining(c))


def compare_words(expected, heard):
    exp_orig = re.findall(r"\w+", re.sub(r"\[[^\]]*\]", " ", (expected or "").lower()))
    exp = [_plain(w) for w in exp_orig]
    got = [_plain(w) for w in re.findall(r"\w+", (heard or "").lower())]
    sm = difflib.SequenceMatcher(a=exp, b=got, autojunk=False)
    matched = sum(b.size for b in sm.get_matching_blocks())
    missing = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "replace":
            # Cung mot tu nhung viet khac: "sô pha" ~ "sofa", "sô rum" ~ "showroom", "ti vi" ~ "tivi"
            if _sounds_alike("".join(exp[i1:i2]), "".join(got[j1:j2])):
                matched += i2 - i1
                continue
            if (i2 - i1) - (j2 - j1) >= 1:
                missing.append(" ".join(exp_orig[i1:i2]))
        elif tag == "delete":
            # chu bi "dinh" vao tu ben canh: "sô pha" -> "sofa" nam o khoi ke ben
            near = "".join(got[max(0, j1 - 1):j1 + 1])
            if near and _sounds_alike("".join(exp[max(0, i1 - 1):i2]), near):
                matched += i2 - i1
                continue
            missing.append(" ".join(exp_orig[i1:i2]))
    score = matched / max(1, len(exp))
    ok = (not missing and score >= 0.75) or score >= 0.97
    return {"score": round(score, 3), "missing": missing[:6], "heard": heard, "ok": bool(ok)}


def align_script(script, heard):
    """Tim doan trong loi thoai nguoi dung nhap (ca ban ghi) khop voi loi AI nghe duoc o 1 doan cat.
    Tra ve (doan loi thoai dung chinh ta, ty le khop 0..1) hoac (None, ty le)."""
    toks = re.findall(r"\S+", script or "")
    sp = [_plain(re.sub(r"\W+", "", t.lower())) for t in toks]
    hp = [_plain(w) for w in re.findall(r"\w+", (heard or "").lower())]
    if len(hp) < 2 or len(sp) < 2:
        return None, 0.0
    n = len(hp)
    sm = difflib.SequenceMatcher(autojunk=False)
    sm.set_seq2(hp)
    hs = set(hp)
    best = (0.0, 0, 0)
    step = 1 if len(sp) < 3000 else 2
    for i in range(0, max(1, len(sp) - max(1, n // 2) + 1), step):
        if sp[i] not in hs and (i + 1 >= len(sp) or sp[i + 1] not in hs):
            continue
        sm.set_seq1(sp[i:i + n])
        r = sm.ratio()
        if r > best[0]:
            best = (r, i, min(len(sp), i + n))
    if best[0] < 0.3:
        return None, best[0]
    _, i0, j0 = best
    # tinh chinh hai dau +-6 tu
    cand = best
    for i in range(max(0, i0 - 6), min(len(sp), i0 + 7)):
        for j in range(max(i + 1, j0 - 6), min(len(sp), j0 + 6) + 1):
            sm.set_seq1(sp[i:j])
            r = sm.ratio()
            if r > cand[0] + 1e-9:
                cand = (r, i, j)
    r, i, j = cand
    if r < 0.6:
        return None, r
    return " ".join(toks[i:j]).strip(), r


# ---------------------------------------------------------------------------
# Ung dung
# ---------------------------------------------------------------------------
class _NoJob:
    message = ""
    progress = 0
    cancel_flag = False

    def check(self):
        pass


class EngineRouter:
    """Cung giao dien voi Engine OmniVoice. Khi bat 'Drama-3' trong Cai dat, cau doc bang GIONG TRONG THU VIEN
    (Doc van ban, Tao hang loat, tao lai cau) duoc sinh bang Drama-3 qua Orbiq; moi buoc khac (tu dien, chuan hoa,
    tu nghe lai, cham giong, ghep file...) giu nguyen. Giong tu dong / thiet ke giong van dung OmniVoice.
    GPU duoc chuyen qua lai tu dong (chi khi can)."""

    def __init__(self, studio, omni):
        self.__dict__["studio"] = studio
        self.__dict__["omni"] = omni
        self.__dict__["voice_of"] = {}       # id(prompt) -> ten giong

    def __getattr__(self, k):
        return getattr(self.omni, k)

    def __setattr__(self, k, v):
        setattr(self.omni, k, v)

    # --- chon model ---------------------------------------------------------
    def drama_enabled(self):
        if not self.studio.orbiq.installed():
            return False
        err = self.studio.drama_error
        return not (err and time.time() - err[0] < 600)

    def voice_name(self, prompt):
        if prompt is None:
            return None
        return getattr(prompt, "_ov_voice", None) or self.voice_of.get(id(prompt))

    def mark(self, prompt, name):
        try:
            prompt._ov_voice = name
        except Exception:  # noqa: BLE001
            pass
        self.voice_of[id(prompt)] = name
        return prompt

    def uses_drama(self, prompt):
        return bool(self.voice_name(prompt)) and self.drama_enabled()

    def _need_omni(self):
        if self.studio.orbiq.running() or self.omni.offloaded:
            job = self.studio.worker.current
            if job is not None:
                job.message = "Đang chuyển GPU về OmniVoice…"
            self.studio.gpu_use("omni")

    # --- cac ham OmniVoice can GPU ---------------------------------------------
    def make_prompt(self, wav, sr, ref_text):
        self._need_omni()
        return self.omni.make_prompt(wav, sr, ref_text)

    def context_prompt(self, base, wav, sr, text):
        if self.uses_drama(base):
            return base          # Drama-3 giu tong giong bang giong mau goc; khong can noi tiep cau truoc
        self._need_omni()
        p = self.omni.context_prompt(base, wav, sr, text)
        name = self.voice_name(base)
        return self.mark(p, name) if name else p

    def estimate_duration(self, text, prompt=None, speed=1.0):
        if self.uses_drama(prompt):
            return None
        return self.omni.estimate_duration(text, prompt, speed)

    def transcribe(self, wav, sr, language=None):
        if self.studio.orbiq.running():
            return self.omni.transcribe_cpu(wav, sr, language)
        self._need_omni()
        return self.omni.transcribe(wav, sr, language)

    def transcribe_words_batch(self, segs, sr, language=None):
        if self.studio.orbiq.running():
            return self.omni.transcribe_words_batch(segs, sr, language, cpu=True)
        self._need_omni()
        return self.omni.transcribe_words_batch(segs, sr, language)

    def transcribe_words(self, wav, sr, language=None):
        if self.studio.orbiq.running():
            return self.omni.transcribe_words(wav, sr, language, cpu=True)
        self._need_omni()
        return self.omni.transcribe_words(wav, sr, language)

    def generate(self, texts, prompts=None, instructs=None, language=None, speeds=None, durations=None,
                 quality="standard", seed=None, advanced=None):
        n = len(texts)
        ps = list(prompts) if prompts else [None] * n
        names = [self.voice_name(p) for p in ps]
        if all(names) and not any(instructs or []) and self.drama_enabled():
            try:
                return [self.drama(texts[i], names[i], (speeds or [1.0] * n)[i] or 1.0, seed) for i in range(n)]
            except (InterruptedError, Cancelled):
                raise
            except Exception as e:  # noqa: BLE001
                if getattr(self.studio.worker.current, "cancel_flag", False):
                    raise
                log.warning("Drama-3 loi -> tam dung OmniVoice 10 phut: %s", e)
                self.studio.drama_error = (time.time(), str(e))
        self._need_omni()
        texts = [orbiq.to_omni(t) for t in texts]
        for p in ps:
            if p is not None and hasattr(p, "ref_audio_tokens") and getattr(self.omni, "model", None) is not None:
                try:
                    p.ref_audio_tokens = p.ref_audio_tokens.to(self.omni.model.device)
                except Exception:  # noqa: BLE001
                    pass
        return self.omni.generate(texts, prompts=prompts, instructs=instructs, language=language, speeds=speeds,
                                  durations=durations, quality=quality, seed=seed, advanced=advanced)

    # --- Drama-3 -----------------------------------------------------------------
    def drama(self, text, voice, speed=1.0, seed=None):
        studio = self.studio
        job = studio.worker.current or _NoJob()
        ref_bytes, ref_text, _sec = studio.emotion_ref(voice, job)
        if not studio.orbiq.running():
            studio.gpu_use("orbiq", job)
        st = studio.store.settings()
        jt = (getattr(job, "meta", None) or {}).get("drama_temp")
        temp = float(jt if jt is not None else st.get("drama_temperature", 0.5))
        if "[" not in text and "<" not in text:
            text = orbiq.prepare(text)
        chunks = orbiq.chunk_text(text) or [text]
        log.info("Drama-3 [%s] %d doan: %s", voice, len(chunks), orbiq.strip_tags(text)[:60])
        parts, sr = [], orbiq.SR
        base_seed = int(seed) if seed is not None else random.randint(1, 2 ** 31 - 1)
        for ch in chunks:
            job.check()
            w, sr = studio.orbiq.synth(ch, ref_bytes, ref_text, temperature=temp, seed=base_seed,
                                       cancel=lambda: getattr(job, "cancel_flag", False))
            parts.append(w)
        wav = orbiq.join_audio(parts, sr) if len(parts) > 1 else parts[0]
        out_sr = self.omni.sr
        if sr != out_sr:
            from scipy.signal import resample_poly
            g = math.gcd(int(sr), int(out_sr))
            wav = resample_poly(wav, out_sr // g, sr // g).astype(np.float32)
        if abs(float(speed) - 1.0) > 0.02:
            wav = addons.time_stretch(wav, out_sr, float(speed))
        return np.asarray(wav, dtype=np.float32)


class Studio:
    def __init__(self, engine, store):
        self.omni = engine
        self.engine = EngineRouter(self, engine)
        self.drama_error = None
        self.store = store
        self.worker = Worker(engine)
        # Hang doi phu cho viec chay CPU (loc on): chay song song voi tao giong tren GPU, dung chung danh sach viec
        self.side_worker = Worker(engine, jobs=self.worker.jobs, wait_model=False, name="side-worker")
        self.prompts = collections.OrderedDict()  # ten -> (mtime, prompt)
        self.pending_designs = {}
        models_dir = os.path.join(store.data_dir, "models")
        mock = type(engine).__name__ == "MockEngine"
        # Mo hinh cham diem giong chay tren CPU: nhe (~0.3s/cau) va khong chiem VRAM cua GPU
        # (GPU 6 GB phai chua ca model giong noi + Whisper; tran VRAM -> Windows dung RAM thay -> cham 3–8 lan)
        self.sim = (addons.MockSim if mock else addons.SpeakerSim)(models_dir, device="cpu")
        self.denoiser = (addons.MockDenoiser if mock else addons.Denoiser)(models_dir)
        self.harmo = (addons.MockHarmoDenoiser if mock else addons.HarmoDenoiser)(models_dir, store.data_dir)
        self.moss = (addons.MockMossDenoiser if mock else addons.MossDenoiser)(models_dir, store.data_dir)
        # Giong cam xuc (Fish Audio Drama-3 qua Orbiq Engine): tien trinh rieng, chi bat khi can
        self.orbiq = (orbiq.MockOrbiqTTS if mock else orbiq.OrbiqTTS)(models_dir)
        self.orbiq.cleanup_stale()
        self.rules_file = os.path.join(store.data_dir, "quy_tac_cam_xuc.json")
        self.edit = audio_edit.AudioEditStore(store.data_dir, models_dir)
        self.sep = (vocal_sep.MockVocalSeparator if mock else vocal_sep.VocalSeparator)(models_dir)
        orbiq.apply_custom_directions(self.emotion_rules())
        self.gpu_lock = threading.RLock()
        self.worker.before_job = self._before_job
        self.worker.gpu_snapshot = lambda: "orbiq" if self.orbiq.running() else "omni"
        self.worker.gpu_restore = self._gpu_restore
        threading.Thread(target=self._orbiq_idle_loop, daemon=True, name="orbiq-idle").start()
        threading.Thread(target=self.housekeeping_loop, daemon=True, name="housekeeping").start()
        self.shutdown_at = None
        self.idle_event = 0
        self.worker.on_idle = self._on_idle
        qdir = os.path.join(store.voice_dir, ".hangdoi")  # file training do dang tu lan chay truoc
        if os.path.isdir(qdir):
            shutil.rmtree(qdir, ignore_errors=True)

    # --- kiem tra thieu chu ----------------------------------------------------
    def check_audio(self, wav, text_norm, lang):
        try:
            heard = self.engine.transcribe(wav, self.engine.sr, lang or "vi")
        except Exception as e:  # noqa: BLE001
            log.warning("Khong kiem tra duoc: %s", e)
            return None
        return compare_words(expressive.strip_tags(orbiq.strip_tags(text_norm)), vi_text.normalize_vi(heard))

    def seg_prep(self, text, st, dic, normalize, lang, intensity=1.0):
        """1 cau (co the co the bieu cam) -> (chu da chuan hoa de doc, thong so cam xuc, ten cam xuc)."""
        if self.engine.drama_enabled():
            # Drama-3: giu va quy doi the cam xuc ([vui vẻ], [cười], <nhấn mạnh>..); cau nao chay OmniVoice se tu bo the
            return orbiq.prepare(text, lambda p: vi_text.prepare_text(p, st, dic, normalize, lang or "vi")), None, None
        return vi_text.prepare_text(expressive.clean(text), st, dic, normalize, lang or "vi"), None, None

    def target_duration(self, text_norm, prompt, R, k, speed=1.0, tempo=1.0):
        """Do dai can tao cho cau = so tieng / toc do trung binh (+ ngat o dau cau), quy ra do dai yeu cau cho model."""
        n = syl_count(text_norm)
        if not R or n < 1:
            return None
        A = n / (R * (tempo or 1.0)) + 0.15 * punct_count(text_norm)
        k = min(0.95, max(0.72, k)) if k else 0.8
        D = A / k
        est = self.engine.estimate_duration(text_norm, prompt, speed)
        if est:
            D = min(max(D, 0.5 * est), 2.0 * est)
        return round(max(0.6, D), 3)

    def smart_generate(self, job, text_norm, prompt, lang, speed, quality, adv, start=0, tries=4,
                       check=True, label="", seed=None, vp=None, min_sim=0, dur=None, pace=None, instruct=None):
        """Tao 1 cau, tu nghe lai: thieu chu, kem giong (duoi nguong) hoac lech nhip (nhanh/cham bat thuong)
        -> tao lai cach khac, giu ban tot nhat. dur: do dai yeu cau (giay); pace: toc do chuan (tieng/giay)."""
        best, first = None, None
        if self.engine.uses_drama(prompt):
            dur, pace = None, None      # Drama-3 khong nhan do dai yeu cau -> bo chinh nhip theo do dai
        sim_retries = 0
        pace_retries = 0
        words_was_bad = False
        cur_dur = dur
        sr = self.engine.sr

        def rank(c):
            ck = c["check"]
            words_ok = 1 if (ck is None or ck["ok"]) else 0
            sim_ok = 1 if (c.get("sim") is None or c["sim"] >= min_sim) else 0
            dv = c.get("dev")
            pace_ok = 1 if dv is None or abs(dv) <= PACE_TOL else 0
            return (words_ok, sim_ok, pace_ok, -abs(dv or 0), c.get("sim") or 0, (ck or {}).get("score", 1))

        for k in range(start, min(len(FIX_PLAN), start + tries)):
            plan = FIX_PLAN[k]
            a = dict(adv or {})
            base = QUALITY_STEPS.get(quality, 32)
            if plan.get("steps"):
                a["num_step"] = max(base, plan["steps"])
            if plan.get("cfg"):
                a["guidance_scale"] = plan["cfg"]
            sd = seed if (seed is not None and k == start) else random.randint(1, 2 ** 31 - 1)
            slow = plan["speed"] if (words_was_bad or k > 0 and not pace) else 1.0
            d_use = round(cur_dur / slow, 3) if cur_dur else None
            job.check()
            t_a = time.time()
            w = self.engine.generate([text_norm], prompts=[prompt] if prompt is not None else None, language=lang,
                                     instructs=[instruct] if instruct else None,
                                     speeds=[speed * plan["speed"]], durations=[d_use] if d_use else None,
                                     quality=quality, seed=sd, advanced=a)[0]
            t_b = time.time()
            job.check()
            c = self.check_audio(w, text_norm, lang) if check else None
            t_c = time.time()
            sim = self.sim_score(w, vp) if vp is not None else None
            t_d = time.time()
            log.info("%s lan %d: tao %.1fs (%.1fs tieng%s) · nghe lai %.1fs · cham giong %.1fs%s",
                     label or "Cau", k + 1, t_b - t_a, len(w) / sr, f", ep {d_use:.1f}s" if d_use else "",
                     t_c - t_b, t_d - t_c, self.engine.vram_note())
            req = d_use or self.engine.estimate_duration(text_norm, prompt, speed * plan["speed"])
            pc = {"syl": syl_count(text_norm), "act": round(addons.active_speech(w, sr), 3),
                  "req": round(req, 3) if req else None}
            dv = pace_dev(pc, pace)
            cand = {"wav": w, "check": c, "seed": sd, "try": k + 1, "sim": sim, "pace": pc,
                    "dev": round(dv, 3) if dv is not None else None}
            if first is None:
                first = cand
                if c and c.get("missing"):
                    self.store.record_missing(c["missing"])
            if best is None or rank(cand) > rank(best):
                best = cand
            words_bad = bool(c and not c["ok"])
            words_was_bad = words_was_bad or words_bad
            sim_bad = sim is not None and min_sim and sim < min_sim
            pace_bad = dv is not None and abs(dv) > PACE_TOL
            if pace_bad and req:
                # nhanh qua (dv > 0) -> keo dai; cham qua -> rut ngan
                cur_dur = round(req * slow * (1.0 + dv), 3)
            if not words_bad and not sim_bad and not pace_bad:
                break
            if not words_bad and not sim_bad and pace_bad:
                pace_retries += 1
                if pace_retries > 2:
                    break
                if label:
                    job.message = f"{label}: đọc {'nhanh' if dv > 0 else 'chậm'} hơn {abs(int(dv * 100))}% so với các câu khác — đang chỉnh nhịp…"
                continue
            if not words_bad and sim_bad:
                sim_retries += 1
                if sim_retries > 1:  # kem giong: chi thu lai them 1 lan de khong qua cham
                    break
            if label:
                if words_bad:
                    job.message = f"{label}: nghe thấy thiếu “{', '.join(c['missing'][:3])}” — đang thử lại cách khác…"
                else:
                    job.message = f"{label}: mới giống {sim}% (cần ≥ {min_sim}%) — đang thử lại…"
        if best is not first:
            best = dict(best, first=first)
        return best

    # --- hang doi: viec can lam khi chay xong --------------------------------------
    def _on_idle(self, job):
        if job.kind in ("asr",) or job.status == "cancelled":
            return
        self.idle_event = time.time()
        mode = self.store.settings().get("after_done", "none")
        if mode in ("shutdown", "sleep"):
            st = self.store.settings()
            st["after_done"] = "none"  # chi ap dung 1 lan
            write_json(self.store.settings_file, st)
            log.info("Hang doi xong -> %s", mode)
            if sys.platform.startswith("win"):
                if mode == "shutdown":
                    subprocess.Popen(["shutdown", "/s", "/t", "120", "/c",
                                      "BAMBOO Voice đã chạy xong. Máy sẽ tắt sau 2 phút (mở BAMBOO Voice để hủy)."],
                                     creationflags=0x08000000)
                    self.shutdown_at = time.time() + 120
                else:
                    threading.Timer(60, lambda: subprocess.Popen(
                        ["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"], creationflags=0x08000000)).start()
                    self.shutdown_at = time.time() + 60
            elif sys.platform == "darwin":
                delay = 120 if mode == "shutdown" else 60
                self.shutdown_at = time.time() + delay

                def _mac_power(m=mode, at=self.shutdown_at):
                    if self.shutdown_at != at:  # nguoi dung da huy
                        return
                    if m == "shutdown":
                        subprocess.Popen(["osascript", "-e", 'tell application "System Events" to shut down'])
                    else:
                        subprocess.Popen(["pmset", "sleepnow"])
                threading.Timer(delay, _mac_power).start()
            else:
                self.shutdown_at = time.time() + 120

    def cancel_shutdown(self):
        if sys.platform.startswith("win"):
            subprocess.Popen(["shutdown", "/a"], creationflags=0x08000000)
        self.shutdown_at = None

    # --- dau van giong & cham diem giong ------------------------------------------
    def sim_enabled(self):
        return bool(self.store.settings().get("check_similarity", True))

    def _sim_progress(self, job):
        def cb(f, got, total):
            if job is not None and total:
                job.message = f"Đang tải mô hình chấm điểm giọng (chỉ lần đầu): {got // 1048576}/{total // 1048576} MB"
        return cb

    def voiceprint(self, name, job=None):
        """(vector dau van giong, do giong tu nhien cua chinh nguoi do). Tinh 1 lan, luu trong thu muc giong."""
        if not name or name == AUTO or not self.sim_enabled():
            return None
        try:
            vpath = self.store.vpath(name, "voiceprint.npy")
            meta = self.store.voice_meta(name)
            if os.path.isfile(vpath) and meta.get("sim_baseline"):
                return np.load(vpath), float(meta["sim_baseline"])
            self.sim.ensure(self._sim_progress(job))
            src = None
            for f in ("nguon.flac", "nguon.wav", "ref_goc.wav", "ref.wav"):
                if os.path.isfile(self.store.vpath(name, f)):
                    src = self.store.vpath(name, f)
                    break
            if not src:
                return None
            if job is not None:
                job.message = f"Đang lấy dấu vân giọng “{name}” (1 lần)…"
            wav, sr = audio_io.read_audio(src)
            centroid, baseline = self._centroid(wav, sr)
            np.save(vpath, centroid)
            meta["sim_baseline"] = round(baseline, 4)
            self.store.set_voice_meta(name, meta)
            return centroid, baseline
        except Exception as e:  # noqa: BLE001
            log.warning("Khong lay duoc dau van giong %s: %s", name, e)
            return None

    def _centroid(self, wav, sr, segs=None):
        """Dau van giong = trung binh nhieu doan; do giong tu nhien = do giong giua cac doan khac nhau cua cung nguoi."""
        if segs is None:
            segs = addons.split_speech(wav, sr, 2.5, 8.0) or [(0, len(wav))]
        embs = [self.sim.embed(wav[a:b], sr) for a, b in segs[:24]]
        if len(embs) == 1 and len(wav) >= sr * 6:  # 1 doan: chia doi de uoc luong
            h = len(wav) // 2
            embs = [self.sim.embed(wav[:h], sr), self.sim.embed(wav[h:], sr)]
        c = np.mean(embs, axis=0)
        c = c / (np.linalg.norm(c) + 1e-9)
        if len(embs) >= 2:
            loo = []
            for i, e in enumerate(embs):
                rest = np.mean([x for j, x in enumerate(embs) if j != i], axis=0)
                loo.append(addons.cos(e, rest))
            baseline = float(np.mean(loo))
        else:
            baseline = 0.9
        return c, max(0.3, min(0.99, baseline))

    def sim_score(self, wav, vp):
        if vp is None:
            return None
        try:
            return addons.pct(addons.cos(self.sim.embed(wav, self.engine.sr), vp[0]), vp[1])
        except Exception as e:  # noqa: BLE001
            log.warning("Khong cham duoc diem giong: %s", e)
            return None

    def score_voice(self, job, name):
        """Do do giong cua 1 giong trong thu vien: tao 2 cau thu va so voi dau van giong."""
        vp = self.voiceprint(name, job)
        if vp is None:
            raise ValueError("Không lấy được dấu vân giọng (cần Internet ở lần đầu để tải mô hình chấm điểm).")
        prompt, _ = self.get_prompt(name)
        meta = self.store.voice_meta(name)
        lang = meta.get("language") or "vi"
        scores = []
        for k, t in enumerate(TEST_SENTENCES):
            job.check()
            job.message = f"Đang đọc thử câu {k + 1}/{len(TEST_SENTENCES)} để chấm điểm…"
            job.progress = k / len(TEST_SENTENCES)
            w = self.engine.generate([vi_text.prepare_text(t, self.store.settings(), [], True, lang)], prompts=[prompt],
                                     language=lang, quality="standard", seed=1234 + k)[0]
            scores.append(self.sim_score(w, vp) or 0)
        sc = int(round(float(np.mean(scores))))
        meta = self.store.voice_meta(name)
        meta["sim_score"] = sc
        self.store.set_voice_meta(name, meta)
        job.message = f"Độ giống: {sc}%"
        return {"name": name, "score": sc, "scores": scores}

    # --- nhan ban chuyen sau: chon doan mau tot nhat tu ban ghi dai -----------------
    def free_voice_name(self, name):
        if not os.path.exists(self.store.vpath(name)):
            return name
        k = 2
        while os.path.exists(self.store.vpath(f"{name} ({k})")):
            k += 1
        return f"{name} ({k})"

    def clone_pro(self, job, wav, sr, form):
        st = self.store.settings()
        name = clean_name(form.get("name", ""))
        if not name:
            raise ValueError("Hãy đặt tên cho giọng")
        overwrite = form.get("overwrite") in ("1", "true")
        pending = form.get("pending") in ("1", "true")
        if pending and not overwrite:
            name = self.free_voice_name(name)
        if self.store.voice_exists(name) and not overwrite:
            raise ValueError(f"Đã có giọng tên '{name}'. Hãy đặt tên khác hoặc chọn ghi đè.")
        lang = form.get("language", st["language"]) or None
        dur = len(wav) / sr
        if dur < 20:
            raise ValueError("Chế độ chuyên sâu cần bản ghi dài ít nhất 20 giây (tốt nhất 1–10 phút).")
        if dur > 15 * 60:
            wav = wav[: sr * 15 * 60]
        t0 = time.time()
        notes = []
        if sr != 24000:
            wav, sr = addons._resample(wav, sr, 24000), 24000
        if form.get("denoise") in ("1", "true"):
            job.message = "Đang khử ồn bản ghi…"
            wav = self.denoise(job, wav, sr)
            notes.append("Đã khử ồn bản ghi trước khi phân tích")
        job.check()
        job.message = "Đang cắt bản ghi thành từng câu…"
        job.progress = 0.08
        segs = addons.split_speech(wav, sr, 3.0, 14.0)
        if len(segs) < 2:
            raise ValueError("Không tách được câu nói rõ ràng trong bản ghi. Hãy dùng bản ghi ít tạp âm, có ngắt nghỉ giữa các câu.")
        if len(segs) > 40:  # lay deu tren toan ban ghi
            idx = np.linspace(0, len(segs) - 1, 40).astype(int)
            segs = [segs[i] for i in idx]
        self.sim.ensure(self._sim_progress(job))
        job.message = f"Đang phân tích chất giọng {len(segs)} đoạn…"
        info = []
        for k, (a, b) in enumerate(segs):
            job.check()
            x = wav[a:b]
            q, qd = addons.clip_quality(x, sr)
            info.append({"a": a, "b": b, "q": q, "qd": qd, "emb": self.sim.embed(x, sr)})
            job.progress = 0.08 + 0.22 * (k + 1) / len(segs)
        # dau van giong tu cac doan sach; loai doan lan giong nguoi khac / nhac
        good = [x for x in info if x["q"] >= 0.25] or info
        c = np.mean([x["emb"] for x in good], axis=0)
        c = c / (np.linalg.norm(c) + 1e-9)
        for x in info:
            x["cons"] = addons.cos(x["emb"], c)
        med = float(np.median([x["cons"] for x in info]))
        clean = [x for x in good if x["cons"] >= med - 0.08] or good
        centroid, baseline = self._centroid(wav, sr, [(x["a"], x["b"]) for x in clean])
        dropped = len(info) - len(clean)
        if dropped:
            notes.append(f"Đã loại {dropped} đoạn có tạp âm hoặc lẫn giọng khác")
        # ung vien: doan 5-13s, sach, dac trung nhat
        for x in clean:
            x["cons"] = addons.cos(x["emb"], centroid)
            L = (x["b"] - x["a"]) / sr
            x["rank"] = x["cons"] * 0.65 + x["q"] * 0.35 - (0.05 if not 5 <= L <= 13 else 0)
        clean.sort(key=lambda x: -x["rank"])
        n_cand = int(form.get("candidates") or 5)
        cands = [{"parts": [x], "label": f"Đoạn {fmt_t(x['a'] / sr)}–{fmt_t(x['b'] / sr)}"} for x in clean[:n_cand]]
        short = [x for x in clean[:6] if (x["b"] - x["a"]) / sr <= 9]
        if len(short) >= 2:
            cands.append({"parts": short[:2], "label": "Ghép 2 đoạn tốt nhất"})
        tests = [TEST_SENTENCES[0], (form.get("preview_text") or st["preview_text"]).strip()]
        tests_n = [vi_text.prepare_text(t, st, self.store.dictionary(), st["normalize"], lang or "vi") for t in tests]
        script = re.sub(r"\s+", " ", form.get("ref_text") or "").strip()
        if len(script.split()) < 6:
            script = ""
        n_script = 0
        results = []
        for k, cd in enumerate(cands):
            job.check()
            base = 0.32 + 0.6 * k / len(cands)
            job.progress = base
            job.message = f"Đang thử ứng viên {k + 1}/{len(cands)} ({cd['label']})…"
            gap = np.zeros(int(sr * 0.25), dtype=np.float32)
            pieces = []
            for x in cd["parts"]:
                pieces += [wav[x["a"]:x["b"]], gap]
            clip = np.concatenate(pieces[:-1])
            if script:
                # Lay dung loi thoai nguoi dung nhap cho tung doan (chinh ta chuan hon nhan dang tu dong)
                texts, fit = [], []
                for x in cd["parts"]:
                    heard = self.engine.transcribe(wav[x["a"]:x["b"]], sr, lang)
                    got, r = align_script(script, heard)
                    texts.append(got or heard)
                    fit.append(got is not None)
                text = " ".join(t for t in texts if t.strip())
                cd["script"] = all(fit)
                if all(fit):
                    n_script += 1
            else:
                text = self.engine.transcribe(clip, sr, lang)
            if not text.strip():
                continue
            prompt = self.engine.make_prompt(clip, sr, text)
            outs, sc = [], []
            for j, tn in enumerate(tests_n):
                w = self.engine.generate([tn], prompts=[prompt], language=lang, quality=st["quality"], seed=777 + j)[0]
                outs.append(w)
                sc.append(addons.pct(addons.cos(self.sim.embed(w, self.engine.sr), centroid), baseline))
            results.append({"cd": cd, "clip": clip, "text": text, "prompt": prompt, "score": float(np.mean(sc)),
                            "preview": outs[-1]})
        if not results:
            raise ValueError("Không tạo được ứng viên nào từ bản ghi này.")
        results.sort(key=lambda r: -r["score"])
        best = results[0]
        if script:
            notes.append(f"Đã dùng lời thoại bạn nhập cho {n_script}/{len(results)} đoạn mẫu"
                         + ("" if n_script == len(results) else " (đoạn còn lại không khớp nên dùng lời tự nhận dạng)"))
        meta = {"source": "clone", "pro": True, "language": lang or "", "preview_text": tests[-1],
                **({"pending": True, "batch_file": form.get("batch_file", "")} if pending else {}),
                "note": form.get("note", ""), "sim_baseline": round(baseline, 4), "sim_score": int(round(best["score"])),
                "analyze_sec": round(time.time() - t0, 1), "source_sec": round(dur, 1),
                "candidates": [{"label": r["cd"]["label"], "score": int(round(r["score"])), "script": bool(r["cd"].get("script"))} for r in results],
                "ref_from_script": bool(best["cd"].get("script"))}
        self.save_voice(name, best["prompt"], best["clip"], sr, meta, preview=(best["preview"], self.engine.sr),
                        overwrite=overwrite)
        np.save(self.store.vpath(name, "voiceprint.npy"), centroid)
        audio_io.write_audio(self.store.vpath(name, "nguon.wav"), wav[: sr * 600], sr, "flac")
        self.get_prompt(name)
        job.message = f"Đã lưu giọng — độ giống {meta['sim_score']}%"
        return {"name": name, "score": meta["sim_score"], "ref_text": best["text"], "analyze_sec": meta["analyze_sec"],
                "candidates": meta["candidates"], "chosen": best["cd"]["label"], "notes": notes,
                "segments": len(info), "baseline": round(baseline, 3),
                "preview": self.store.rel(self.store.vpath(name, "preview.wav"))}

    def transcribe_long(self, job, wav, sr, lang):
        """Nhan dang ca ban ghi dai (toi da 15 phut) theo tung cau de khong mat chu."""
        wav = wav[: sr * 15 * 60]
        segs = []
        for a, b in addons.split_speech(wav, sr, 0.3, 25.0):  # gop cac cau lien nhau thanh khuc <= 25s
            if segs and b - segs[-1][0] <= sr * 25:
                segs[-1] = (segs[-1][0], b)
            else:
                segs.append((a, b))
        if not segs:
            return self.engine.transcribe(wav[: sr * 60], sr, lang)
        out = []
        for k, (a, b) in enumerate(segs):
            job.check()
            job.progress = k / len(segs)
            job.message = f"Đang nhận dạng lời… {k + 1}/{len(segs)} câu"
            t = self.engine.transcribe(wav[a:b], sr, lang).strip()
            if t:
                out.append(t)
        return " ".join(out)

    def _harmo_cb(self, job, base=0.0, span=1.0, label="Đang lọc ồn"):
        def cb(f, got, total):
            if f == "cai_goi":
                job.message = "Đang cài thư viện lọc ồn (chỉ lần đầu, ~1–2 phút)…"
            elif f == "loc_on":
                frac = got / max(1, total)
                job.message = f"{label}… {int(frac * 100)}%"
                job.progress = base + span * frac
            elif total:
                job.message = f"Đang tải mô hình lọc ồn HarmoChrono (chỉ lần đầu): {got // 1048576}/{max(1, total // 1048576)} MB"
        return cb

    def denoise(self, job, wav, sr):
        st = self.store.settings()
        if st.get("denoise_engine", "harmo") != "sidon" and st.get("denoise_model") == "moss":
            try:
                y, _ = self.moss.process(wav, sr, self._harmo_cb(job, job.progress, 0.0, "Đang khử ồn giọng mẫu (MossFormer2)"),
                                         job.check, out_sr=24000)
                return y
            except Cancelled:
                raise
            except Exception as e:  # noqa: BLE001
                log.warning("MossFormer2 that bai: %s", e)
                job.message = "Không khử ồn được (bỏ qua), tiếp tục phân tích…"
                return addons._resample(wav, sr, 24000)
            finally:
                self.moss.unload()
                self.engine.free_memory()
        if st.get("denoise_engine", "harmo") != "sidon":
            try:
                y, _ = self.harmo.process(wav, sr, st.get("denoise_model", "max"), st.get("denoise_level", 100),
                                          self._harmo_cb(job, job.progress, 0.0, "Đang khử ồn giọng mẫu (HarmoChrono)"),
                                          job.check, out_sr=24000)
                return y
            except Cancelled:
                raise
            except Exception as e:  # noqa: BLE001
                log.warning("HarmoChrono that bai: %s", e)
                job.message = "Không khử ồn được (bỏ qua), tiếp tục phân tích…"
                return addons._resample(wav, sr, 24000)

        def cb(f, got, total):
            if f == "khu_on":
                job.message = f"Đang khử ồn… {int(got * 100 / max(1, total))}%"
            elif total:
                job.message = f"Đang tải mô hình khử ồn (chỉ lần đầu): {got // 1048576}/{total // 1048576} MB"
        try:
            # giai phong bot bo nho GPU cho mo hinh khu on
            out = self.denoiser.process(wav, sr, 24000, cb)
            return out
        except Exception as e:  # noqa: BLE001
            log.warning("Khu on that bai: %s", e)
            job.message = "Không khử ồn được (bỏ qua), tiếp tục phân tích…"
            return addons._resample(wav, sr, 24000)
        finally:
            self.denoiser.unload()
            self.engine.free_memory()

    # --- cong cu Loc on (HarmoChrono) -------------------------------------------
    AUDIO_EXT = (".wav", ".flac", ".mp3", ".ogg", ".oga", ".opus", ".aif", ".aiff")
    VIDEO_EXT = (".mp4", ".mov", ".m4v", ".mkv", ".avi", ".webm", ".mts", ".m2ts", ".3gp", ".wmv", ".flv")

    def _sidon_ready(self):
        try:
            files, _ = self.denoiser.files()
            return all(os.path.isfile(os.path.join(self.denoiser.dir, f)) for f in files)
        except Exception:  # noqa: BLE001
            return False

    # --- giong cam xuc (Drama-3) -------------------------------------------------
    ORBIQ_IDLE_SEC = 600
    # viec dung GPU ngoai bo dinh tuyen (Sidon/MossFormer2, nhan dang loi dai, nhan ban/thiet ke giong) -> tra GPU truoc
    OMNI_KINDS = ("denoise_gpu", "asr", "clone", "design", "optimize", "save_voice", "score")   # khong dung 10 phut -> tat engine, tra GPU cho OmniVoice

    def _before_job(self, job):
        if job.kind in self.OMNI_KINDS and (self.orbiq.running() or self.engine.offloaded):
            job.message = "Đang chuyển GPU về OmniVoice…"
            self.gpu_use("omni")

    def _gpu_restore(self, job, snap):
        """Sau khi chay xen tac vu uu tien: dua GPU ve dung trang thai tac vu cu dang dung."""
        if snap == "orbiq" and not self.orbiq.running():
            job.message = "Đang nạp lại Drama-3 để chạy tiếp…"
            self.gpu_use("orbiq", job)
        elif snap == "omni" and (self.orbiq.running() or self.engine.offloaded):
            self.gpu_use("omni")

    def gpu_use(self, owner, job=None):
        with self.gpu_lock, no_yield():
            if owner == "orbiq":
                if self.orbiq.running():
                    return
                # Giai phong moi model dang o GPU: Sidon, MossFormer2, OmniVoice (chuyen sang RAM)
                for m, attr in ((self.denoiser, "proc"), (self.moss, "model")):
                    try:
                        setattr(m, attr, None)
                    except Exception:  # noqa: BLE001
                        pass
                self.engine.offload()
                t0 = time.time()

                def prog(sec):
                    if job is not None:
                        job.message = f"Đang nạp giọng cảm xúc vào GPU ({int(sec)} giây)… lần đầu có thể mất 1–3 phút"
                        job.check()
                self.orbiq.start(prog)
                log.info("Orbiq san sang (%.0fs)", time.time() - t0)
            else:
                if self.orbiq.running():
                    self.orbiq.stop()
                if self.engine.offloaded:
                    self.engine.restore()
                self.omni.drop_cpu_asr()

    def _orbiq_idle_loop(self):
        while True:
            time.sleep(30)
            try:
                if (self.orbiq.running() and self.worker.idle()
                        and time.time() - self.orbiq.last_used > self.ORBIQ_IDLE_SEC):
                    log.info("Giong cam xuc nghi lau -> tra GPU cho OmniVoice")
                    self.gpu_use("omni")
            except Exception as e:  # noqa: BLE001
                log.warning("orbiq idle: %s", e)

    # --- Thu vien giong: sua loi thoai mau, xuat / nhap ------------------------------
    VOICE_FILES = ("meta.json", "prompt.pt", "ref.wav", "preview.wav", "voiceprint.npy", "nguon.flac", "nguon.wav",
                   "prompt_goc.pt", "ref_goc.wav", "preview_goc.wav")

    # --- EQ rieng cua giong: ap vao moi file tao ra bang giong do ----------------------
    def voice_eq(self, name):
        if not name or name == AUTO:
            return None
        try:
            return addons.eq_norm(self.store.voice_meta(name).get("eq"))
        except Exception:  # noqa: BLE001
            return None

    def eq_out(self, wav, sr, name=None, eq=None):
        eq = eq if eq is not None else self.voice_eq(name)
        return addons.eq_apply(wav, sr, eq) if eq else wav

    def save_voice_eq(self, name, eq, save_as=None, overwrite=False):
        """Luu EQ cho giong. save_as = ten moi -> nhan ban giong (giu nguyen phan tich) kem EQ."""
        if not self.store.voice_exists(name):
            raise ValueError(f"Không tìm thấy giọng '{name}'")
        eq = addons.eq_norm(eq)
        target = clean_name(save_as or "") or name
        if target != name:
            if os.path.exists(self.store.vpath(target)):
                if not overwrite:
                    raise ValueError(f"Thư viện đã có giọng “{target}”. Hãy đặt tên khác hoặc chọn ghi đè.")
                if target.lower() != name.lower():
                    shutil.rmtree(self.store.vpath(target), ignore_errors=True)
            shutil.copytree(self.store.vpath(name), self.store.vpath(target), dirs_exist_ok=True)
            m = self.store.voice_meta(name)
            m.update(name=target, created=now_iso(), use_count=0, last_used="", favorite=False,
                     eq_from=name)
            m.pop("pending", None)
            self.store.set_voice_meta(target, m)
        vp = self.store.vpath(target)
        goc, pv = os.path.join(vp, "preview_goc.wav"), os.path.join(vp, "preview.wav")
        if not os.path.isfile(goc) and os.path.isfile(pv):
            shutil.copyfile(pv, goc)          # giu ban doc thu chua EQ de chinh lai ve sau
        if os.path.isfile(goc):
            w, wsr = audio_io.read_audio(goc)
            audio_io.write_audio(pv, addons.eq_apply(w, wsr, eq) if eq else w, wsr, "wav")
        m = self.store.voice_meta(target)
        if eq:
            m["eq"] = eq
        else:
            m.pop("eq", None)
        self.store.set_voice_meta(target, m)
        self.forget_prompt(target)
        return target

    def set_ref_text(self, name, text):
        text = re.sub(r"\s+", " ", (text or "")).strip()
        if not text:
            raise ValueError("Lời thoại mẫu không được để trống")
        if len(text) > 2000:
            raise ValueError("Lời thoại mẫu quá dài")
        vp = self.store.vpath(name)
        if not os.path.isdir(vp):
            raise ValueError("Không tìm thấy giọng")
        pp = os.path.join(vp, "prompt.pt")
        if os.path.isfile(pp):
            self.omni.prompt_set_text(pp, text)          # doi mtime -> lan sau tu nap lai
        m = self.store.voice_meta(name)
        if m.get("ref_text_full") == m.get("ref_text"):
            m["ref_text_full"] = text
        m["ref_text"] = text
        m["ref_text_edited"] = now_iso()
        self.store.set_voice_meta(name, m)
        for f in ("orbiq_ref.json", "orbiq_ref.wav"):     # bo dem giong cam xuc -> tao lai voi loi moi
            try:
                os.remove(os.path.join(vp, f))
            except OSError:
                pass
        self.prompts.pop(name, None)
        log.info("Sua loi thoai mau '%s': %s", name, text[:80])
        return text

    def export_voices(self, names):
        names = [n for n in names if n and os.path.isdir(self.store.vpath(n))]
        if not names:
            raise ValueError("Không tìm thấy giọng")
        folder = os.path.join(self.store.out_dir, "Xuat giong")
        os.makedirs(folder, exist_ok=True)
        if len(names) == 1:
            fn = f"Giong {safe_filename(names[0])[:60]}.omnivoice.zip"
        else:
            fn = f"Thu vien giong ({len(names)} giong) {dt.datetime.now():%d-%m-%Y}.omnivoice.zip"
        path = os.path.join(folder, fn)
        tmp = path + ".tmp"
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("omnivoice_giong.json", json.dumps({"app": "BAMBOO Voice", "version": APP_VERSION,
                                                         "exported": now_iso(), "voices": names}, ensure_ascii=False))
            for n in names:
                for f in self.VOICE_FILES:
                    p = self.store.vpath(n, f)
                    if os.path.isfile(p):
                        z.write(p, f"{n}/{f}")
        os.replace(tmp, path)
        return {"file": self.store.rel(path), "name": fn, "voices": names, "size": os.path.getsize(path),
                "folder": self.store.rel(folder)}

    def import_voices(self, data, filename):
        try:
            z = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            raise ValueError("Không phải file giọng (.omnivoice.zip)")
        imported, skipped = [], []
        with z:
            groups = collections.defaultdict(dict)
            for n in z.namelist():
                parts = n.replace("\\", "/").strip("/").split("/")
                if len(parts) >= 2 and parts[-1] in self.VOICE_FILES:
                    groups[parts[-2]][parts[-1]] = n
                elif len(parts) == 1 and parts[0] in self.VOICE_FILES:
                    base = os.path.basename(filename or "Giong")
                    base = re.sub(r"\.omnivoice\.zip$|\.zip$", "", base, flags=re.I)
                    groups[re.sub(r"^Giong[ _]", "", base)][parts[0]] = n
            for vname, files in groups.items():
                if "prompt.pt" not in files:
                    continue
                pdata = z.read(files["prompt.pt"])
                base = clean_name(vname) or "Giọng nhập"
                # da co giong cung ten va cung du lieu -> bo qua
                if os.path.isfile(self.store.vpath(base, "prompt.pt")):
                    with open(self.store.vpath(base, "prompt.pt"), "rb") as fh:
                        if fh.read() == pdata:
                            skipped.append(base)
                            continue
                name, k = base, 2
                while os.path.exists(self.store.vpath(name)):
                    name, k = f"{base} ({k})", k + 1
                vp = self.store.vpath(name)
                os.makedirs(vp)
                try:
                    for f, n in files.items():
                        with open(os.path.join(vp, f), "wb") as fh:
                            fh.write(z.read(n))
                    self.omni.prompt_check(os.path.join(vp, "prompt.pt"))
                except Exception as e:  # noqa: BLE001
                    shutil.rmtree(vp, ignore_errors=True)
                    raise ValueError(f"Giọng “{vname}” trong file bị hỏng ({e})")
                m = self.store.voice_meta(name)
                m["name"] = name
                m.setdefault("created", now_iso())
                m["imported"] = now_iso()
                m.pop("last_used", None)
                m["use_count"] = 0
                self.store.set_voice_meta(name, m)
                imported.append(name)
        if not imported and not skipped:
            raise ValueError("File không chứa giọng BAMBOO Voice hợp lệ")
        return {"imported": imported, "skipped": skipped}

    # --- Sua am thanh ------------------------------------------------------------
    def editor_import(self, path, name):
        wav, sr, is_video = self._decode_any(_NoJob(), path)
        if len(wav) < sr * 0.1:
            raise ValueError(f"“{name}” không có âm thanh")
        src = self.edit.add(wav, sr, name)
        src["from_video"] = is_video
        return src

    def editor_export(self, edl, opts):
        y = self.edit.render(edl)
        sr = audio_edit.SR
        if opts.get("normalize", True):
            y = addons.voice_polish(y, sr, hp=bool(opts.get("hp", False)), norm=True)
        fi, fo = float(opts.get("fade_in", 0) or 0), float(opts.get("fade_out", 0) or 0)
        if fi > 0:
            k = min(len(y), int(sr * fi))
            y[:k] *= np.linspace(0, 1, k, dtype=np.float32)
        if fo > 0:
            k = min(len(y), int(sr * fo))
            y[len(y) - k:] *= np.linspace(1, 0, k, dtype=np.float32)
        name = (opts.get("name") or "").strip() or "Am thanh da sua"
        fmt = opts.get("format") if opts.get("format") in ("wav", "mp3", "flac") else "wav"
        path = self.store.new_output_path("sua_am_thanh", name)
        path = audio_io.write_audio(path, y, sr, fmt)
        dur = round(len(y) / sr, 2)
        write_json(os.path.splitext(path)[0] + ".json", {"text": name, "voice": "", "mode": "editor", "duration": dur,
                                                         "time": now_iso(), "segments": len(edl or [])})
        return {"file": self.store.rel(path), "duration": dur, "name": name}

    def editor_words(self, job, sid):
        """Loi noi -> chu kem moc thoi gian (luu lai theo nguon). Chep theo tung khuc ~15 giay (cat o cho ngat hoi)
        de bam Huy la dung ngay va thanh tien trinh chay dung."""
        cp = self.edit.path(sid, ".words.json")
        c = read_json(cp, None)
        if c and c.get("words") is not None:
            return c
        wav = self.edit.load(sid)
        sr = audio_edit.SR
        name = self.edit.meta(sid).get("name", "")
        label = f"“{name}”" if name else ""
        job.message = f"Đang tìm chỗ có tiếng nói {label}…"
        regions, _eng = self.edit.regions_of(wav, sr)
        # gom vung co tieng thanh khuc <= 25 giay (Whisper nhan toi da 30 giay/khuc); vung qua dai thi cat cung
        LIM = 25.0
        chunks, cur = [], None
        for a, b in regions:
            a, b = max(0.0, a - 0.15), min(len(wav) / sr, b + 0.15)
            while b - a > LIM:
                if cur:
                    chunks.append(cur)
                    cur = None
                chunks.append([a, a + LIM])
                a += LIM
            if cur and b - cur[0] <= LIM:
                cur[1] = b
            else:
                if cur:
                    chunks.append(cur)
                cur = [a, b]
        if cur:
            chunks.append(cur)
        chunks = [c for c in chunks if c[1] - c[0] >= 0.2]
        lang = self.store.settings().get("language") or "vi"
        words = []
        BS = 4                                   # 4 khuc / luot tren GPU: nhanh ma bam Huy van dung trong vai giay
        t0 = time.time()
        for i in range(0, len(chunks), BS):
            job.check()
            job.progress = i / max(1, len(chunks))
            job.message = f"Đang nghe và chép lời {label}… {int(job.progress * 100)}%"
            part = chunks[i:i + BS]
            res = self.engine.transcribe_words_batch([wav[int(a * sr):int(b * sr)] for a, b in part], sr, lang)
            for (a, _b), ws in zip(part, res):
                for w in ws:
                    words.append({"w": w["w"], "a": round(a + w["a"], 3), "b": round(a + w["b"], 3)})
        log.info("Chep loi %s: %.0fs am thanh, %d khuc, %.1fs", name, len(wav) / sr, len(chunks), time.time() - t0)
        job.check()
        out = {"words": words, "src": sid}
        write_json(cp, out)
        return out

    def editor_best(self, job, edl, opts):
        y = self.edit.render(edl)
        sr = audio_edit.SR
        job.message = "Đang tìm chỗ có tiếng nói…"
        regions, _eng = self.edit.regions_of(y, sr)
        try:
            import onnxruntime  # noqa: F401
        except ImportError:
            job.message = "Đang cài bộ chấm điểm (chỉ lần đầu)…"
            addons.pip_install(self.store.data_dir, ["onnxruntime>=1.18.0"])
        import dnsmos

        def prog(i, n):
            job.message = f"Đang chấm điểm độ sạch của giọng… {int(i * 100 / max(1, n))}%"
            job.progress = i / max(1, n)
        lo = float(opts.get("min", 8) or 8)
        hi = float(opts.get("max", 15) or 15)
        res = audio_edit.best_windows(y, sr, regions, lambda seg, s_: dnsmos.score(seg, s_, max_windows=4),
                                      min_s=lo, max_s=max(lo + 1, hi), progress=prog, check=job.check)
        return {"best": res}

    def editor_speakers(self, job, edl, opts):
        y = self.edit.render(edl)
        sr = audio_edit.SR
        job.message = "Đang tìm chỗ có tiếng nói…"
        regions, _eng = self.edit.regions_of(y, sr)
        if not regions:
            raise ValueError("Không tìm thấy tiếng nói nào")

        def dl(*a):
            got, total = a[-2], a[-1]
            job.message = f"Đang tải mô hình nhận diện giọng (chỉ lần đầu): {got // 1048576}/{max(1, total) // 1048576} MB"
        if not self.sim.ready():
            self.sim.ensure(dl)

        def prog(i, n):
            job.message = f"Đang nghe từng người nói… {int(i * 100 / max(1, n))}%"
            job.progress = i / max(1, n)
        k = opts.get("k")
        k = int(k) if str(k or "").isdigit() and int(k) > 0 else None
        segs, n = audio_edit.diarize(y, sr, regions, self.sim.embed, k=k, progress=prog, check=job.check)
        return {"segments": segs, "speakers": n}

    def editor_separate(self, job, edl, opts):
        y = self.edit.render(edl)
        sr = audio_edit.SR

        def dl(got, total):
            job.message = f"Đang tải mô hình tách giọng (chỉ lần đầu, ~80 MB): {got // 1048576}/{max(1, total) // 1048576} MB"
            job.check()
        job.message = "Đang nạp mô hình tách giọng…"
        self.sep.ensure(dl)

        def prog(i, n):
            job.message = f"Đang tách giọng khỏi nhạc nền… {int(i * 100 / max(1, n))}%"
            job.progress = i / max(1, n)
        try:
            voc, music = self.sep.process(y, sr, prog, job.check)
        finally:
            self.sep.unload()
            self.engine.free_memory()
        name = (opts.get("name") or "").strip() or "am thanh"
        job.message = "Đang lưu…"
        v = self.edit.add(voc, sr, name + " (giọng)")
        m = self.edit.add(music, sr, name + " (nhạc nền)")
        return {"vocals": v, "music": m}

    def editor_denoise(self, job, edl, opts):
        y = self.edit.render(edl)
        name = (opts.get("name") or "").strip() or "am thanh"
        out, osr, chosen = self.denoise_file(job, None, name, opts, arr=(y, audio_edit.SR), keep=False)
        job.message = "Đang lưu bản đã lọc…"
        src = self.edit.add(out, osr, name + " (đã lọc ồn)")
        return {"source": src, "chosen": {"key": chosen["key"], "label": chosen["label"]}}

    def emotion_rules(self):
        return orbiq.normalize_rules(read_json(self.rules_file, None))

    def save_emotion_rules(self, data):
        r = orbiq.normalize_rules(data)
        write_json(self.rules_file, r)
        orbiq.apply_custom_directions(r)
        return r

    def emotion_status(self):
        st = self.orbiq.status()
        st["directions"] = [{"vi": k, "tag": v} for k, v in orbiq.DIRECTIONS.items()]
        st["custom_emotions"] = [k for k in self.emotion_rules()["emotions"] if k not in orbiq.DIRECTIONS]
        st["sounds"] = [{"vi": k, "tag": v} for k, v in orbiq.SOUNDS.items()]
        st["mock"] = isinstance(self.orbiq, orbiq.MockOrbiqTTS)
        st["folder"] = "models/orbiq"
        return st

    def emotion_install(self):
        if self.orbiq.dl and self.orbiq.dl.get("running"):
            return
        def run():
            try:
                self.orbiq.install()
            except Exception as e:  # noqa: BLE001
                log.warning("Cai giong cam xuc loi: %s", e)
        threading.Thread(target=run, daemon=True, name="orbiq-install").start()

    def emotion_ref(self, voice, job):
        """Giong mau cho Drama-3: 5–15 giay + dung loi thoai. Cat bot neu dai, luu san de dung lai."""
        if not voice or not self.store.voice_exists(voice):
            raise ValueError("Hãy chọn một giọng trong thư viện làm giọng mẫu")
        ref = self.store.vpath(voice, "ref.wav")
        if not os.path.isfile(ref):
            raise ValueError(f"Giọng “{voice}” không còn file giọng mẫu gốc nên không dùng được cho giọng cảm xúc")
        cache_w, cache_j = self.store.vpath(voice, "orbiq_ref.wav"), self.store.vpath(voice, "orbiq_ref.json")
        mt = os.path.getmtime(ref)
        c = read_json(cache_j, {}) or {}
        if c.get("mtime") == mt and os.path.isfile(cache_w) and c.get("text"):
            with open(cache_w, "rb") as f:
                return f.read(), c["text"], c.get("sec")
        wav, sr = audio_io.read_audio(ref)
        meta = self.store.voice_meta(voice)
        text = expressive.strip_tags(meta.get("ref_text") or "").strip()
        sec = len(wav) / sr
        if sec < 3:
            raise ValueError(f"Giọng mẫu của “{voice}” chỉ dài {sec:.1f} giây, cần ít nhất 5 giây")
        if sec > 15.5 or not text:
            job.message = "Đang chuẩn bị đoạn giọng mẫu 7–15 giây…"
            if sec > 15.5:
                # cat o cho lang nhat trong khoang 8–15 giay
                hop = int(sr * 0.02)
                lo, hi = int(sr * 8), int(min(sec, 15) * sr)
                seg = wav[lo:hi]
                n = len(seg) // hop
                if n > 3:
                    e = np.sqrt(np.mean(seg[: n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)
                    cut = lo + int(np.argmin(e)) * hop
                else:
                    cut = hi
                wav = wav[:cut]
            text = self.engine.transcribe(wav, sr, "vi").strip()
            if not text:
                raise ValueError(f"Không nhận dạng được lời trong giọng mẫu của “{voice}”")
        buf = io.BytesIO()
        import soundfile as sf
        sf.write(buf, np.asarray(wav, dtype=np.float32), sr, format="WAV", subtype="PCM_16")
        data = buf.getvalue()
        with open(cache_w, "wb") as f:
            f.write(data)
        sec = round(len(wav) / sr, 1)
        write_json(cache_j, {"mtime": mt, "text": text, "sec": sec})
        return data, text, sec

    def emotion_tts(self, job, req):
        st = self.store.settings()
        text_raw = (req.get("text") or "").strip()
        if not orbiq.strip_tags(text_raw):
            raise ValueError("Hãy nhập nội dung cần đọc")
        if not self.orbiq.installed():
            raise ValueError("Chưa cài giọng cảm xúc (Drama-3). Hãy tải model ở đầu trang Giọng cảm xúc.")
        voice = req.get("voice") or ""
        temp = min(1.0, max(0.1, float(req.get("temperature") or 0.5)))
        takes = min(3, max(1, int(req.get("takes") or 1)))
        seed = req.get("seed")
        seed = int(seed) if seed not in (None, "") else random.randint(1, 2 ** 31 - 1)
        dic = self.store.dictionary()
        norm = bool(req.get("normalize", st["normalize"]))
        text = orbiq.prepare(text_raw, lambda p: vi_text.prepare_text(p, st, dic, normalize=norm, language="vi"))
        job.message = "Đang chuẩn bị giọng mẫu…"
        if self.engine.offloaded and not self.orbiq.running():
            self.gpu_use("omni")
        ref_bytes, ref_text, ref_sec = self.emotion_ref(voice, job)
        job.check()
        job.message = "Đang nạp giọng cảm xúc vào GPU…"
        self.gpu_use("orbiq", job)
        out = []
        t_all = time.time()
        chunks = orbiq.chunk_text(text)
        if not chunks:
            raise ValueError("Hãy nhập nội dung cần đọc")
        n = len(chunks)
        log.info("Giong cam xuc: %d doan, %d tu", n, len(orbiq.strip_tags(text).split()))
        want_subs = bool(req.get("srt"))
        pool = None
        if want_subs:      # Whisper nghe lai tung doan tren CPU trong luc GPU tao doan tiep theo -> gan nhu khong ton them thoi gian
            from concurrent.futures import ThreadPoolExecutor
            pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="phu_de")
        try:
            return self._emotion_takes(job, req, st, voice, text_raw, text, chunks, takes, temp, seed,
                                       ref_bytes, ref_text, ref_sec, t_all, pool)
        finally:
            if pool is not None:
                pool.shutdown(wait=False, cancel_futures=True)

    def _emotion_takes(self, job, req, st, voice, text_raw, text, chunks, takes, temp, seed,
                       ref_bytes, ref_text, ref_sec, t_all, pool):
        n = len(chunks)
        out = []
        for i in range(takes):
            t0 = time.time()
            parts, sr = [], orbiq.SR
            futs = []
            for k, ch in enumerate(chunks):
                job.check()
                lbl = f"bản {i + 1}/{takes}, " if takes > 1 else ""
                job.message = f"Đang tạo giọng cảm xúc ({lbl}đoạn {k + 1}/{n})…" if n > 1 or takes > 1 else "Đang tạo giọng cảm xúc…"
                job.progress = (i * n + k) / (takes * n)
                w, sr = self.orbiq.synth(ch, ref_bytes, ref_text, temperature=temp, seed=seed + i,
                                         cancel=lambda: job.cancel_flag)
                if len(w) / sr > 21.5:
                    log.warning("Doan %d dai %.1fs - co the bi cat o gioi han engine", k + 1, len(w) / sr)
                parts.append(w)
                if pool is not None:
                    futs.append(pool.submit(self._asr_words_safe, w, sr))
            layout = []
            wav = orbiq.join_audio(parts, sr, layout=layout) if n > 1 else parts[0]
            if n == 1:
                layout = [(0, 0, len(wav))]
            elapsed = time.time() - t0
            if wav.size < sr * 0.2:
                raise RuntimeError("Engine trả về âm thanh rỗng")
            wav = addons.voice_polish(wav, sr)
            wav = self.eq_out(wav, sr, voice)
            path = self.store.new_output_path(f"{voice}_cam_xuc", orbiq.strip_tags(text_raw))
            path = audio_io.write_audio(path, wav, sr, req.get("format") or st["format"])
            dur = round(len(wav) / sr, 2)
            meta = {"text": text_raw, "text_used": text, "voice": voice, "mode": "emotion",
                    "engine": "Drama-3 (Orbiq)", "temperature": temp, "duration": dur, "seed": seed + i,
                    "elapsed": round(elapsed, 2), "time": now_iso(), "ref_sec": ref_sec, "chunks": n}
            if futs:
                job.message = "Đang tạo phụ đề…" + (f" (bản {i + 1}/{takes})" if takes > 1 else "")
                segs = []
                for k, (fu, (pos, a0, ln)) in enumerate(zip(futs, layout)):
                    while True:
                        job.check()
                        try:
                            ws = fu.result(timeout=0.5)
                            break
                        except TimeoutError:
                            continue
                        except Exception:  # noqa: BLE001
                            ws = []
                            break
                    s0 = pos / sr
                    segs.append({"text": chunks[k], "lo": s0, "hi": s0 + ln / sr,
                                 "words": [{"w": x["w"], "a": s0 + x["a"] - a0 / sr, "b": s0 + x["b"] - a0 / sr}
                                           for x in ws]})
                try:
                    meta["words"] = self._sub_words(text_raw, segs, dur)
                except Exception as e:  # noqa: BLE001
                    log.warning("Khong tao duoc moc phu de: %s", e)
            write_json(os.path.splitext(path)[0] + ".json", meta)
            out.append({"file": self.store.rel(path), "duration": dur, "elapsed": round(elapsed, 2), "seed": seed + i,
                        "subs": bool(meta.get("words"))})
        self.store.touch_voice(voice)
        job.message = "Hoàn tất"
        return {"items": out, "voice": voice, "text_used": text, "elapsed": round(time.time() - t_all, 1),
                "ref_text": ref_text, "ref_sec": ref_sec}

    # --- phu de .srt cho giong cam xuc -------------------------------------------------
    def _asr_words_safe(self, w, sr):
        try:
            lang = self.store.settings().get("language") or "vi"
            return self.engine.transcribe_words(w, sr, lang if lang != "auto" else "vi")
        except Exception as e:  # noqa: BLE001
            log.warning("Whisper nghe lai doan loi: %s", e)
            return []

    @staticmethod
    def _sub_words(text_raw, segs, total):
        """segs = [{text (da chuan hoa, co the con the cam xuc), lo, hi, words (Whisper, giay trong file)}]
        -> moc thoi gian cho TUNG TU CUA LOI GOC (giu so, dau cau, chu hoa nhu nguoi dung go)."""
        spoken = []
        for sg in segs:
            toks = orbiq.strip_tags(sg["text"]).split()
            if not toks:
                continue
            tm = subtitles.align_times(toks, sg["words"], sg["lo"], max(sg["hi"], sg["lo"] + 0.1))
            spoken += [{"w": w, "a": a, "b": b} for w, (a, b) in zip(toks, tm)]
        orig = orbiq.strip_tags(text_raw).split()
        if not orig or not spoken:
            return []
        lo = spoken[0]["a"]
        hi = max(spoken[-1]["b"], lo + 0.1)
        tm = subtitles.align_times(orig, spoken, lo, min(total, hi + 0.5) if total else hi)
        return [{"w": w, "a": a, "b": b} for w, (a, b) in zip(orig, tm)]

    def _speech_chunks(self, wav, sr, lim=25.0):
        """Gom vung co tieng noi thanh khuc <= lim giay (Whisper nhan toi da 30 giay/khuc)."""
        regions, _eng = self.edit.regions_of(wav, sr)
        chunks, cur = [], None
        for a, b in regions:
            a, b = max(0.0, a - 0.15), min(len(wav) / sr, b + 0.15)
            while b - a > lim:
                if cur:
                    chunks.append(cur)
                    cur = None
                chunks.append([a, a + lim])
                a += lim
            if cur and b - cur[0] <= lim:
                cur[1] = b
            else:
                if cur:
                    chunks.append(cur)
                cur = [a, b]
        if cur:
            chunks.append(cur)
        return [c for c in chunks if c[1] - c[0] >= 0.2]

    def emotion_subs(self, job, rel):
        """Tao moc phu de cho file giong cam xuc da tao truoc do (luc tao chua bat phu de)."""
        p = self.store.resolve(rel)
        side = os.path.splitext(p)[0] + ".json"
        m = read_json(side, {}) or {}
        if m.get("words"):
            return {"file": rel, "words": len(m["words"])}
        if not m.get("text"):
            raise ValueError("File này không có lời thoại gốc nên không tạo được phụ đề")
        wav, sr = audio_io.read_audio(p)
        job.message = "Đang tìm chỗ có tiếng nói…"
        chunks = self._speech_chunks(wav, sr)
        if not chunks:
            raise ValueError("Không nghe thấy tiếng nói trong file")
        lang = self.store.settings().get("language") or "vi"
        lang = lang if lang != "auto" else "vi"
        words = []
        BS = 4
        for i in range(0, len(chunks), BS):
            job.check()
            job.progress = i / max(1, len(chunks))
            job.message = f"Đang nghe lại để tạo phụ đề… {int(job.progress * 100)}%"
            part = chunks[i:i + BS]
            res = self.engine.transcribe_words_batch([wav[int(a * sr):int(b * sr)] for a, b in part], sr, lang)
            for (a, _b), ws in zip(part, res):
                words += [{"w": w["w"], "a": a + w["a"], "b": a + w["b"]} for w in ws]
        job.check()
        dur = len(wav) / sr
        seg = {"text": m.get("text_used") or m["text"], "lo": chunks[0][0], "hi": chunks[-1][1], "words": words}
        m["words"] = self._sub_words(m["text"], [seg], dur)
        write_json(side, m)
        return {"file": rel, "words": len(m["words"])}

    def emotion_srt(self, rel, mode="line1", n=7):
        p = self.store.resolve(rel)
        m = read_json(os.path.splitext(p)[0] + ".json", {}) or {}
        if not m.get("words"):
            return None
        return subtitles.render(subtitles.word_cues(m["words"], mode, n), "srt")

    def denoise_status(self):
        st = self.store.settings()
        return {**self.harmo.status(), "ffmpeg": bool(addons.ffmpeg_exe()),
                "model": st.get("denoise_model", "max"), "level": st.get("denoise_level", 100),
                "moss": self.moss.ready(), "sidon": self._sidon_ready(),
                "engine": st.get("denoise_engine", "harmo"), "models_info": addons.HARMO_MODELS}

    def _decode_any(self, job, path):
        """Doc am thanh tu file am thanh / video. Tra ve (wav mono, sr, la_video)."""
        ext = os.path.splitext(path)[1].lower()
        is_video = ext in self.VIDEO_EXT
        if not is_video:
            try:
                wav, sr = audio_io.read_audio(path)
                return wav, sr, False
            except Exception:  # noqa: BLE001
                pass  # m4a/aac/wma... -> nho ffmpeg
        job.message = "Đang chuẩn bị bộ giải mã video/âm thanh (chỉ lần đầu)…"
        ff = addons.ffmpeg_exe(self.store.data_dir, install=True,
                               progress=lambda *a: setattr(job, "message", "Đang cài bộ giải mã ffmpeg (chỉ lần đầu, ~30 MB)…"))
        job.message = "Đang tách âm thanh…"
        tmp = path + ".tach.wav"
        flags = 0x08000000 if os.name == "nt" else 0
        r = subprocess.run([ff, "-y", "-hide_banner", "-loglevel", "error", "-i", path, "-vn", "-ac", "1", "-ar", "48000",
                            "-c:a", "pcm_s16le", tmp], capture_output=True, text=True, encoding="utf-8", errors="replace",
                           creationflags=flags)
        if r.returncode != 0 or not os.path.isfile(tmp):
            msg = (r.stderr or "").strip().splitlines()[-1:] or ["?"]
            raise ValueError("Không đọc được âm thanh trong file này" + (" (file video không có tiếng?)" if is_video else "") +
                             f": {msg[0][:160]}")
        try:
            wav, sr = audio_io.read_audio(tmp)
        finally:
            try:
                os.remove(tmp)
            except OSError:
                pass
        return wav, sr, is_video

    def denoise_file(self, job, src, name, opts, arr=None, keep=True):
        """Loc on 1 file (am thanh hoac video) -> thu muc LocOn_<ngay>.
        arr=(wav, sr): loc truc tiep mang am thanh (trang Sua am thanh); keep=False: tra ve (y, sr, chosen), khong luu."""
        t0 = time.time()
        model = opts.get("model") if (opts.get("model") in addons.HARMO_MODES or opts.get("model") == "moss") else "moss"
        passes = 2 if str(opts.get("strength", "1")) == "2" else 1
        on = lambda k, d=True: str(opts.get(k, "1" if d else "0")).lower() in ("1", "true")
        try:
            level = max(0.0, min(100.0, float(opts.get("level", 100))))
        except (TypeError, ValueError):
            level = 100.0
        job.progress = 0.02
        if arr is not None:
            wav, sr, is_video = np.asarray(arr[0], dtype=np.float32), int(arr[1]), False
        else:
            wav, sr, is_video = self._decode_any(job, src)
        if len(wav) < sr * 0.2:
            raise ValueError("File quá ngắn hoặc không có âm thanh")
        job.check()
        dur = len(wav) / sr
        job.message = "Đang chuẩn bị mô hình lọc ồn…"
        restore = on("restore", False)
        span = 0.45 if restore else 0.85
        out_sr = 48000 if (restore or model == "moss") else max(24000, min(48000, sr))
        if model == "moss":
            try:
                y, osr = self.moss.process(wav, sr, self._harmo_cb(job, 0.05, span, "Đang lọc ồn (MossFormer2)"), job.check,
                                           out_sr=out_sr)
                if passes > 1:
                    job.check()
                    y, osr = self.moss.process(y, osr, self._harmo_cb(job, 0.05, span, "Đang lọc ồn lượt 2 (MossFormer2)"),
                                               job.check, out_sr=out_sr)
            finally:
                if not restore:
                    self.moss.unload()
                    self.engine.free_memory()
            if level < 100:  # muc loc < 100%: tron lai mot phan tieng goc (giong cach "wet" cua HarmoChrono)
                x0 = addons._resample(wav, sr, osr) if sr != osr else np.asarray(wav, dtype=np.float32)
                n0 = min(len(x0), len(y))
                y = (x0[:n0] + (level / 100.0) * (y[:n0] - x0[:n0])).astype(np.float32)
        else:
            y, osr = self.harmo.process(wav, sr, model, level, self._harmo_cb(job, 0.05, span), job.check,
                                        out_sr=out_sr, passes=passes)
        job.check()
        ai_orig = None
        D = np.asarray(y, dtype=np.float32)
        S = None
        if restore:
            self.moss.unload()
            # Phuc hoi giong (Sidon): dung lai hai am / phu am bi on che mat
            def cb(f, got, total):
                job.check()
                if f == "khu_on":
                    job.message = f"Đang phục hồi giọng bằng AI (Sidon)… {int(got * 100 / max(1, total))}%"
                    job.progress = 0.5 + 0.3 * got / max(1, total)
                elif total:
                    job.message = f"Đang tải mô hình phục hồi giọng Sidon (chỉ lần đầu): {got // 1048576}/{total // 1048576} MB"
            job.message = "Đang nạp mô hình phục hồi giọng (Sidon)…"
            try:
                S = self.denoiser.process(D, osr, 48000, cb)
            finally:
                self.denoiser.unload()
                self.engine.free_memory()
            if osr != 48000:
                D = addons._resample(D, osr, 48000)
                osr = 48000
            job.check()
        studio, auto = on("studio"), on("auto")
        # --- Tao cac phuong an roi (neu bat) cham diem DNSMOS de chon ban tot nhat -----------------
        job.message = "Đang hoàn thiện giọng…"
        job.progress = max(job.progress, 0.82)
        x0 = addons._resample(wav, sr, osr) if sr != osr else np.asarray(wav, dtype=np.float32)
        basic = lambda a: addons.voice_polish(addons.dehum(a, osr), osr, hp=False, norm=True)  # noqa: E731
        cands = {"D": ("Chỉ lọc ồn", basic(D))}
        if auto and level >= 100:
            n0 = min(len(x0), len(D))
            cands["D90"] = ("Lọc ồn, giữ 10% tiếng gốc cho tự nhiên", basic(x0[:n0] + 0.9 * (D[:n0] - x0[:n0])))
        if studio:
            cands["Ds"] = ("Lọc ồn + giọng studio", addons.studio_polish(D, osr))
        if S is not None:
            cands["S"] = ("Phục hồi giọng AI", basic(S))
            if studio:
                cands["Ss"] = ("Phục hồi giọng AI + giọng studio", addons.studio_polish(S, osr))
        job.check()
        scores, orig_score = {}, None
        if auto:
            try:
                try:
                    import onnxruntime  # noqa: F401
                except ImportError:
                    addons.pip_install(self.store.data_dir, ["onnxruntime>=1.18.0"])
                import dnsmos
                job.message = "Đang chấm điểm các phương án để chọn bản tốt nhất…"
                orig_score = dnsmos.score(x0, osr)
                for k, (_, a) in cands.items():
                    job.check()
                    scores[k] = dnsmos.score(a, osr)
            except Cancelled:
                raise
            except Exception as e:  # noqa: BLE001
                log.warning("Khong cham diem DNSMOS duoc (%s) - chon theo cai dat", e)
                scores = {}
        if scores:
            best = max(scores, key=lambda k: scores[k]["ovrl"] + 0.3 * scores[k]["p808"])
        else:  # chon theo cong tac
            best = ("Ss" if studio else "S") if S is not None else ("Ds" if studio else "D")
        y = cands[best][1]
        dfam = [k for k in ("D", "D90", "Ds") if k in cands]
        plain = None
        if best not in dfam:  # ban chinh la ban phuc hoi -> giu ban "chi loc on" tot nhat de nghe so sanh
            pk = max(dfam, key=lambda k: scores[k]["ovrl"] + 0.3 * scores[k]["p808"]) if scores else ("Ds" if "Ds" in cands else "D")
            plain = cands[pk][1]
        chosen = {"key": best, "label": cands[best][0], "score": scores.get(best), "orig": orig_score,
                  "all": [{"key": k, "label": cands[k][0], **scores[k]} for k in cands if k in scores]}
        log.info("Loc on %s - chon '%s' %s (goc %s)", name, cands[best][0], scores.get(best), orig_score)
        if not keep:
            return y, osr, chosen
        hp, norm = True, True
        folder = os.path.join(self.store.out_dir, f"LocOn_{dt.datetime.now():%Y%m%d}")
        os.makedirs(os.path.join(folder, ".goc"), exist_ok=True)
        stem = safe_filename(os.path.splitext(name)[0])[:80] or "am_thanh"
        base, k = f"{stem} (loc on)", 1
        while any(os.path.exists(os.path.join(folder, base + e)) for e in (".wav", ".mp4", ".mov", ".mkv")):
            k += 1
            base = f"{stem} (loc on {k})"
        job.message = "Đang lưu file…"
        out = audio_io.write_audio(os.path.join(folder, base + ".wav"), y, osr, "wav")
        orig = audio_io.write_audio(os.path.join(folder, ".goc", base + ".flac"),
                                    addons._resample(wav, sr, osr) if sr != osr else wav, osr, "flac")
        if S is None:  # luu ban loc on tho -> sau nay bam "Phuc hoi giong bang AI" khong phai loc lai
            audio_io.write_audio(os.path.join(folder, ".goc", base + ".d.flac"), D, osr, "flac")
        plain_rel = None
        if plain is not None:  # ban "chi loc on" de nghe so sanh voi ban phuc hoi
            plain_rel = self.store.rel(audio_io.write_audio(os.path.join(folder, ".goc", base + ".locon.flac"), plain, osr, "flac"))
        ai_rel = None
        if ai_orig is not None:
            ai_rel = self.store.rel(audio_io.write_audio(os.path.join(folder, ".goc", base + ".aigoc.flac"), ai_orig, osr, "flac"))
        video_out = None
        if is_video and opts.get("video", True):
            job.message = "Đang ghép tiếng đã lọc vào video…"
            job.progress = 0.93
            ext = os.path.splitext(src)[1].lower()
            vext = ext if ext in (".mp4", ".mov", ".mkv", ".m4v") else ".mp4"
            vpath = os.path.join(folder, base + vext)
            ff = addons.ffmpeg_exe(self.store.data_dir, install=True)
            flags = 0x08000000 if os.name == "nt" else 0
            r = subprocess.run([ff, "-y", "-hide_banner", "-loglevel", "error", "-i", src, "-i", out, "-map", "0:v:0",
                                "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-shortest",
                                "-movflags", "+faststart", vpath], capture_output=True, text=True, encoding="utf-8",
                               errors="replace", creationflags=flags)
            if r.returncode == 0 and os.path.isfile(vpath):
                video_out = self.store.rel(vpath)
            else:
                log.warning("Ghep video that bai: %s", (r.stderr or "")[-400:])
        el = time.time() - t0
        log.info("Loc on %s: %.1fs am thanh trong %.1fs (%s, muc %d, %d luot)", name, dur, el, model, level, passes)
        job.message = f"Đã lọc ồn xong ({fmt_t(el)})"
        res = {"file": self.store.rel(out), "orig": self.store.rel(orig), "video": video_out, "name": name, "plain": plain_rel,
               "ai_orig": ai_rel, "chosen": chosen, "auto": bool(auto),
               "restore": bool(restore),
               "duration": dur, "elapsed": el, "model": model, "level": level, "passes": passes, "hp": hp, "norm": norm,
               "studio": studio,
               "is_video": is_video, "folder": os.path.basename(folder), "created": now_iso()}
        write_json(os.path.join(folder, ".goc", base + ".json"), res)
        return res

    def _mux_video(self, video_path, audio_path):
        """Thay tieng trong video da xuat bang file am thanh moi (giu nguyen hinh)."""
        ff = addons.ffmpeg_exe(self.store.data_dir, install=True)
        root, ext = os.path.splitext(video_path)
        tmp = root + ".moi" + ext
        flags = 0x08000000 if os.name == "nt" else 0
        r = subprocess.run([ff, "-y", "-hide_banner", "-loglevel", "error", "-i", video_path, "-i", audio_path, "-map", "0:v:0",
                            "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-shortest",
                            "-movflags", "+faststart", tmp], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", creationflags=flags)
        if r.returncode == 0 and os.path.isfile(tmp):
            os.replace(tmp, video_path)
            return True
        log.warning("Ghep lai video that bai: %s", (r.stderr or "")[-300:])
        try:
            os.remove(tmp)
        except OSError:
            pass
        return False

    def denoise_restore(self, job, rel):
        """Phuc hoi giong bang AI (Sidon) cho 1 ket qua da loc - dung ban loc on da luu, khong loc lai tu dau."""
        t0 = time.time()
        p = self.store.resolve(rel)
        folder, f = os.path.split(p)
        if not os.path.basename(folder).startswith("LocOn_") or not f.lower().endswith(".wav") or not os.path.isfile(p):
            raise ValueError("Không tìm thấy kết quả lọc ồn này (có thể đã bị xoá)")
        base = f[:-4]
        gdir = os.path.join(folder, ".goc")
        meta = read_json(os.path.join(gdir, base + ".json"), None) or {}
        if meta.get("restore"):
            raise ValueError("Kết quả này đã được phục hồi giọng rồi")
        dpath = os.path.join(gdir, base + ".d.flac")
        D, sr = audio_io.read_audio(dpath if os.path.isfile(dpath) else p)
        cur, csr = audio_io.read_audio(p)

        def cb(fl, got, total):
            job.check()
            if fl == "khu_on":
                job.message = f"Đang phục hồi giọng bằng AI (Sidon)… {int(got * 100 / max(1, total))}%"
                job.progress = 0.1 + 0.6 * got / max(1, total)
            elif total:
                job.message = f"Đang tải mô hình phục hồi giọng Sidon (chỉ lần đầu): {got // 1048576}/{total // 1048576} MB"
        job.message = "Đang nạp mô hình phục hồi giọng (Sidon)…"
        job.progress = 0.05
        try:
            S = self.denoiser.process(D, sr, 48000, cb)
        finally:
            self.denoiser.unload()
            self.engine.free_memory()
        job.check()
        osr = 48000
        job.message = "Đang hoàn thiện giọng…"
        job.progress = 0.75
        cands = {"S": ("Phục hồi giọng AI", addons.voice_polish(addons.dehum(S, osr), osr, hp=False, norm=True))}
        if meta.get("studio", True):
            cands["Ss"] = ("Phục hồi giọng AI + giọng studio", addons.studio_polish(S, osr))
        best = "Ss" if "Ss" in cands else "S"
        if meta.get("auto", True) and len(cands) > 1:
            try:
                import dnsmos
                job.message = "Đang chọn bản tốt nhất…"
                sc = {k: dnsmos.score(a, osr) for k, (_, a) in cands.items()}
                best = max(sc, key=lambda k: sc[k]["ovrl"] + 0.3 * sc[k]["p808"])
            except Exception as e:  # noqa: BLE001
                log.warning("Khong cham diem duoc: %s", e)
        job.check()
        job.message = "Đang lưu file…"
        job.progress = 0.9
        plain = audio_io.write_audio(os.path.join(gdir, base + ".locon.flac"), cur, csr, "flac")  # ban cu -> "chi loc on"
        out = audio_io.write_audio(p, cands[best][1], osr, "wav")
        vid = next((os.path.join(folder, base + e) for e in (".mp4", ".mov", ".mkv", ".m4v")
                    if os.path.isfile(os.path.join(folder, base + e))), None)
        if vid:
            job.message = "Đang ghép tiếng mới vào video…"
            self._mux_video(vid, out)
        meta.update({"restore": True, "plain": self.store.rel(plain), "file": self.store.rel(out),
                     "elapsed": float(meta.get("elapsed") or 0) + (time.time() - t0),
                     "chosen": {"key": best, "label": cands[best][0]}})
        write_json(os.path.join(gdir, base + ".json"), meta)
        job.message = f"Đã phục hồi giọng xong ({fmt_t(time.time() - t0)})"
        log.info("Phuc hoi giong %s - chon '%s'", base, cands[best][0])
        return next((x for x in self.denoise_list() if x["file"] == self.store.rel(out)), meta)

    def denoise_list(self, limit=200):
        """Cac file da loc on (moi nhat truoc)."""
        out = []
        root = self.store.out_dir
        try:
            dirs = [d for d in os.listdir(root) if d.startswith("LocOn_") and os.path.isdir(os.path.join(root, d))]
        except OSError:
            return out
        for d in dirs:
            folder = os.path.join(root, d)
            for f in os.listdir(folder):
                if not f.lower().endswith(".wav"):
                    continue
                base = f[:-4]
                p = os.path.join(folder, f)
                meta = read_json(os.path.join(folder, ".goc", base + ".json"), None) or {}
                vid = next((os.path.join(folder, base + e) for e in (".mp4", ".mov", ".mkv", ".m4v")
                            if os.path.isfile(os.path.join(folder, base + e))), None)
                orig = os.path.join(folder, ".goc", base + ".flac")
                dur = meta.get("duration")
                if dur is None:
                    try:
                        dur = audio_io.duration_of(p)
                    except Exception:  # noqa: BLE001
                        dur = None
                pl = os.path.join(folder, ".goc", base + ".locon.flac")
                meta["plain"] = self.store.rel(pl) if os.path.isfile(pl) else None
                ai = os.path.join(folder, ".goc", base + ".aigoc.flac")
                meta["ai_orig"] = self.store.rel(ai) if os.path.isfile(ai) else None
                out.append({**meta, "file": self.store.rel(p), "video": self.store.rel(vid) if vid else None,
                            "orig": self.store.rel(orig) if os.path.isfile(orig) else None,
                            "name": meta.get("name") or base.replace(" (loc on)", ""), "duration": dur,
                            "mtime": os.path.getmtime(p)})
        out.sort(key=lambda x: x["mtime"], reverse=True)
        return out[:limit]

    def denoise_delete(self, rel):
        """Xoa 1 ket qua loc on: file .wav, video di kem, ban goc de nghe so sanh."""
        p = self.store.resolve(rel)
        folder, f = os.path.split(p)
        if not os.path.basename(folder).startswith("LocOn_") or not f.lower().endswith(".wav"):
            raise PermissionError("Chỉ xoá được file trong thư mục Lọc ồn")
        base = f[:-4]
        n = 0
        for c in [p] + [os.path.join(folder, base + e) for e in (".mp4", ".mov", ".mkv", ".m4v")] + \
                [os.path.join(folder, ".goc", base + e) for e in (".flac", ".json", ".locon.flac", ".aigoc.flac", ".d.flac")]:
            if os.path.isfile(c):
                os.remove(c)
                n += 1
        try:  # thu muc trong -> xoa luon
            g = os.path.join(folder, ".goc")
            if os.path.isdir(g) and not os.listdir(g):
                os.rmdir(g)
            if not os.listdir(folder):
                os.rmdir(folder)
        except OSError:
            pass
        return n

    # --- dung luong o dia ------------------------------------------------------
    def _paths(self):
        dd = self.store.data_dir
        return [
            ("outputs", self.store.out_dir, "Kết quả đã tạo", True),
            ("voices", self.store.voice_dir, "Thư viện giọng", False),
            ("models", os.path.join(dd, "models"), "Model giọng nói (cố định)", False),
            ("libs", os.path.join(dd, "app"), "Thư viện Python (cố định)", False),
            ("python", os.path.join(dd, "python"), "Python (cố định)", False),
            ("cache", os.path.join(dd, "cache"), "Bộ nhớ tạm của lần cài đặt", True),
            ("webview", os.path.join(dd, "webview"), "Bộ nhớ đệm cửa sổ ứng dụng", True),
            ("logs", os.path.join(dd, "logs"), "Nhật ký", True),
        ]

    @staticmethod
    def _dir_size(path):
        total, n = 0, 0
        for r, _, files in os.walk(path):
            for f in files:
                try:
                    total += os.path.getsize(os.path.join(r, f))
                    n += 1
                except OSError:
                    pass
        return total, n

    def _all_projects(self):
        out = []
        for f in os.listdir(self.store.out_dir):
            d = os.path.join(self.store.out_dir, f)
            if os.path.isfile(os.path.join(d, "project.json")):
                out.append(os.path.join(d, "project.json"))
            cau = os.path.join(d, ".cau")
            if os.path.isdir(cau):
                for g in os.listdir(cau):
                    pj = os.path.join(cau, g, "project.json")
                    if os.path.isfile(pj):
                        out.append(pj)
        return out

    def _old_versions(self):
        """Cac ban cu (khong dung) cua tung cau trong cac lan 'Doc van ban'."""
        out = []
        for pj in self._all_projects():
            m = read_json(pj)
            if not m:
                continue
            f = m.get("id")
            for s in m.get("segments", []):
                for k, v in enumerate(s.get("versions", [])):
                    if k != s.get("active", 0):
                        out.append((f, v["file"]))
        return out

    def storage_info(self):
        items = []
        for key, path, label, cleanable in self._paths():
            size, n = self._dir_size(path) if os.path.isdir(path) else (0, 0)
            items.append({"key": key, "label": label, "path": path, "size": size, "files": n, "cleanable": cleanable})
        tmp, _ = self._dir_size(self.store.tmp_dir)
        vsize = 0
        old = self._old_versions()
        for _, rel in old:
            try:
                vsize += os.path.getsize(self.store.resolve(rel))
            except OSError:
                pass
        disks = []
        seen = set()
        for path in (self.store.data_dir, self.store.out_dir):
            drive = os.path.splitdrive(path)[0] or "/"
            if drive in seen:
                continue
            seen.add(drive)
            try:
                u = shutil.disk_usage(path)
                disks.append({"drive": drive, "total": u.total, "free": u.free})
            except OSError:
                pass
        drives = []
        if sys.platform.startswith("win"):
            for c in "CDEFGHIJKLMNOPQRSTUVWXYZ":
                root = c + ":\\"
                if os.path.exists(root):
                    try:
                        u = shutil.disk_usage(root)
                        drives.append({"drive": c + ":", "free": u.free, "total": u.total})
                    except OSError:
                        pass
        if sys.platform == "darwin":
            # O dia ngoai / o phu tren Mac nam trong /Volumes
            for name in sorted(os.listdir("/Volumes")) if os.path.isdir("/Volumes") else []:
                root = os.path.join("/Volumes", name)
                try:
                    if os.path.realpath(root) == "/" or not os.path.isdir(root):
                        continue
                    u = shutil.disk_usage(root)
                    drives.append({"drive": root, "free": u.free, "total": u.total})
                except OSError:
                    pass
        return {"items": items, "temp": tmp, "old_versions": vsize, "old_versions_count": len(old),
                "disks": disks, "drives": drives, "out_dir": self.store.out_dir,
                "default_out": self.store.default_out, "data_dir": self.store.data_dir}

    def storage_clean(self, what):
        freed = 0
        dd = self.store.data_dir

        def rm(path):
            nonlocal freed
            try:
                if os.path.isdir(path):
                    freed += self._dir_size(path)[0]
                    shutil.rmtree(path, ignore_errors=True)
                elif os.path.isfile(path):
                    freed += os.path.getsize(path)
                    os.remove(path)
            except OSError:
                pass

        if "cache" in what:
            rm(os.path.join(dd, "cache"))
        if "temp" in what:
            for f in os.listdir(self.store.tmp_dir):
                rm(os.path.join(self.store.tmp_dir, f))
            for f in os.listdir(dd):
                if f.startswith("app") and ".venv.old-" in f:
                    rm(os.path.join(dd, f))
        if "webview" in what:
            for sub in ("Cache", "Code Cache", "GPUCache", os.path.join("Service Worker", "CacheStorage"), "DawnGraphiteCache", "DawnWebGPUCache"):
                rm(os.path.join(dd, "webview", "Default", sub))
            for sub in ("ShaderCache", "GrShaderCache", "GraphiteDawnCache", "Crashpad"):
                rm(os.path.join(dd, "webview", sub))
        if "logs" in what:
            ld = os.path.join(dd, "logs")
            if os.path.isdir(ld):
                for f in os.listdir(ld):
                    p = os.path.join(ld, f)
                    try:
                        freed += os.path.getsize(p)
                        open(p, "w").close()
                    except OSError:
                        pass
        if "versions" in what:
            for pj in self._all_projects():
                m = read_json(pj)
                if not m:
                    continue
                changed = False
                for sgm in m.get("segments", []):
                    vs = sgm.get("versions", [])
                    if len(vs) > 1:
                        keep = vs[sgm.get("active", 0)]
                        for k, v in enumerate(vs):
                            if v is not keep:
                                rm(self.store.resolve(v["file"]))
                        sgm["versions"], sgm["active"] = [keep], 0
                        changed = True
                if changed:
                    write_json(pj, m)
        return freed

    def delete_old_outputs(self, days):
        if not days or days <= 0:
            return 0
        cutoff = time.time() - days * 86400
        n = 0
        for f in os.listdir(self.store.out_dir):
            if f.startswith("."):
                continue
            p = os.path.join(self.store.out_dir, f)
            try:
                if os.path.getmtime(p) >= cutoff:
                    continue
                if os.path.isdir(p):
                    if not (os.path.isfile(os.path.join(p, "project.json")) or os.path.isfile(os.path.join(p, "batch.json"))):
                        continue
                    shutil.rmtree(p, ignore_errors=True)
                elif f.lower().endswith((".wav", ".mp3", ".flac", ".json")):
                    os.remove(p)
                else:
                    continue
                n += 1
            except OSError:
                pass
        return n

    def move_outputs(self, job, new_dir, move_old=True):
        new_dir = os.path.abspath(os.path.expandvars(os.path.expanduser((new_dir or "").strip()))) if new_dir else self.store.default_out
        if len(new_dir) < 4:
            raise ValueError("Hãy chọn một thư mục, không chọn cả ổ đĩa (VD: D:\\OmniVoice-KetQua)")
        old = self.store.out_dir
        if os.path.normcase(new_dir) == os.path.normcase(old):
            return {"out_dir": old, "moved": 0}
        if os.path.normcase(new_dir).startswith(os.path.normcase(old) + os.sep):
            raise ValueError("Thư mục mới không được nằm bên trong thư mục kết quả hiện tại")
        os.makedirs(new_dir, exist_ok=True)
        test = os.path.join(new_dir, ".kiem_tra_ghi")
        with open(test, "w") as fh:
            fh.write("ok")
        os.remove(test)
        moved = 0
        if move_old:
            entries = [e for e in os.listdir(old)]
            for k, e in enumerate(entries):
                job.message = f"Đang chuyển {k + 1}/{len(entries)}: {e}"
                job.progress = k / max(1, len(entries))
                src, dst = os.path.join(old, e), os.path.join(new_dir, e)
                if os.path.exists(dst):
                    continue
                try:
                    shutil.move(src, dst)
                    moved += 1
                except Exception as ex:  # noqa: BLE001
                    log.warning("Khong chuyen duoc %s: %s", e, ex)
        self.store.out_dir = new_dir
        self.store.tmp_dir = os.path.join(new_dir, ".tam")
        os.makedirs(self.store.tmp_dir, exist_ok=True)
        st = self.store.settings()
        st["output_dir"] = "" if os.path.normcase(new_dir) == os.path.normcase(self.store.default_out) else new_dir
        write_json(self.store.settings_file, st)
        job.message = "Đã đổi thư mục lưu kết quả"
        return {"out_dir": new_dir, "moved": moved}

    def housekeeping_loop(self):
        while True:
            try:
                self.store._clean_tmp()
                days = int(self.store.settings().get("auto_delete_days") or 0)
                if days > 0:
                    n = self.delete_old_outputs(days)
                    if n:
                        log.info("Tu dong xoa %d ket qua cu hon %d ngay", n, days)
            except Exception as e:  # noqa: BLE001
                log.warning("Don dep tu dong loi: %s", e)
            time.sleep(6 * 3600)

    # --- cache giong: phan tich 1 lan, dung lai mai mai -----------------------
    def get_prompt(self, name):
        path = self.store.vpath(name, "prompt.pt")
        if not os.path.isfile(path):
            raise FileNotFoundError(f"Không tìm thấy giọng '{name}' trong thư viện")
        mt = os.path.getmtime(path)
        hit = self.prompts.get(name)
        if hit and hit[0] == mt:
            self.prompts.move_to_end(name)
            return self.engine.mark(hit[1], name), True
        p = self.engine.mark(self.engine.load_prompt(path), name)
        self.prompts[name] = (mt, p)
        while len(self.prompts) > 32:
            self.prompts.popitem(last=False)
        return p, False

    def forget_prompt(self, name):
        self.prompts.pop(name, None)

    # --- luu giong ----------------------------------------------------------
    def save_voice(self, name, prompt, ref_wav, ref_sr, meta, preview=None, overwrite=False):
        name = clean_name(name)
        if not name:
            raise ValueError("Hãy đặt tên cho giọng")
        vp = self.store.vpath(name)
        if os.path.exists(vp):
            if not overwrite:
                raise ValueError(f"Đã có giọng tên '{name}'. Hãy đặt tên khác hoặc chọn ghi đè.")
            old = self.store.voice_meta(name)
            for k in ("favorite", "note", "use_count"):
                if k in old and k not in meta:
                    meta[k] = old[k]
        os.makedirs(vp, exist_ok=True)
        self.engine.save_prompt(prompt, os.path.join(vp, "prompt.pt"))
        if ref_wav is not None:
            audio_io.write_audio(os.path.join(vp, "ref.wav"), ref_wav, ref_sr)
        if preview is not None:
            audio_io.write_audio(os.path.join(vp, "preview.wav"), preview[0], preview[1])
            gp = os.path.join(vp, "preview_goc.wav")
            if os.path.isfile(gp):
                os.remove(gp)             # ban doc thu moi chua co EQ
        info = self.engine.prompt_info(prompt)
        meta = dict(meta)
        meta.update(name=name, ref_text=info.get("ref_text") or meta.get("ref_text", ""),
                    ref_sec=info.get("ref_sec") or (round(len(ref_wav) / ref_sr, 1) if ref_wav is not None else None),
                    created=meta.get("created") or now_iso())
        self.store.set_voice_meta(name, meta)
        self.forget_prompt(name)
        return name

    # --- tao 1 doan -----------------------------------------------------------
    def estimate(self, chars, quality):
        sec = self.store.stats().get("sec_per_char_" + quality)
        return round(sec * chars + 1.0, 1) if sec else None

    def tts(self, job, req):
        st = self.store.settings()
        text_raw = (req.get("text") or "").strip()
        if not text_raw:
            raise ValueError("Hãy nhập nội dung cần đọc")
        lang = req.get("language", st["language"]) or None
        quality = req.get("quality") or st["quality"]
        # The bieu cam: doc 1 lan -> dung cam xuc dau tien cho ca doan, doi am thanh [cười]... thanh the model
        gen = expressive.clean(text_raw)
        emo = {}
        voice = req.get("voice") or AUTO
        instruct = (req.get("instruct") or "").strip() or None
        norm_on = bool(req.get("normalize", st["normalize"]))
        if voice != AUTO and not instruct and self.engine.drama_enabled():
            # Drama-3: giu the cam xuc nguoi dung viet ([vui vẻ], [cười], <nhấn mạnh>...)
            text = orbiq.prepare(text_raw, lambda p: vi_text.prepare_text(p, st, self.store.dictionary(),
                                                                          normalize=norm_on, language=lang or "vi"))
        else:
            text = vi_text.prepare_text(gen, st, self.store.dictionary(), normalize=norm_on, language=lang or "vi")
        prompt, cached = None, None
        if voice != AUTO:
            job.message = f"Đang lấy giọng “{voice}” từ thư viện…"
            prompt, cached = self.get_prompt(voice)
        seed = req.get("seed")
        seed = int(seed) if seed not in (None, "") else random.randint(1, 2 ** 31 - 1)
        speed = float(req.get("speed") or 1.0) * float(emo.get("tempo", 1.0))
        duration = float(req["duration"]) if req.get("duration") else None
        job.eta = self.estimate(len(text), quality)
        job.message = "Đang tạo giọng nói…"
        if req.get("temperature") is not None:
            job.meta["drama_temp"] = max(0.2, min(0.9, float(req["temperature"])))
        t0 = time.time()
        g_instr = instruct or emo.get("instruct")
        wav = self.engine.generate([text], prompts=[prompt] if prompt is not None else None,
                                   instructs=[g_instr] if g_instr else None, language=lang,
                                   speeds=[speed], durations=[duration], quality=quality, seed=seed,
                                   advanced=req.get("advanced"))[0]
        elapsed = time.time() - t0
        job.check()
        self.store.record_speed(len(text), elapsed, quality)
        sim = None
        if voice != AUTO:
            sim = self.sim_score(wav, self.voiceprint(voice, job))
        if voice != AUTO:
            wav = self.eq_out(wav, self.engine.sr, voice)
        wav = addons.apply_tone(wav, self.engine.sr, req.get("tone") or st.get("tone", "natural"))
        if (req.get("master") or "none") != "none":
            wav, _mi = addons.master(wav, self.engine.sr, req.get("master"))
        path = self.store.new_output_path(voice if voice != AUTO else ("thiet_ke" if instruct else "tu_dong"), text_raw)
        path = audio_io.write_audio(path, wav, self.engine.sr, req.get("format") or st["format"])
        dur = round(len(wav) / self.engine.sr, 2)
        mode = "clone" if prompt is not None else ("design" if instruct else "auto")
        meta = {"text": text_raw, "text_used": text, "voice": voice if voice != AUTO else "", "mode": mode,
                "instruct": instruct or "", "language": lang or "", "speed": speed, "duration": dur,
                "quality": quality, "seed": seed, "elapsed": round(elapsed, 2), "time": now_iso(), "sim": sim}
        write_json(os.path.splitext(path)[0] + ".json", meta)
        if voice != AUTO:
            self.store.touch_voice(voice)
        job.message = "Hoàn tất"
        return {"file": self.store.rel(path), "duration": dur, "elapsed": round(elapsed, 2),
                "cached": cached, "seed": seed, "text_used": text, "voice": meta["voice"], "mode": mode, "sim": sim,
                "instruct": instruct or ""}

    # --- nhan ban giong --------------------------------------------------------
    def clone(self, job, wav, sr, form):
        st = self.store.settings()
        name = clean_name(form.get("name", ""))
        if not name:
            raise ValueError("Hãy đặt tên cho giọng trước khi lưu")
        overwrite = form.get("overwrite") in ("1", "true", True)
        pending = form.get("pending") in ("1", "true")
        if pending and not overwrite:
            name = self.free_voice_name(name)
        if self.store.voice_exists(name) and not overwrite:
            raise ValueError(f"Đã có giọng tên '{name}'. Hãy đặt tên khác hoặc chọn ghi đè.")
        ref_text = (form.get("ref_text") or "").strip()
        lang = form.get("language", st["language"]) or None
        auto_trim = form.get("auto_trim", "1") in ("1", "true")
        dur = len(wav) / sr
        if dur < 1.0:
            raise ValueError("Giọng mẫu quá ngắn (dưới 1 giây). Hãy dùng đoạn 5–12 giây.")
        notes = []
        if auto_trim and dur > 15:
            wav = audio_io.best_clip(wav, sr)
            notes.append(f"Đã tự cắt giọng mẫu từ {dur:.0f} giây còn {len(wav) / sr:.1f} giây để mỗi lần tạo nhanh hơn".replace(".", ","))
            ref_text = ""
        if form.get("denoise") in ("1", "true"):
            job.message = "Đang khử ồn giọng mẫu…"
            wav, sr = self.denoise(job, wav, sr), 24000
            notes.append("Đã khử ồn giọng mẫu")
            if ref_text:
                pass  # loi thoai khong doi khi khu on
        t0 = time.time()
        if not ref_text:
            job.message = "Đang nhận dạng lời thoại của giọng mẫu…"
            job.progress = 0.15
            ref_text = self.engine.transcribe(wav, sr, lang)
            job.check()
        job.message = "Đang phân tích giọng (chỉ làm 1 lần)…"
        job.progress = 0.4
        prompt = self.engine.make_prompt(wav, sr, ref_text)
        analyze = time.time() - t0
        job.check()
        preview_text = (form.get("preview_text") or st["preview_text"]).strip()
        job.message = "Đang đọc thử bằng giọng mới…"
        job.progress = 0.65
        ptext = vi_text.prepare_text(preview_text, st, self.store.dictionary(), st["normalize"], lang or "vi")
        t1 = time.time()
        pv = self.engine.generate([ptext], prompts=[prompt], language=lang, quality=st["quality"],
                                  seed=random.randint(1, 2 ** 31 - 1))[0]
        gen = time.time() - t1
        meta = {"source": "clone", "language": lang or "", "preview_text": preview_text,
                "analyze_sec": round(analyze, 2), "note": form.get("note", "")}
        if pending:
            meta.update(pending=True, batch_file=form.get("batch_file", ""))
        self.save_voice(name, prompt, wav, sr, meta, preview=(pv, self.engine.sr), overwrite=overwrite)
        p, _ = self.get_prompt(name)  # nap san vao bo nho
        score = None
        if self.sim_enabled():
            job.message = "Đang chấm điểm độ giống…"
            vp = self.voiceprint(name, job)
            score = self.sim_score(pv, vp)
            if score is not None:
                m2 = self.store.voice_meta(name)
                m2["sim_score"] = score
                self.store.set_voice_meta(name, m2)
        job.message = "Đã lưu giọng vào thư viện"
        return {"name": name, "ref_text": self.engine.prompt_info(prompt)["ref_text"], "score": score,
                "analyze_sec": round(analyze, 2), "gen_sec": round(gen, 2), "notes": notes,
                "preview": self.store.rel(self.store.vpath(name, "preview.wav"))}

    # --- thiet ke giong ---------------------------------------------------------
    def design(self, job, req):
        st = self.store.settings()
        instruct = (req.get("instruct") or "").strip() or None
        text_raw = (req.get("text") or st["preview_text"]).strip()
        lang = req.get("language", st["language"]) or None
        count = max(1, min(4, int(req.get("count") or 1)))
        text = vi_text.prepare_text(text_raw, st, self.store.dictionary(), st["normalize"], lang or "vi")
        cands = []
        for i in range(count):
            job.check()
            job.message = f"Đang tạo phương án {i + 1}/{count}…"
            job.progress = i / count
            seed = random.randint(1, 2 ** 31 - 1)
            wav = self.engine.generate([text], instructs=[instruct] if instruct else None, language=lang,
                                       speeds=[float(req.get("speed") or 1.0)], quality=req.get("quality") or st["quality"],
                                       seed=seed)[0]
            p = os.path.join(self.store.tmp_dir, f"thiet_ke_{uuid.uuid4().hex[:8]}.wav")
            audio_io.write_audio(p, wav, self.engine.sr)
            cands.append({"file": self.store.rel(p), "seed": seed, "duration": round(len(wav) / self.engine.sr, 2),
                          "text": text, "text_raw": text_raw, "instruct": instruct or "", "language": lang or ""})
        job.message = "Hoàn tất"
        return {"candidates": cands}

    def voice_from_audio(self, job, req):
        """Luu 1 doan am thanh da tao (thiet ke / tu dong) thanh giong trong thu vien.
        Biet chinh xac loi thoai -> khong can nhan dang, phan tich rat nhanh."""
        src = self.store.resolve(req["file"])
        name = clean_name(req.get("name", ""))
        if not name:
            raise ValueError("Hãy đặt tên cho giọng")
        overwrite = bool(req.get("overwrite"))
        if self.store.voice_exists(name) and not overwrite:
            raise ValueError(f"Đã có giọng tên '{name}'. Hãy đặt tên khác hoặc chọn ghi đè.")
        wav, sr = audio_io.read_audio(src)
        text = (req.get("text") or "").strip()
        if len(wav) / sr > 15:
            wav = audio_io.best_clip(wav, sr)
            text = ""
        job.message = "Đang phân tích giọng…"
        prompt = self.engine.make_prompt(wav, sr, text or None)
        meta = {"source": req.get("source", "design"), "instruct": req.get("instruct", ""),
                "language": req.get("language", ""), "preview_text": text}
        self.save_voice(name, prompt, wav, sr, meta, preview=(wav, sr), overwrite=overwrite)
        self.get_prompt(name)
        return {"name": name}

    def optimize_voice(self, job, name):
        ref = self.store.vpath(name, "ref.wav")
        if not os.path.isfile(ref):
            raise ValueError("Giọng này không còn file giọng mẫu gốc nên không tối ưu được.")
        wav, sr = audio_io.read_audio(ref)
        dur = len(wav) / sr
        if dur <= 15:
            return {"name": name, "changed": False, "message": f"Giọng mẫu chỉ {dur:.1f} giây, đã tối ưu sẵn.".replace(".", ",", 1)}
        meta = self.store.voice_meta(name)
        clip = audio_io.best_clip(wav, sr)
        job.message = "Đang nhận dạng lời thoại đoạn đã cắt…"
        text = self.engine.transcribe(clip, sr, meta.get("language") or None)
        job.message = "Đang phân tích lại giọng…"
        prompt = self.engine.make_prompt(clip, sr, text)
        vp = self.store.vpath(name)
        shutil.copyfile(ref, os.path.join(vp, "ref_goc.wav"))
        shutil.copyfile(os.path.join(vp, "prompt.pt"), os.path.join(vp, "prompt_goc.pt"))
        meta.update(optimized=True, ref_text_full=meta.get("ref_text", ""))
        self.save_voice(name, prompt, clip, sr, meta, overwrite=True)
        self.get_prompt(name)
        return {"name": name, "changed": True,
                "message": f"Đã rút giọng mẫu từ {dur:.0f} giây còn {len(clip) / sr:.1f} giây".replace(".", ",") + ". Các lần tạo sau sẽ nhanh hơn."}

    # --- hang loat -----------------------------------------------------------------
    @staticmethod
    def _proj_opts(opts):
        mu = opts.get("music") or {}
        return {"target_sec": float(opts.get("target_sec") or 0) or None, "master": opts.get("master") or "none",
                "music": mu if mu.get("file") else None}

    @property
    def pending_dir(self):
        p = os.path.join(self.store.data_dir, ".hangdoi_cho")
        os.makedirs(p, exist_ok=True)
        return p

    def pending_save(self, req):
        name = f"{dt.datetime.now():%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:6]}.json"
        write_json(os.path.join(self.pending_dir, name), req)
        return name

    def pending_drop(self, name):
        try:
            os.remove(os.path.join(self.pending_dir, os.path.basename(name)))
        except OSError:
            pass

    def unfinished_batches(self):
        """Cac dot hang loat dang chay do thi may tat / mat dien / loi -> co the chay tiep."""
        out = []
        try:
            names = os.listdir(self.store.out_dir)
        except OSError:
            return out
        active = getattr(self, "active_batches", set())
        for f in sorted(names, reverse=True):
            if not f.startswith("HangLoat_") or f in active:
                continue
            meta = read_json(os.path.join(self.store.out_dir, f, "batch.json"))
            if meta and meta.get("state") == "running" and meta.get("req"):
                done = sum(1 for x in meta.get("items", []) if x.get("status") == "done")
                out.append({"folder": f, "title": meta.get("title"), "done": done, "count": meta.get("count"),
                            "time": meta.get("time")})
        # dot da xep hang nhung chua kip chay (chi tinh khi khong con nam trong hang doi hien tai)
        live = {getattr(j, "pending_file", None) for j in list(getattr(self, "worker", None).jobs.values())} if getattr(self, "worker", None) else set()
        for f in sorted(os.listdir(self.pending_dir)):
            if f in live or not f.endswith(".json"):
                continue
            req = read_json(os.path.join(self.pending_dir, f)) or {}
            its = [i for i in (req.get("items") or []) if (i.get("text") or "").strip()]
            out.append({"pending": f, "title": ((req.get("options") or {}).get("title") or "Đợt chưa chạy"), "done": 0,
                        "count": len(its), "time": f[:15]})
        return out[:10]

    def batch_dismiss(self, folder):
        bj = os.path.join(self.store.out_dir, os.path.basename(folder), "batch.json")
        meta = read_json(bj)
        if meta:
            meta["state"] = "stopped"
            write_json(bj, meta)

    def batch(self, job, req, resume=None):
        """Moi doan = 1 ban ghi 'sua tung cau': chia cau, doc noi mach, tu kiem tra thieu chu."""
        st = self.store.settings()
        opts = req.get("options") or {}
        items = [i for i in (req.get("items") or []) if (i.get("text") or "").strip()]
        if not items:
            raise ValueError("Chưa có nội dung nào để chạy")
        lang = opts.get("language", st["language"]) or None
        quality = st["quality"]
        fmt = st["format"]
        normalize = bool(opts.get("normalize", st["normalize"]))
        do_check = bool(opts.get("check", st.get("check_words", True)))
        seed = opts.get("seed")
        seed = int(seed) if seed not in (None, "") else random.randint(1, 2 ** 31 - 1)
        ts = dt.datetime.now()
        title = (opts.get("title") or "").strip() or f"Hàng loạt {ts:%H:%M %d/%m}"
        prev = None
        if resume:
            bid = os.path.basename(resume)
            prev = read_json(os.path.join(self.store.out_dir, bid, "batch.json")) or {}
            title = prev.get("title") or title
            seed = int(prev.get("seed", seed))
        else:
            bid = f"HangLoat_{ts:%Y%m%d_%H%M%S}_{slugify(title, 20)}"
        folder = os.path.join(self.store.out_dir, bid)
        os.makedirs(folder, exist_ok=True)
        n = len(items)
        job.items = [{"index": i, "status": "queued", "file": None, "duration": None, "error": None, "flagged": 0,
                      "project": None} for i in range(n)]
        if prev:  # chay tiep: giu cac doan da xong
            for i, x in enumerate(prev.get("items", [])[:n]):
                if x.get("status") == "done" and x.get("file") and os.path.isfile(self.store.resolve(x["file"])):
                    job.items[i].update({k: x.get(k) for k in ("status", "file", "duration", "flagged", "project",
                                                               "sentences", "auto_fixed")})
        self.active_batches = getattr(self, "active_batches", set()) | {bid}
        popts = self._proj_opts(opts)

        def save_state(state="running"):
            write_json(os.path.join(folder, "batch.json"), {
                "title": title, "time": now_iso(), "count": n, "state": state, "req": req, "seed": seed,
                "items": [dict(job.items[i], text=items[i]["text"].strip(), voice=items[i].get("voice") or AUTO,
                               name=(items[i].get("name") or "").strip(), speaker=(items[i].get("speaker") or "").strip(),
                               speed=float(items[i].get("speed") or 1.0)) for i in range(n)],
                "ok": sum(1 for x in job.items if x["status"] == "done"), "options": {"proj": popts}})
        prepared = [{"text_raw": it["text"].strip(), "voice": it.get("voice") or AUTO,
                     "speed": float(it.get("speed") or 1.0), "name": (it.get("name") or "").strip(),
                     "speaker": (it.get("speaker") or "").strip()} for it in items]
        for v in sorted({p["voice"] for p in prepared if p["voice"] != AUTO}):
            if not self.store.voice_exists(v):
                for i, p in enumerate(prepared):
                    if p["voice"] == v:
                        job.items[i].update(status="error", error=f"Không tìm thấy giọng '{v}' trong thư viện")
        t_start = time.time()
        save_state()
        for i, p in enumerate(prepared):
            it = job.items[i]
            if it["status"] in ("error", "done"):
                continue
            job.check()
            it["status"] = "running"
            fname = f"{i + 1:03d}_{safe_filename(p['name']) if p['name'] else slugify(p['text_raw'], 40)}"
            pid = f"{bid}/.cau/{i + 1:03d}"
            req2 = {"text": p["text_raw"], "voice": p["voice"], "language": lang or "", "quality": quality,
                    "normalize": normalize, "speed": p["speed"], "format": fmt, "check": do_check,
                    "pause_ms": max(0, min(3000, int(opts.get("sentence_pause_ms", 600) or 0))), "seed": seed + 1000 * i,
                    "advanced": opts.get("advanced"), "tone": opts.get("tone") or st.get("tone"),
                    "min_similarity": opts.get("min_similarity", st.get("min_similarity", 85)),
                    "temperature": opts.get("temperature"), **popts}
            try:
                m = self.project_create(job, req2, pid=pid, link={"batch": bid, "index": i, "name": fname},
                                        prog=(i / n, (i + 1) / n), prefix=f"Đoạn {i + 1}/{n} · ")
            except Cancelled:
                save_state("stopped")
                self.active_batches.discard(bid)
                raise
            except Exception as e:  # noqa: BLE001
                self.engine.free_memory()
                it.update(status="error", error=friendly_error(e))
                continue
            flagged = sum(1 for sg in m["segments"] if sg.get("versions")
                          and (sg["versions"][sg.get("active", 0)].get("check") or {}).get("ok") is False)
            it.update(status="done", file=m["final"], duration=m["duration"], project=pid, flagged=flagged,
                      sentences=len(m["segments"]), auto_fixed=m.get("auto_fixed", 0), final_music=m.get("final_music"))
            save_state()
        ok = [i for i in range(n) if job.items[i]["status"] == "done"]
        meta = {"title": title, "time": now_iso(), "count": n, "ok": len(ok), "merged": None, "srt": None,
                "state": "done", "seed": seed,
                "duration": round(sum(job.items[i]["duration"] or 0 for i in ok), 2),
                "voices": sorted({p["voice"] for p in prepared}),
                "items": [dict(job.items[i], text=prepared[i]["text_raw"], voice=prepared[i]["voice"],
                               speed=prepared[i]["speed"], name=prepared[i]["name"],
                               speaker=prepared[i]["speaker"]) for i in range(n)],
                "options": {"language": lang or "", "quality": quality, "format": fmt, "normalize": normalize,
                            "temperature": opts.get("temperature"),
                            "merge": bool(opts.get("merge")), "srt": bool(opts.get("srt", True)),
                            "pause_ms": int(opts.get("pause_ms", st["pause_ms"]) or 0), "check": do_check,
                            "srt_speaker": bool(opts.get("srt_speaker", True)), "tone": opts.get("tone") or st.get("tone"),
                            "min_similarity": opts.get("min_similarity"),
                            "sentence_pause_ms": int(opts.get("sentence_pause_ms", 600) or 0), "proj": popts},
                "elapsed": round(time.time() - t_start, 1)}
        if ok and opts.get("merge"):
            job.message = "Đang ghép thành 1 file…"
            self._batch_merge(folder, meta, meta["options"])
        write_json(os.path.join(folder, "batch.json"), meta)
        self.active_batches.discard(bid)
        failed = n - len(ok)
        job.message = f"Xong {len(ok)}/{n} đoạn" + (f", {failed} đoạn lỗi" if failed else "")
        return {"folder": bid, "ok": len(ok), "failed": failed, "merged": meta["merged"], "srt": meta["srt"],
                "merged_music": meta.get("merged_music"),
                "elapsed": round(time.time() - t_start, 1), "duration": meta["duration"]}

    def batch_regen(self, job, folder_id, index, text=None, voice=None, speed=None, name=None):
        """Tao lai ca 1 doan (chia cau, noi mach, kiem tra) roi ghep lai file tong + phu de."""
        folder = self.store.resolve("outputs/" + folder_id)
        meta = read_json(os.path.join(folder, "batch.json"))
        if not meta:
            raise FileNotFoundError("Không tìm thấy đợt hàng loạt")
        o = meta.get("options") or {}
        it = meta["items"][index]
        changed = False
        if text is not None and text.strip():
            it["text"] = text.strip(); changed = True
        if voice:
            it["voice"] = voice; changed = True
        if speed:
            try:
                it["speed"] = float(speed); changed = True
            except (TypeError, ValueError):
                pass
        if name is not None and name.strip() and not it.get("file"):
            it["name"] = name.strip(); changed = True
        if changed:
            write_json(os.path.join(folder, "batch.json"), meta)
        nm = it.get("name") or ""
        if it.get("file"):
            fname = os.path.splitext(os.path.basename(self.store.resolve(it["file"])))[0]
        else:
            fname = f"{index + 1:03d}_{safe_filename(nm) if nm else slugify(it['text'], 40)}"
        pid = f"{folder_id}/.cau/{index + 1:03d}"
        req2 = {"text": it["text"], "voice": it.get("voice") or AUTO, "language": o.get("language", ""),
                "quality": "standard", "normalize": o.get("normalize", True), "speed": it.get("speed") or 1.0,
                "format": "wav", "check": o.get("check", True), "pause_ms": int(o.get("sentence_pause_ms", 600)),
                "tone": o.get("tone"), "min_similarity": o.get("min_similarity", self.store.settings().get("min_similarity", 85)),
                "temperature": o.get("temperature"),
                **(o.get("proj") or {})}
        m = self.project_create(job, req2, pid=pid, link={"batch": folder_id, "index": index, "name": fname},
                                prefix=f"Đoạn {index + 1} · ")
        sync = m.get("batch_sync") or {}
        return {"item": sync.get("item") or {"file": m["final"], "duration": m["duration"]}, "merged": sync.get("merged"),
                "srt": sync.get("srt"), "duration": sync.get("duration")}

    def _batch_merge(self, folder, meta, o):
        sr = self.engine.sr
        pause = np.zeros(int(sr * max(0, int(o.get("pause_ms", 400))) / 1000.0), dtype=np.float32)
        parts, cues, t = [], [], 0.0
        ok = [x for x in meta["items"] if x.get("file")]
        for n, x in enumerate(ok):
            w, wsr = audio_io.read_audio(self.store.resolve(x["file"]))
            if wsr != sr:
                w = np.interp(np.linspace(0, len(w) - 1, int(len(w) * sr / wsr)), np.arange(len(w)), w).astype(np.float32)
            d = len(w) / sr
            label = expressive.strip_tags(x["text"])
            pf = f"{x['speaker']}: " if (o.get("srt_speaker", True) and x.get("speaker")) else ""
            sub = None
            if x.get("project"):
                try:
                    sub = self.project_cues(self.project_load(x["project"]), offset=t, prefix=pf)
                except Exception:  # noqa: BLE001
                    sub = None
            if sub:
                cues.extend(sub)
            else:
                cues.extend(self.words_to_cues(self.span_words(label, t, t + d, pf)))
            parts.append(w)
            t += d
            if n < len(ok) - 1:
                parts.append(pause)
                t += len(pause) / sr
        if not parts:
            return
        merged = np.concatenate(parts)
        for ext in (".wav", ".mp3"):
            f = os.path.join(folder, "000_ghep_tat_ca" + ext)
            if os.path.isfile(f):
                os.remove(f)
        mp = audio_io.write_audio(os.path.join(folder, "000_ghep_tat_ca.wav"), merged, sr, o.get("format", "wav"))
        meta["merged"] = self.store.rel(mp)
        meta["duration"] = round(len(merged) / sr, 2)
        mu = (o.get("proj") or {}).get("music") or {}
        meta.pop("merged_music", None)
        for ext in (".wav", ".mp3"):
            f = os.path.join(folder, "000_ghep_tat_ca (co nhac)" + ext)
            if os.path.isfile(f):
                os.remove(f)
        if mu.get("file"):
            try:
                mw, msr = self.music_load(mu["file"])
                mx = addons.limit(addons.mix_music(merged, sr, mw, msr, under_db=float(mu.get("under_db", -12)),
                                                   tail=float(mu.get("tail", 2.5))), sr, -1.0).astype(np.float32)
                meta["merged_music"] = self.store.rel(audio_io.write_audio(
                    os.path.join(folder, "000_ghep_tat_ca (co nhac).wav"), mx, sr, o.get("format", "wav")))
            except Exception as e:  # noqa: BLE001
                log.warning("Khong ghep duoc nhac nen: %s", e)
        if o.get("srt", True):
            fmt = self.store.settings().get("sub_format", "srt")
            for ext in ("srt", "vtt", "ass"):
                f = os.path.join(folder, "000_phu_de." + ext)
                if os.path.isfile(f):
                    os.remove(f)
            sp = os.path.join(folder, "000_phu_de.srt")
            with open(sp, "w", encoding="utf-8-sig") as f:
                f.write(subtitles.render(cues, "srt"))
            if fmt in ("vtt", "ass"):
                with open(os.path.join(folder, "000_phu_de." + fmt), "w", encoding="utf-8-sig") as f:
                    f.write(subtitles.render(cues, fmt))
            meta["srt"] = self.store.rel(sp)

    # --- doc van ban theo tung cau: sua & thay the tung cau --------------------------
    def _pdir(self, pid):
        d = self.store.resolve(os.path.join("outputs", pid))
        if not os.path.isfile(os.path.join(d, "project.json")):
            raise FileNotFoundError("Không tìm thấy bản ghi này (có thể đã bị xóa)")
        return d

    def project_load(self, pid):
        return read_json(os.path.join(self._pdir(pid), "project.json"))

    def _project_prompt(self, pid):
        path = os.path.join(self._pdir(pid), "prompt.pt")
        key = "#du_an:" + pid
        mt = os.path.getmtime(path)
        hit = self.prompts.get(key)
        if hit and hit[0] == mt:
            return hit[1]
        p = self.engine.load_prompt(path)
        self.prompts[key] = (mt, p)
        return p

    @staticmethod
    def _vinfo(cand):
        p = cand.get("pace") or {}
        return {"syl": p.get("syl"), "act": p.get("act"), "req": p.get("req")}

    def _fill_pace(self, m, only_active=True):
        """Bo sung so tieng / thoi luong noi cho cac ban cu chua co (de tinh nhip trung binh)."""
        st = self.store.settings()
        dic = None
        lang = m.get("language") or "vi"
        for s in m.get("segments", []):
            vs = s.get("versions") or []
            pick = [vs[s.get("active", 0)]] if (only_active and vs) else vs
            for v in pick:
                if v.get("act") is not None and v.get("syl") is not None:
                    continue
                try:
                    w, wsr = audio_io.read_audio(self.store.resolve(v["file"]))
                    if dic is None:
                        dic = self.store.dictionary()
                    v["act"] = round(addons.active_speech(w, wsr), 3)
                    v["syl"] = syl_count(vi_text.prepare_text(v.get("text") or s["text"], st, dic, m.get("normalize", True), lang))
                except Exception as e:  # noqa: BLE001
                    log.warning("Khong do duoc nhip cau: %s", e)

    def voice_ref_rate(self, name):
        """Nhip doc (tieng/giay) cua chinh doan giong mau - dung lam moc khi doan van con it cau."""
        try:
            vm = self.store.voice_meta(name)
            if vm.get("ref_rate"):
                return vm["ref_rate"]
            ref = self.store.vpath(name, "ref.wav")
            n = syl_count(vm.get("ref_text") or "")
            if n < 6 or not os.path.isfile(ref):
                return None
            w, wsr = audio_io.read_audio(ref)
            a = addons.active_speech(w, wsr)
            if a < 1.0:
                return None
            vm["ref_rate"] = round(n / a, 3)
            self.store.set_voice_meta(name, vm)
            return vm["ref_rate"]
        except Exception as e:  # noqa: BLE001
            log.warning("Khong do duoc nhip giong mau: %s", e)
            return None

    def project_pace(self, m, exclude=None):
        self._fill_pace(m)
        ents = [s["versions"][s.get("active", 0)] for i, s in enumerate(m["segments"])
                if s.get("versions") and i != exclude]
        R, k = pace_stats(ents)
        if R is None:  # doan qua ngan: lay nhip cua chinh giong mau
            r0 = self.voice_ref_rate(m["voice"]) if m.get("voice") and self.store.voice_exists(m["voice"]) else None
            if r0:
                R = r0 * float(m.get("speed", 1.0))
        return R, k

    def project_render(self, pid, m):
        """Ghep cac cau (ban dang chon) thanh 1 file hoan chinh (+ hau ky, nhac nen)."""
        d = self._pdir(pid)
        sr = self.engine.sr
        gap = int(m.get("pause_ms", 250))
        segs = m["segments"]
        loud = self._loudness_gains(segs) if m.get("level", True) else {}
        waves = {}
        for i, s in enumerate(segs):
            s.pop("emo", None)
            if not s.get("versions"):
                continue
            v = s["versions"][s.get("active", 0)]
            w, wsr = audio_io.read_audio(self.store.resolve(v["file"]))
            # bo lang thua dau/cuoi cau -> khoang nghi giua cac cau dung bang so da dat
            if m.get("gap_exact"):
                w = addons.trim_edges(w, sr)
            if loud.get(i):
                w = np.clip(w * loud[i], -0.99, 0.99)
            waves[i] = w
        if not waves:
            raise ValueError("Chưa có câu nào được tạo thành công")
        order = [i for i in range(len(segs)) if i in waves]
        speech = sum(len(waves[i]) for i in order) / sr
        weights = [2.2 if segs[i].get("gap") == "para" else 1.0 for i in order[:-1]]
        target = float(m.get("target_sec") or 0)
        fit = None
        if target > 0 and m.get("fit_gaps", True) and weights:
            # co gian khoang nghi de vua thoi luong muc tieu (gioi han 120 - 1500 ms)
            g = (target - speech) * 1000 / sum(weights)
            gap = int(round(min(1500, max(120, g))))
        parts, t = [], 0.0
        for k, i in enumerate(order):
            s = segs[i]
            s["start"] = round(t, 3)
            parts.append(waves[i])
            t += len(waves[i]) / sr
            s["end"] = round(t, 3)
            if k < len(order) - 1:
                n = int(sr * gap * weights[k] / 1000.0)
                parts.append(np.zeros(n, dtype=np.float32))
                t += n / sr
        full = np.concatenate(parts)
        full = addons.apply_tone(full, sr, m.get("tone"))
        if target > 0:
            actual = round(len(full) / sr, 2)
            fit = {"target": target, "actual": actual, "diff": round(actual - target, 2), "gap": gap,
                   "auto_gap": bool(m.get("fit_gaps", True)), "suggest": []}
            excess = actual - target
            if excess > 0.4 and len(order) > 2:
                # goi y bo cau (khong bo cau dau/cuoi): uu tien 1 cau vua du bu phan du
                cand = [(i, len(waves[i]) / sr + gap / 1000.0) for i in order[1:-1]]
                one = [c for c in cand if c[1] >= excess]
                if one:
                    fit["suggest"] = [min(one, key=lambda c: c[1])[0]]
                else:
                    acc, pick = 0.0, []
                    for i, dd in sorted(cand, key=lambda c: -c[1]):
                        pick.append(i)
                        acc += dd
                        if acc >= excess:
                            break
                    fit["suggest"] = sorted(pick)
        m["fit"] = fit
        try:
            R, _k = self.project_pace(m)
            m["pace_rate"] = round(R, 3) if R else None
            for sg in segs:
                dv = pace_dev(sg["versions"][sg.get("active", 0)], R) if sg.get("versions") else None
                sg["pace_dev"] = int(round(dv * 100)) if dv is not None else None
        except Exception as e:  # noqa: BLE001
            log.warning("Khong tinh duoc nhip doan: %s", e)
        sw = [(sg["versions"][sg.get("active", 0)].get("sim"), sg["versions"][sg.get("active", 0)].get("duration", 1))
              for sg in segs if sg.get("versions")]
        sw = [(a, b) for a, b in sw if a is not None]
        m["sim"] = int(round(sum(a * b for a, b in sw) / sum(b for _, b in sw))) if sw else None
        L = m.get("link")
        base = os.path.join(self.store.resolve("outputs/" + L["batch"]), L["name"]) if L else os.path.join(d, "ban_hoan_chinh")
        # Hau ky theo nen tang (giu ban chua xu ly de nghe so sanh A/B)
        raw_p = os.path.join(d, "ban_chua_hau_ky.wav")
        mp = m.get("master") or "none"
        if mp != "none":
            audio_io.write_audio(raw_p, full, sr, "wav")
            full, info = addons.master(full, sr, mp)
            m["raw"] = self.store.rel(raw_p)
            m["master_info"] = info
        else:
            m.pop("raw", None)
            m.pop("master_info", None)
            if os.path.isfile(raw_p):
                os.remove(raw_p)
        for ext in (".wav", ".mp3"):
            for f in (base + ext, base + " (co nhac)" + ext):
                if os.path.isfile(f):
                    os.remove(f)
        out = audio_io.write_audio(base + ".wav", full, sr, m.get("format", "wav"))
        m["final"] = self.store.rel(out)
        m["duration"] = round(len(full) / sr, 2)
        # Nhac nen tu ha am khi co giong
        m.pop("final_music", None)
        mu = m.get("music") or {}
        if mu.get("file"):
            try:
                mw, msr = self.music_load(mu["file"])
                mixed = addons.mix_music(full, sr, mw, msr, under_db=float(mu.get("under_db", -12)),
                                         tail=float(mu.get("tail", 2.5)))
                ceil = (addons.MASTER_PRESETS.get(mp) or {}).get("ceiling", -1.0)
                mixed = addons.limit(mixed, sr, ceil).astype(np.float32)
                mo = audio_io.write_audio(base + " (co nhac).wav", mixed, sr, m.get("format", "wav"))
                m["final_music"] = self.store.rel(mo)
                m["music_duration"] = round(len(mixed) / sr, 2)
            except Exception as e:  # noqa: BLE001
                log.warning("Khong ghep duoc nhac nen: %s", e)
                m["music_error"] = friendly_error(e)
        m["rev"] = int(m.get("rev", 0)) + 1
        m["updated"] = now_iso()
        write_json(os.path.join(d, "project.json"), m)
        if L:
            m["batch_sync"] = self._sync_batch_item(L, m)
        return m

    def _sync_batch_item(self, L, m):
        """Sau khi sua cau trong 1 doan hang loat: cap nhat doan do + ghep lai file tong/phu de."""
        folder = self.store.resolve("outputs/" + L["batch"])
        bj = os.path.join(folder, "batch.json")
        meta = read_json(bj)
        if not meta:
            return None
        it = meta["items"][L["index"]]
        flagged = sum(1 for sg in m["segments"] if sg.get("versions")
                      and (sg["versions"][sg.get("active", 0)].get("check") or {}).get("ok") is False)
        it.update(file=m["final"], duration=m["duration"], status="done", error=None, text=m["text"], flagged=flagged,
                  project=m["id"])
        meta["ok"] = sum(1 for x in meta["items"] if x.get("file"))
        o = meta.get("options") or {}
        if o.get("merge"):
            self._batch_merge(folder, meta, o)
        write_json(bj, meta)
        it["final_music"] = m.get("final_music")
        return {"item": it, "merged": meta.get("merged"), "srt": meta.get("srt"), "duration": meta.get("duration"),
                "merged_music": meta.get("merged_music"),
                "folder": L["batch"], "index": L["index"]}

    def _loudness_gains(self, segs):
        """Can bang am luong giua cac cau (theo muc to trung binh cua phan co tieng noi)."""
        lv = {}
        for i, s in enumerate(segs):
            if not s.get("versions"):
                continue
            try:
                w, sr = audio_io.read_audio(self.store.resolve(s["versions"][s.get("active", 0)]["file"]))
                lv[i] = speech_rms(w, sr)
            except Exception:  # noqa: BLE001
                pass
        vals = sorted(v for v in lv.values() if v > 1e-4)
        if len(vals) < 2:
            return {}
        target = vals[len(vals) // 2]
        return {i: float(min(1.5, max(0.67, target / v))) for i, v in lv.items() if v > 1e-4}

    def project_create(self, job, req, pid=None, link=None, prog=(0.0, 1.0), prefix=""):
        st = self.store.settings()
        text_raw = (req.get("text") or "").strip()
        if not text_raw:
            raise ValueError("Hãy nhập nội dung cần đọc")
        segs = split_sentences(text_raw)
        lang = req.get("language", st["language"]) or None
        quality = req.get("quality") or st["quality"]
        normalize = bool(req.get("normalize", st["normalize"]))
        speed = float(req.get("speed") or 1.0)
        voice = req.get("voice") or AUTO
        seed = req.get("seed")
        seed = int(seed) if seed not in (None, "") else random.randint(1, 2 ** 31 - 1)
        dic = self.store.dictionary()
        ts = dt.datetime.now()
        if pid is None:
            pid = f"DocVanBan_{ts:%Y%m%d_%H%M%S}_{slugify(text_raw, 24)}"
        d = self.store.resolve("outputs/" + pid)
        if link and os.path.isdir(d):
            shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d, exist_ok=True)
        p0, p1 = prog
        intensity = float(req.get("emo_intensity", 1.0) or 0)
        preps = [self.seg_prep(s["text"], st, dic, normalize, lang, intensity) for s in segs]
        norm = [x[0] for x in preps]
        emos = [x[1] or {} for x in preps]
        etempo = [float(e.get("tempo", 1.0)) for e in emos]
        sr = self.engine.sr
        adv = req.get("advanced")
        t0 = time.time()
        prompt, cached = None, None
        results = {}
        if voice != AUTO:
            job.message = f"{prefix}Đang lấy giọng “{voice}” từ thư viện…"
            prompt, cached = self.get_prompt(voice)
            self.engine.save_prompt(prompt, os.path.join(d, "prompt.pt"))
        else:
            # Giong tu dong: tao cau dau tien, roi dung chinh cau do lam giong mau cho cac cau sau -> giong dong nhat
            job.message = f"{prefix}Đang tạo câu 1 (giọng tự động)…"
            w = self.engine.generate([norm[0]], language=lang, speeds=[speed * etempo[0]], quality=quality, seed=seed,
                                     instructs=[emos[0].get("instruct")] if emos[0].get("instruct") else None, advanced=adv)[0]
            results[0] = w
            job.check()
            job.message = "Đang giữ giọng này cho các câu tiếp theo…"
            prompt = self.engine.make_prompt(w, sr, norm[0])
            self.engine.save_prompt(prompt, os.path.join(d, "prompt.pt"))
        job.eta = self.estimate(sum(len(x) for x in norm), quality)
        # Drama-3 doc on dinh -> bo tu cham diem / tu sua thieu chu / chinh nhip (ton nhieu thoi gian)
        drama = voice != AUTO and self.engine.drama_enabled()
        if req.get("temperature") is not None:
            job.meta["drama_temp"] = max(0.2, min(0.9, float(req["temperature"])))
        check = bool(req.get("check", st.get("check_words", True))) and not drama
        checks, fixed, errors = {}, {}, {}
        anchor = prompt  # giong chuan: giong trong thu vien (hoac cau 1 voi giong tu dong)
        vp = self.voiceprint(voice, job) if voice != AUTO and not drama else None
        min_sim = int(req.get("min_similarity", st.get("min_similarity", 85)) or 0) if vp is not None else 0
        sims = {}
        paces = {}      # i -> {syl, act, req} cua ban dang dung
        devs = {}
        # Nhip cua chinh giong mau - chi dung de uoc luong "thoi luong muc tieu" (khong ep do dai tung cau)
        r0 = self.voice_ref_rate(voice) if voice != AUTO else None
        seedR = r0 * speed if r0 else None
        # Thoi luong muc tieu: uoc tinh truoc theo so tieng -> chinh toc do doc trong gioi han tu nhien (±10%),
        # phan con lai do khoang nghi tu co gian khi ghep
        target = float(req.get("target_sec") or 0)
        base_speed, fit_f = speed, 1.0
        if target > 0:
            R0 = seedR or 4.2 * speed
            est_speech = sum(syl_count(t) / R0 + 0.18 * punct_count(t) + 0.1 for t in norm)
            W = sum(2.2 if sg["gap"] == "para" else 1.0 for sg in segs[:-1])
            pref = int(req.get("pause_ms") if req.get("pause_ms") is not None else 600)
            lo, hi = max(150, pref * 0.5), 1200
            if W:
                g_need = (target - est_speech) * 1000 / W
                if g_need < lo or g_need > hi:
                    g_use = lo if g_need < lo else hi
                    fit_f = est_speech / max(0.5, target - g_use * W / 1000)
            else:
                fit_f = est_speech / max(0.5, target)
            fit_f = min(1.12, max(0.9, fit_f))
            if abs(fit_f - 1) > 0.01:
                speed = speed * fit_f
                seedR = seedR * fit_f if seedR else None
                job.message = f"{prefix}Thời lượng mục tiêu {target:g} giây → đọc {'nhanh' if fit_f > 1 else 'chậm'} hơn {abs(fit_f - 1) * 100:.0f}%"

        def active(i):
            return fixed[i]["wav"] if i in fixed else results.get(i)

        # Tao NOI MACH tung cau: cau sau duoc "nghe" cau ngay truoc no (cung giong mau) de giu dung
        # tong giong, nhip do va cach nhan nha -> ghep lai lien mach nhu doc mot lan.
        for i in range(len(segs)):
            job.check()
            job.progress = min(0.97, p0 + (p1 - p0) * i / len(segs))
            ctx = anchor
            if i > 0 and active(i - 1) is not None:
                try:
                    ctx = self.engine.context_prompt(anchor, active(i - 1), sr, norm[i - 1])
                except Exception as e:  # noqa: BLE001
                    log.warning("Khong tao duoc ngu canh: %s", e)
            lbl = f"{prefix}Câu {i + 1}/{len(segs)}"
            if i in results:  # cau 1 cua giong tu dong da tao o tren
                paces[i] = {"syl": syl_count(norm[i]), "act": round(addons.active_speech(results[i], sr), 3),
                            "req": self.engine.estimate_duration(norm[i], None, speed * etempo[i]), "tempo": etempo[i]}
                if check:
                    c = self.check_audio(results[i], norm[i], lang)
                    if c:
                        checks[i] = c
                        if not c["ok"]:
                            best = self.smart_generate(job, norm[i], ctx, lang, speed * etempo[i], quality, adv, start=1, tries=3,
                                                       instruct=emos[i].get("instruct"),
                                                       label=lbl, vp=vp, min_sim=min_sim)
                            if best and best["check"] and best["check"]["score"] > c["score"]:
                                fixed[i] = best
                continue
            job.message = f"Đang tạo {lbl}…"
            et = etempo[i]
            try:
                # Luot dau: de model tu doc theo nhip tu nhien cua giong mau (nhu ban 2.0) - khong ep do dai.
                # Cau nao lech nhip ro rang se duoc chinh rieng o luot cuoi.
                best = self.smart_generate(job, norm[i], ctx, lang, speed * et, quality, adv, start=0,
                                           tries=3 if (check or min_sim) else 1, check=check, label=lbl, seed=seed + i,
                                           vp=vp, min_sim=min_sim, instruct=emos[i].get("instruct"))
            except Cancelled:
                raise
            except Exception as e:  # noqa: BLE001
                self.engine.free_memory()
                errors[i] = friendly_error(e)
                continue
            results[i] = best["wav"]
            sims[i] = best.get("sim")
            paces[i] = dict(self._vinfo(best), tempo=et)
            if best.get("check"):
                checks[i] = best["check"]
            if best.get("first") is not None and best.get("try", 1) > 1:
                # Giu ban dau lam ban 1, ban da tu sua (thieu chu / lech nhip) lam ban 2
                fixed[i] = best
                results[i] = best["first"]["wav"]
                checks[i] = best["first"]["check"]
                sims[i] = best["first"].get("sim")
                devs[i] = dict(self._vinfo(best["first"]), tempo=et)

        # Luot cuoi: so nhip tung cau voi nhip trung binh CA DOAN -> cau nao nhanh/cham bat thuong thi tao lai dung nhip
        pacefix = {}
        R_all, k_all = pace_stats(list(paces.values()))
        if R_all and len(paces) >= 3 and not drama:
            bad = []
            for i, e in paces.items():
                dv = pace_dev(e, R_all)
                if dv is not None and abs(dv) > PACE_FIX_TOL and e.get("req"):
                    bad.append((abs(dv), i))
            for _, i in sorted(bad, reverse=True)[:max(1, int(len(segs) * 0.3 + 0.5))]:
                job.check()
                lbl = f"{prefix}Câu {i + 1}/{len(segs)}"
                job.message = f"Đang chỉnh nhịp {lbl} (đọc {'nhanh' if pace_dev(paces[i], R_all) > 0 else 'chậm'} hơn các câu khác)…"
                ctx = anchor
                if i > 0 and active(i - 1) is not None:
                    try:
                        ctx = self.engine.context_prompt(anchor, active(i - 1), sr, norm[i - 1])
                    except Exception:  # noqa: BLE001
                        pass
                try:
                    et = etempo[i]
                    e0 = paces[i]
                    dv0 = pace_dev(e0, R_all)
                    # Do dai moi = do dai model vua tu chon x muc lech (nhanh 30% -> dai them 30%), gioi han 0.75–1.35x
                    f_len = min(1.35, max(0.75, 1.0 + dv0))
                    dur = round(float(e0["req"]) * f_len, 3)
                    nb = self.smart_generate(job, norm[i], ctx, lang, speed * et, quality, adv, start=0, tries=1, check=check,
                                             label=lbl, vp=vp, min_sim=min_sim, dur=dur, pace=R_all * et,
                                             instruct=emos[i].get("instruct"))
                except Cancelled:
                    raise
                except Exception as e:  # noqa: BLE001
                    log.warning("Chinh nhip that bai: %s", e)
                    continue
                old_ck = (fixed[i]["check"] if i in fixed else checks.get(i))
                if nb.get("dev") is not None and abs(nb["dev"]) < abs(pace_dev(paces[i], R_all)) \
                        and (not old_ck or not nb["check"] or nb["check"]["ok"] or not old_ck["ok"]):
                    devs.setdefault(i, paces[i])  # giu so do cua ban cu
                    pacefix[i] = nb
                    paces[i] = dict(self._vinfo(nb), tempo=etempo[i])
        self.store.record_speed(sum(len(x) for x in norm), time.time() - t0, quality)
        elapsed = time.time() - t0
        seg_meta = []
        veq = self.voice_eq(voice)            # EQ rieng cua giong (luu kem tung ban de go ra khi lam ngu canh)
        eqk = {"eq": veq} if veq else {}
        for i, s in enumerate(segs):
            vers = []
            if i in results:
                f = audio_io.write_audio(os.path.join(d, f"cau_{i + 1:03d}_b1.wav"), self.eq_out(results[i], sr, eq=veq), sr, "flac")
                vers.append({"file": self.store.rel(f), "duration": round(len(results[i]) / sr, 2), "seed": seed + i,
                             "check": checks.get(i), "sim": sims.get(i), **eqk,
                             **(devs.get(i) or (paces.get(i) if i not in fixed else {}) or {})})
            if i in fixed:
                b = fixed[i]
                f = audio_io.write_audio(os.path.join(d, f"cau_{i + 1:03d}_b2.wav"), self.eq_out(b["wav"], sr, eq=veq), sr, "flac")
                vers.append({"file": self.store.rel(f), "duration": round(len(b["wav"]) / sr, 2), "seed": b["seed"],
                             "check": b["check"], "auto_fix": True, **eqk, "sim": b.get("sim"), **self._vinfo(b), "tempo": etempo[i]})
            if i in pacefix:
                b = pacefix[i]
                f = audio_io.write_audio(os.path.join(d, f"cau_{i + 1:03d}_b{len(vers) + 1}.wav"), self.eq_out(b["wav"], sr, eq=veq), sr, "flac")
                vers.append({"file": self.store.rel(f), "duration": round(len(b["wav"]) / sr, 2), "seed": b["seed"],
                             "check": b["check"], "auto_fix": True, "pace_fix": True, **eqk, "sim": b.get("sim"), **self._vinfo(b),
                             "tempo": etempo[i]})
            seg_meta.append({"text": s["text"], "gap": s["gap"], "emo": preps[i][2], "active": len(vers) - 1 if vers else 0,
                             "versions": vers, "error": errors.get(i)})
        m = {"type": "project", "id": pid, "text": text_raw, "voice": voice if voice != AUTO else "",
             "language": lang or "", "quality": quality, "speed": speed, "normalize": normalize,
             "format": req.get("format") or st["format"], "pause_ms": int(req.get("pause_ms") if req.get("pause_ms") is not None else 600),
             "seed": seed, "time": now_iso(), "elapsed": round(elapsed, 2), "cached": cached,
             "advanced": adv or {}, "check": check, "segments": seg_meta, "min_similarity": min_sim,
             "temperature": job.meta.get("drama_temp") if drama else None, "drama": drama,
             "tone": req.get("tone") or st.get("tone", "natural"),
             "auto_fixed": len(fixed), "pace_fixed": len(pacefix), "gap_exact": True,
             "target_sec": target or None, "fit_gaps": True, "fit_speed": round(fit_f, 3), "base_speed": base_speed,
             "master": req.get("master") or "none",
             "music": req.get("music") if (req.get("music") or {}).get("file") else None,
             "flagged": sum(1 for i in checks if not checks[i]["ok"])}
        if link:
            m["link"] = link
        if voice != AUTO:
            self.store.touch_voice(voice)
            # (Ban 2.1 tung "hoc nhip" luu vao giong -> bi troi cham dan qua moi lan dung; da bo, xoa so lieu cu.)
            try:
                vm = self.store.voice_meta(voice)
                if "pace" in vm:
                    vm.pop("pace", None)
                    self.store.set_voice_meta(voice, vm)
            except Exception:  # noqa: BLE001
                pass
        job.message = f"{prefix}Đang ghép thành 1 file…"
        write_json(os.path.join(d, "project.json"), m)
        return self.project_render(pid, m)

    def project_variants(self, job, req, n):
        """Tao n phien ban ca bai (cach doc khac nhau) de nghe so sanh roi chon."""
        n = max(2, min(4, int(n)))
        ts = dt.datetime.now()
        base = f"DocVanBan_{ts:%Y%m%d_%H%M%S}_{slugify((req.get('text') or '').strip(), 24)}"
        seed0 = req.get("seed")
        seed0 = int(seed0) if seed0 not in (None, "") else random.randint(1, 2 ** 31 - 1)
        out = []
        for k in range(n):
            job.check()
            r2 = dict(req, seed=seed0 + 7919 * k)
            m = self.project_create(job, r2, pid=f"{base}_ban{k + 1}", prog=(k / n, (k + 1) / n),
                                    prefix=f"Phiên bản {k + 1}/{n} · ")
            m["variant"] = k + 1
            out.append(m)
        job.message = f"Xong {n} phiên bản"
        return {"type": "variants", "projects": out}

    def project_regen(self, job, pid, index, text=None, tempo=None):
        m = self.project_load(pid)
        st = self.store.settings()
        seg = m["segments"][index]
        if text is not None and text.strip():
            seg["text"] = text.strip()
        # Toc do rieng cua cau (nut "Cham hon" / "Nhanh hon"): moi lan ~10%
        tmp = float(seg.get("tempo", 1.0) or 1.0)
        if tempo == "faster":
            tmp = min(1.6, tmp * 1.1)
        elif tempo == "slower":
            tmp = max(0.6, tmp / 1.1)
        tmp = round(tmp, 3)
        lang = m.get("language") or None
        prompt = self._project_prompt(pid)
        job.message = f"Đang tạo lại câu {index + 1}…"
        # Ngu canh: cau lien truoc (hoac lien sau neu la cau dau) -> cau moi khop tong & nhip doan van
        ctx = prompt
        for j in (index - 1, index + 1):
            if 0 <= j < len(m["segments"]) and m["segments"][j].get("versions"):
                nb = m["segments"][j]
                try:
                    nv = nb["versions"][nb.get("active", 0)]
                    wv, wsr = audio_io.read_audio(self.store.resolve(nv["file"]))
                    if nv.get("eq"):      # cau truoc da ap EQ -> go ra de giong goc khong bi EQ chong 2 lan
                        wv = addons.eq_apply(wv, wsr, nv["eq"], invert=True)
                    nt = self.seg_prep(nb["text"], st, self.store.dictionary(), m.get("normalize", True), lang, float(m.get("emo_intensity", 1.0) or 0))[0]
                    ctx = self.engine.context_prompt(prompt, wv, wsr, nt)
                except Exception as e:  # noqa: BLE001
                    log.warning("Khong tao duoc ngu canh: %s", e)
                break
        t, emo, emo_name = self.seg_prep(seg["text"], st, self.store.dictionary(), m.get("normalize", True), lang, float(m.get("emo_intensity", 1.0) or 0))
        emo = emo or {}
        et = float(emo.get("tempo", 1.0))
        prev = seg["versions"][seg.get("active", 0)] if seg.get("versions") else None
        changed = text is not None and text.strip() and (not prev or prev.get("text", m["segments"][index]["text"]) != text.strip())
        # Lan dau tao lai: neu ban truoc bi thieu chu thi bat dau ngay bang cach "doc cham hon"
        start = 0 if changed or not (prev and prev.get("check") and not prev["check"]["ok"]) else 1
        drama = m.get("voice") not in (None, AUTO) and self.engine.drama_enabled()
        vp = self.voiceprint(m.get("voice"), job) if m.get("voice") and not drama else None
        min_sim = int(m.get("min_similarity", 0) or 0) if vp is not None else 0
        spd = float(m.get("speed", 1.0))
        if drama and m.get("temperature") is not None:
            job.meta["drama_temp"] = float(m["temperature"])
        # Do dai theo SO TIENG va nhip trung binh cua cac cau con lai -> cau moi deu nhip voi ca doan
        R, kk = self.project_pace(m, exclude=index)
        if tempo:
            start = 0
        dur, pace = None, None
        ttot = tmp * et
        if R:
            pace = R * ttot
            dur = self.target_duration(t, ctx, R, kk, spd * et, ttot)
        elif tempo and prev:
            base = prev.get("req") or self.engine.estimate_duration(t, ctx, spd * et)
            if base:
                dur = round(base * float(prev.get("tempo", 1.0) or 1.0) / ttot, 3)
        if tempo:
            job.message = f"Đang tạo lại câu {index + 1} {'nhanh' if tempo == 'faster' else 'chậm'} hơn…"
        best = self.smart_generate(job, t, ctx, lang, spd * et, m.get("quality", "standard"),
                                   m.get("advanced"), start=start, tries=1 if drama else 3,
                                   check=m.get("check", True) and not drama,
                                   label=f"Câu {index + 1}", vp=vp, min_sim=min_sim, dur=None if drama else dur,
                                   pace=None if drama else pace,
                                   instruct=emo.get("instruct"))
        w, sd = best["wav"], best["seed"]
        d = self._pdir(pid)
        m = self.project_load(pid)  # doc lai (co the vua doi ban khac trong luc cho)
        seg2 = m["segments"][index]
        seg2["text"] = seg["text"]
        seg2["tempo"] = tmp
        seg2["emo"] = emo_name
        n = len(seg2["versions"]) + 1
        veq = self.voice_eq(m.get("voice"))
        f = audio_io.write_audio(os.path.join(d, f"cau_{index + 1:03d}_b{n}.wav"), self.eq_out(w, self.engine.sr, eq=veq),
                                 self.engine.sr, "flac")
        seg2["versions"].append({"file": self.store.rel(f), "duration": round(len(w) / self.engine.sr, 2), "seed": sd,
                                 **({"eq": veq} if veq else {}),
                                 "text": seg["text"], "check": best["check"], "tries": best["try"], "sim": best.get("sim"),
                                 **self._vinfo(best), "tempo": round(tmp * et, 3)})
        seg2["active"] = len(seg2["versions"]) - 1
        seg2["error"] = None
        job.message = "Đang ghép lại bản hoàn chỉnh…"
        return self.project_render(pid, m)

    def project_delete_seg(self, pid, index):
        """Xoa han 1 cau khoi doan (file cu van giu trong thu muc), roi ghep lai."""
        m = self.project_load(pid)
        segs = m["segments"]
        if not 0 <= index < len(segs):
            raise ValueError("Câu không hợp lệ")
        if len(segs) <= 1:
            raise ValueError("Đoạn chỉ còn 1 câu — không thể xóa thêm")
        gone = segs.pop(index)
        # cau bi xoa la cau dau doan van -> cau ke tiep nhan dau ngat doan
        if gone.get("gap") == "para" and index < len(segs) and index > 0:
            segs[index - 1]["gap"] = "para"
        m["text"] = " ".join(sg["text"] for sg in segs)
        m.setdefault("deleted", []).append({"text": gone["text"], "time": now_iso()})
        return self.project_render(pid, m)

    @staticmethod
    def span_words(text, a, b, prefix=""):
        """Moc thoi gian tung tu trong 1 cau [a,b]: chia theo so tieng (tieng Viet moi tieng doc gan bang nhau)."""
        toks = orbiq.strip_tags(expressive.strip_tags(text or "")).split()
        if not toks:
            return []
        if prefix:
            toks[0] = prefix + toks[0]

        def wt(t):
            dg = re.sub(r"\D", "", t)
            w = 1.0 + (len(dg) * 0.9 if dg else 0.0)
            return w + (0.35 if re.search(r"[,;:.!?…]$", t) else 0.0)
        ws = [wt(t) for t in toks]
        tot = sum(ws) or 1.0
        out, cur = [], a
        for t, w in zip(toks, ws):
            d = (b - a) * w / tot
            out.append({"w": t, "a": round(cur, 3), "b": round(cur + d, 3)})
            cur += d
        return out

    def words_to_cues(self, words, mode=None, n=None):
        st = self.store.settings()
        mode = mode if mode in ("line1", "line2", "line3") else st.get("sub_lines", "line1")
        n = int(n or st.get("sub_words", 7) or 7)
        return subtitles.word_cues(words, mode, n)

    def project_cues(self, m, offset=0.0, prefix="", mode=None, n=None):
        """Phu de cho 1 ban ghi: moi lan hien 1/2/3 dong, moi dong toi da n tu (Cai dat -> Phu de)."""
        words = []
        first = True
        for sg in m["segments"]:
            if not sg.get("versions") or sg.get("end") is None:
                continue
            words += self.span_words(sg["text"], offset + sg["start"], offset + sg["end"], prefix if first else "")
            first = False
        return self.words_to_cues(words, mode, n)

    @property
    def music_dir(self):
        p = os.path.join(self.store.data_dir, "nhac")
        os.makedirs(p, exist_ok=True)
        return p

    def music_list(self):
        out = []
        for f in sorted(os.listdir(self.music_dir)):
            fp = os.path.join(self.music_dir, f)
            if os.path.isfile(fp) and not f.startswith("."):
                out.append({"name": f, "size": os.path.getsize(fp)})
        return out

    def music_load(self, name):
        fp = os.path.join(self.music_dir, os.path.basename(name))
        if not os.path.isfile(fp):
            raise FileNotFoundError(f"Không tìm thấy bài nhạc '{name}' trong thư viện nhạc")
        cache = getattr(self, "_music_cache", None)
        key = (fp, os.path.getmtime(fp))
        if cache and cache[0] == key:
            return cache[1]
        with open(fp, "rb") as fh:
            w, msr = audio_io.read_audio(fh.read())
        self._music_cache = (key, (w, msr))
        return w, msr

    def project_set_opts(self, pid, b):
        """Doi thoi luong muc tieu / hau ky / nhac nen roi ghep lai (khong tao lai giong)."""
        m = self.project_load(pid)
        if "target_sec" in b:
            t = float(b.get("target_sec") or 0)
            m["target_sec"] = t if t > 0 else None
            m["fit_gaps"] = True
            if t > 0:
                m["gap_exact"] = True
        if "master" in b:
            m["master"] = b.get("master") or "none"
        if "music" in b:
            mu = b.get("music") or {}
            m["music"] = mu if mu.get("file") else None
        m.pop("music_error", None)
        return self.project_render(pid, m)

    def project_set_pause(self, pid, pause_ms):
        m = self.project_load(pid)
        m["pause_ms"] = max(0, min(5000, int(pause_ms)))
        m["gap_exact"] = True  # tu gio khoang nghi = dung so nguoi dung nhap
        m["fit_gaps"] = False  # nguoi dung tu dat khoang nghi -> khong tu co gian theo thoi luong muc tieu nua
        return self.project_render(pid, m)

    def project_select(self, pid, index, version):
        m = self.project_load(pid)
        seg = m["segments"][index]
        if not 0 <= version < len(seg["versions"]):
            raise ValueError("Phiên bản không hợp lệ")
        seg["active"] = version
        return self.project_render(pid, m)

    def project_export(self, pid, fmt):
        m = self.project_load(pid)
        cur = self.store.resolve(m["final"])
        if cur.lower().endswith("." + fmt):
            return cur
        wav, sr = audio_io.read_audio(cur)
        out = audio_io.write_audio(os.path.join(self._pdir(pid), "ban_hoan_chinh_xuat." + fmt), wav, sr, fmt)
        return out

    def project_save_voice(self, pid, name, overwrite=False):
        m = self.project_load(pid)
        name = clean_name(name)
        if not name:
            raise ValueError("Hãy đặt tên cho giọng")
        if self.store.voice_exists(name) and not overwrite:
            raise ValueError(f"Đã có giọng tên '{name}'. Hãy đặt tên khác.")
        d = self._pdir(pid)
        vp = self.store.vpath(name)
        os.makedirs(vp, exist_ok=True)
        shutil.copyfile(os.path.join(d, "prompt.pt"), os.path.join(vp, "prompt.pt"))
        first = next((s for s in m["segments"] if s.get("versions")), None)
        if first:
            src = self.store.resolve(first["versions"][first.get("active", 0)]["file"])
            shutil.copyfile(src, os.path.join(vp, "preview.wav"))
            shutil.copyfile(src, os.path.join(vp, "ref.wav"))
        info = self.engine.prompt_info(self._project_prompt(pid))
        self.store.set_voice_meta(name, {"name": name, "source": "auto", "language": m.get("language", ""),
                                         "ref_text": info.get("ref_text", ""), "ref_sec": info.get("ref_sec"),
                                         "created": now_iso()})
        self.forget_prompt(name)
        return name


def split_sentences(text, max_len=220, min_len=12):
    """Chia van ban thanh cac cau de tao & sua tung cau. Moi dong / doan van la mot doan lon."""
    text = text.replace("\r\n", "\n")
    paras = [p.strip() for p in text.split("\n") if p.strip()]
    out = []
    for pi, p in enumerate(paras):
        sents = [x.strip() for x in re.split(r"(?<=[.!?…;])\s+", p) if x.strip()]
        merged = []
        for x in sents:
            if merged and len(merged[-1]) < min_len:
                merged[-1] += " " + x
            else:
                merged.append(x)
        if len(merged) > 1 and len(merged[-1]) < min_len:
            last = merged.pop()
            merged[-1] += " " + last
        final = []
        for x in merged:
            while len(x) > max_len:
                window = x[:max_len]
                cut = max((window.rfind(c) for c in (",", ":", " –", " -")), default=-1)
                if cut < max_len * 0.35:
                    cut = window.rfind(" ")
                if cut <= 0:
                    cut = max_len
                final.append(x[:cut + 1].strip())
                x = x[cut + 1:].strip()
            if x:
                final.append(x)
        for k, x in enumerate(final):
            out.append({"text": x, "gap": "para" if k == len(final) - 1 and pi < len(paras) - 1 else "sent"})
    return out


def _srt_time(t):
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


# ---------------------------------------------------------------------------
# Doc file noi dung cho hang loat
# ---------------------------------------------------------------------------
def parse_content_file(filename, data, mode="line"):
    ext = os.path.splitext(filename.lower())[1]
    rows = []
    if ext in (".xlsx", ".xlsm"):
        return rows_from_table(read_xlsx(data))
    if ext == ".docx":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            xml = z.read("word/document.xml").decode("utf-8")
        paras = []
        for p in re.findall(r"<w:p[ >].*?</w:p>", xml, flags=re.S):
            p = re.sub(r"<w:tab/>", "\t", p)
            p = re.sub(r"<w:br/>", "\n", p)
            txt = "".join(re.findall(r"<w:t[^>]*>(.*?)</w:t>", p, flags=re.S))
            txt = (txt.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
                   .replace("&quot;", '"').replace("&apos;", "'"))
            paras.append(txt.strip())
        text = "\n".join(paras)
        rows = [{"text": t} for t in split_text(text, mode)]
    else:
        for enc in ("utf-8-sig", "utf-16", "cp1258", "latin-1"):
            try:
                text = data.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        if ext == ".srt":
            blocks = re.split(r"\n\s*\n", text.replace("\r\n", "\n"))
            for b in blocks:
                lines = [ln for ln in b.strip().split("\n") if ln.strip()]
                lines = [ln for ln in lines if not re.fullmatch(r"\d+", ln.strip()) and "-->" not in ln]
                if lines:
                    rows.append({"text": " ".join(lines)})
        elif ext in (".csv", ".tsv"):
            import csv
            delim = "\t" if ext == ".tsv" or text.count("\t") > text.count(",") else ","
            if ext == ".csv" and text.count(";") > text.count(","):
                delim = ";"
            rows = rows_from_table(list(csv.reader(io.StringIO(text), delimiter=delim)))
        else:
            rows = [{"text": t} for t in split_text(text, mode)]
    return rows


def read_xlsx(data):
    """Doc trang tinh dau tien cua file Excel (.xlsx) -> list cac dong (list chuoi). Khong can thu vien ngoai."""
    import xml.etree.ElementTree as ET
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall("m:si", ns):
                shared.append("".join(t.text or "" for t in si.iter("{%s}t" % ns["m"])))
        sheets = sorted(n for n in z.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n))
        if not sheets:
            return []
        first = "xl/worksheets/sheet1.xml" if "xl/worksheets/sheet1.xml" in sheets else sheets[0]
        root = ET.fromstring(z.read(first))
    table = []
    for row in root.iter("{%s}row" % ns["m"]):
        cells = {}
        for c in row.findall("m:c", ns):
            ref = c.get("r", "")
            col = 0
            for ch in re.match(r"[A-Z]*", ref).group(0):
                col = col * 26 + (ord(ch) - 64)
            col = max(0, col - 1)
            t = c.get("t")
            v = c.find("m:v", ns)
            if t == "s" and v is not None:
                val = shared[int(v.text)] if v.text and int(v.text) < len(shared) else ""
            elif t == "inlineStr":
                val = "".join(x.text or "" for x in c.iter("{%s}t" % ns["m"]))
            else:
                val = v.text if v is not None and v.text else ""
                if re.fullmatch(r"-?\d+\.0", val or ""):
                    val = val[:-2]
            cells[col] = val
        if cells:
            table.append([cells.get(i, "") for i in range(max(cells) + 1)])
    return table


def rows_from_table(reader):
    """Bang (CSV/Excel) -> danh sach doan. Nhan dien cot theo tieu de: noi dung, giong, ten file, nhan vat, toc do."""
    rows = []
    reader = [r for r in reader if any((c or "").strip() for c in r)]
    if not reader:
        return rows
    head = [(h or "").strip().lower() for h in reader[0]]
    keys = {"text": None, "voice": None, "name": None, "speaker": None, "speed": None}
    for idx, h in enumerate(head):
        if h in ("text", "nội dung", "noi dung", "content", "nội dung cần đọc", "lời thoại", "thoại", "kịch bản", "lời đọc"):
            keys["text"] = idx
        elif h in ("voice", "giọng", "giong", "giọng đọc"):
            keys["voice"] = idx
        elif h in ("name", "tên file", "ten file", "file", "tên"):
            keys["name"] = idx
        elif h in ("speaker", "nhân vật", "nhan vat", "người nói"):
            keys["speaker"] = idx
        elif h in ("speed", "tốc độ", "toc do"):
            keys["speed"] = idx
    body = reader[1:] if keys["text"] is not None else reader
    if keys["text"] is None:
        keys["text"] = 0 if len(head) == 1 else (1 if len(head) >= 2 else 0)
        if len(head) >= 2:
            keys["name"] = 0
        if len(head) >= 3:
            keys["voice"] = 2
    for r in body:
        def g(k):
            i = keys[k]
            return str(r[i]).strip() if i is not None and i < len(r) and r[i] is not None else ""
        if g("text"):
            row = {"text": g("text"), "voice": g("voice"), "name": g("name"), "speaker": g("speaker")}
            try:
                if g("speed"):
                    row["speed"] = max(0.5, min(2.0, float(g("speed").replace(",", "."))))
            except ValueError:
                pass
            rows.append(row)
    return rows


def split_text(text, mode="line"):
    text = text.replace("\r\n", "\n")
    if mode == "paragraph":
        parts = re.split(r"\n\s*\n", text)
        return [re.sub(r"\s*\n\s*", " ", p).strip() for p in parts if p.strip()]
    return [ln.strip() for ln in text.split("\n") if ln.strip()]


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------
def build_app(studio, web_dir):
    store, engine, worker = studio.store, studio.engine, studio.worker
    side_worker = studio.side_worker

    def ok(data=None, **kw):
        d = {"ok": True}
        if data:
            d.update(data)
        d.update(kw)
        return JSONResponse(d)

    def err(msg, code=400):
        return JSONResponse({"ok": False, "error": msg}, status_code=code)

    async def body(request):
        try:
            return await request.json()
        except Exception:  # noqa: BLE001
            return {}

    def guard(fn):
        async def wrapper(request):
            try:
                return await fn(request)
            except Exception as e:  # noqa: BLE001
                log.error("API %s failed: %s\n%s", request.url.path, e, traceback.format_exc())
                return err(friendly_error(e), 400)
        return wrapper

    def job_resp(job):
        return ok(job=job.to_dict())

    async def index(request):
        r = FileResponse(os.path.join(web_dir, "index.html"))
        r.headers["Cache-Control"] = "no-store"
        return r

    async def ping(request):
        return JSONResponse({"app": APP_ID, "version": APP_VERSION})

    async def status(request):
        cur = worker.current
        return JSONResponse({
            "ready": engine.ready, "status": engine.status, "error": engine.error, "device": engine.device_label,
            "pending": worker.pending(), "current": cur.to_dict() if cur else None,
            "cached_voices": [k for k in studio.prompts.keys() if not k.startswith("#")], "version": APP_VERSION,
            "update_ready": _code_stamp() > START_STAMP + 1,
            "shutdown_in": max(0, int(studio.shutdown_at - time.time())) if studio.shutdown_at and studio.shutdown_at > time.time() else None,
            "idle_event": studio.idle_event, "after_done": store.settings().get("after_done", "none"),
            "voices": len([d for d in os.listdir(store.voice_dir) if not d.startswith(".")]),
        })

    async def meta(request):
        return JSONResponse({"languages": LANGUAGES, "version": APP_VERSION, "data_dir": store.data_dir,
                             "platform": "mac" if sys.platform == "darwin" else ("win" if sys.platform.startswith("win") else "linux"),
                             "settings": store.settings(), "dictionary": store.dictionary(),
                             "drama_ready": studio.orbiq.installed()})

    async def settings_get(request):
        return JSONResponse(store.settings())

    async def settings_set(request):
        return ok(settings=store.save_settings(await body(request)))

    async def dict_get(request):
        return JSONResponse(store.dictionary())

    async def dict_set(request):
        return ok(dictionary=store.save_dictionary((await body(request)).get("entries")))

    async def normalize(request):
        b = await body(request)
        st = store.settings()
        lang = b.get("language", st["language"])
        t = vi_text.prepare_text(b.get("text", ""), st, store.dictionary(), bool(b.get("normalize", True)), lang or "vi")
        return ok(text=t, estimate=studio.estimate(len(t), b.get("quality") or st["quality"]))

    # --- giong ---
    async def voices(request):
        want = request.query_params.get("pending") in ("1", "true")
        return JSONResponse([v for v in store.voices() if v["pending"] == want])

    async def voice_approve(request):
        name = request.path_params["name"]
        new = clean_name((await body(request)).get("new_name", "") or name)
        if not store.voice_exists(name):
            return err("Không tìm thấy giọng")
        if not new:
            return err("Tên mới không hợp lệ")
        with engine.lock:
            if new != name:
                if os.path.exists(store.vpath(new)) and new.lower() != name.lower():
                    return err(f"Thư viện đã có giọng tên '{new}' — hãy đặt tên khác")
                src = store.vpath(name)
                tmp = src + ".doiten"
                os.rename(src, tmp)
                os.rename(tmp, store.vpath(new))
                studio.forget_prompt(name)
            m = store.voice_meta(new)
            m.pop("pending", None)
            m.pop("batch_file", None)
            m["name"] = new
            m["created"] = now_iso()
            store.set_voice_meta(new, m)
        return ok(name=new)

    async def clone_batch(request):
        """Them 1 giong vao hang doi training. File luu tam ra dia, chi giai ma khi den luot (do ton RAM)."""
        form = await request.form()
        up = form.get("audio")
        if up is None:
            return err("Chưa có file giọng")
        data = await up.read()
        if len(data) < 1000:
            return err("File giọng trống hoặc hỏng")
        f = {k: v for k, v in form.items() if isinstance(v, str)}
        f["pending"] = "1"
        f["batch_file"] = getattr(up, "filename", "") or ""
        qdir = os.path.join(store.voice_dir, ".hangdoi")
        os.makedirs(qdir, exist_ok=True)
        path = os.path.join(qdir, uuid.uuid4().hex + os.path.splitext(f["batch_file"])[1].lower())
        with open(path, "wb") as fh:
            fh.write(data)
        del data
        pro = f.get("mode") == "pro"

        def run(j):
            try:
                with open(path, "rb") as fh:
                    wav, sr = audio_io.read_audio(fh.read())
                if pro and len(wav) / sr >= 20:
                    return studio.clone_pro(j, wav, sr, f)
                return studio.clone(j, wav, sr, f)
            finally:
                try:
                    os.remove(path)
                except OSError:
                    pass
        title = f"Training giọng {f.get('name', '')}" + (" (chuyên sâu)" if pro else "")
        return job_resp(worker.submit("clone", title, run))

    async def voice_audio(request):
        name, kind = request.path_params["name"], request.path_params["kind"]
        f = {"preview": "preview.wav", "ref": "ref.wav", "raw": "preview_goc.wav"}.get(kind)
        if not f:
            return err("Không có", 404)
        p = store.vpath(name, f)
        if kind == "raw" and not os.path.isfile(p):
            p = store.vpath(name, "preview.wav")
        if not os.path.isfile(p):
            p = store.vpath(name, "ref.wav" if kind == "preview" else "preview.wav")
        if not os.path.isfile(p):
            return err("Không có file âm thanh", 404)
        return FileResponse(p, media_type="audio/wav")

    async def voice_eq(request):
        name = request.path_params["name"]
        b = await body(request)
        try:
            target = await run_in_threadpool(studio.save_voice_eq, name, b.get("eq"), b.get("save_as"),
                                             bool(b.get("overwrite")))
        except ValueError as e:
            return err(str(e))
        return ok(name=target, eq=store.voice_meta(target).get("eq"))

    async def voice_rename(request):
        old = request.path_params["name"]
        new = clean_name((await body(request)).get("new_name", ""))
        if not new:
            return err("Tên mới không hợp lệ")
        if new == old:
            return ok(name=new)
        if not store.voice_exists(old):
            return err("Không tìm thấy giọng")
        if os.path.exists(store.vpath(new)) and new.lower() != old.lower():
            return err(f"Đã có giọng tên '{new}'")
        with engine.lock:
            src = store.vpath(old)
            if new.lower() == old.lower():
                tmp = src + ".doiten"
                os.rename(src, tmp)
                os.rename(tmp, store.vpath(new))
            else:
                os.rename(src, store.vpath(new))
            m = store.voice_meta(new)
            m["name"] = new
            store.set_voice_meta(new, m)
            studio.forget_prompt(old)
        return ok(name=new)

    async def voice_update(request):
        name = request.path_params["name"]
        b = await body(request)
        m = store.voice_meta(name)
        for k in ("note", "favorite", "language"):
            if k in b:
                m[k] = b[k]
        if "ref_text" in b:
            try:
                await run_in_threadpool(studio.set_ref_text, name, b["ref_text"])
            except ValueError as e:
                return err(str(e))
            m = store.voice_meta(name)
            for k in ("note", "favorite", "language"):
                if k in b:
                    m[k] = b[k]
        store.set_voice_meta(name, m)
        return ok()

    async def voice_delete(request):
        name = request.path_params["name"]
        src = store.vpath(name)
        if not os.path.isdir(src):
            return err("Không tìm thấy giọng")
        trash = os.path.join(store.voice_dir, ".da_xoa")
        os.makedirs(trash, exist_ok=True)
        dst = os.path.join(trash, f"{clean_name(name)}_{dt.datetime.now():%Y%m%d%H%M%S}")
        shutil.move(src, dst)
        studio.forget_prompt(name)
        return ok()

    async def voice_export(request):
        name = request.path_params["name"]
        try:
            r = await run_in_threadpool(studio.export_voices, [name])
        except ValueError as e:
            return err(str(e), 404)
        if request.query_params.get("save"):          # luu vao thu muc "Xuat giong" (de chep sang may khac)
            return JSONResponse(r)
        return FileResponse(store.resolve(r["file"]), media_type="application/zip", filename=os.path.basename(r["file"]))

    async def voice_export_all(request):
        b = await body(request)
        names = b.get("names") or [v["name"] for v in store.voices() if not v.get("pending")]
        try:
            return JSONResponse(await run_in_threadpool(studio.export_voices, names))
        except ValueError as e:
            return err(str(e))

    async def voice_import(request):
        form = await request.form()
        ups = form.getlist("file") if hasattr(form, "getlist") else [form.get("file")]
        ups = [u for u in ups if u is not None and not isinstance(u, str)]
        if not ups:
            return err("Chưa chọn file")
        imported, skipped, errors = [], [], []
        for up in ups:
            data = await up.read()
            try:
                r = await run_in_threadpool(studio.import_voices, data, up.filename or "Giong")
                imported += r["imported"]
                skipped += r["skipped"]
            except ValueError as e:
                errors.append(f"{up.filename}: {e}")
        if not imported and not skipped:
            return err("; ".join(errors) or "File không chứa giọng BAMBOO Voice hợp lệ (.omnivoice.zip)")
        return ok(imported=imported, skipped=skipped, errors=errors)

    async def voice_optimize(request):
        name = request.path_params["name"]
        return job_resp(worker.submit("optimize", f"Tối ưu giọng {name}", lambda j: studio.optimize_voice(j, name)))

    async def voice_from_audio(request):
        b = await body(request)
        return job_resp(worker.submit("save_voice", f"Lưu giọng {b.get('name', '')}", lambda j: studio.voice_from_audio(j, b)))

    # --- giong mau ---
    async def read_upload(request):
        form = await request.form()
        up = form.get("audio")
        if up is None:
            raise ValueError("Chưa có giọng mẫu")
        data = await up.read()
        if len(data) < 1000:
            raise ValueError("File giọng mẫu trống hoặc hỏng")
        wav, sr = audio_io.read_audio(data)
        fields = {k: v for k, v in form.items() if isinstance(v, str)}
        return wav, sr, fields

    async def transcribe(request):
        wav, sr, f = await read_upload(request)
        lang = f.get("language") or None
        if f.get("full") in ("1", "true") and len(wav) / sr > 60:
            return job_resp(worker.submit("asr", "Nhận dạng lời cả bản ghi",
                                          lambda j: {"text": studio.transcribe_long(j, wav, sr, lang)}))
        return job_resp(worker.submit("asr", "Nhận dạng lời giọng mẫu",
                                      lambda j: {"text": engine.transcribe(wav[: int(sr * 60)], sr, lang)}))

    async def clone(request):
        wav, sr, f = await read_upload(request)
        return job_resp(worker.submit("clone", f"Nhân bản giọng {f.get('name', '')}",
                                      lambda j: studio.clone(j, wav, sr, f)))

    async def tts(request):
        b = await body(request)
        if not (b.get("text") or "").strip():
            return err("Hãy nhập nội dung cần đọc")
        title = (b.get("text") or "")[:50]
        return job_resp(worker.submit("tts", title, lambda j: studio.tts(j, b)))

    async def design(request):
        b = await body(request)
        return job_resp(worker.submit("design", "Thiết kế giọng", lambda j: studio.design(j, b)))

    async def emotion_status(request):
        return JSONResponse(await run_in_threadpool(studio.emotion_status))

    async def emotion_install(request):
        studio.emotion_install()
        return ok()

    async def emotion_cancel(request):
        studio.orbiq.cancel_download()
        return ok()

    async def emotion_uninstall(request):
        if worker.current is not None and worker.current.kind == "emotion":
            return err("Đang tạo giọng cảm xúc, hãy chờ xong rồi gỡ")
        await run_in_threadpool(studio.gpu_use, "omni")
        await run_in_threadpool(studio.orbiq.uninstall)
        return ok()

    async def emotion_release(request):
        if worker.current is None:
            await run_in_threadpool(studio.gpu_use, "omni")
        return ok()

    async def emotion_autotag(request):
        b = await body(request)
        if not orbiq.strip_tags(b.get("text") or ""):
            return err("Hãy nhập nội dung trước")
        text, stats = orbiq.auto_tag(b.get("text") or "", b.get("style") or "ban_hang", bool(b.get("extras", True)),
                                     studio.emotion_rules())
        return JSONResponse({"text": text, "stats": stats})

    async def emotion_autotag_batch(request):
        """Gan cam xuc cho nhieu doan 1 lan (Tao hang loat: moi giong 1 the loai rieng)."""
        b = await body(request)
        rules = studio.emotion_rules()
        out = []
        for it in (b.get("items") or [])[:2000]:
            t = it.get("text") or ""
            if not orbiq.strip_tags(t).strip() or not it.get("style"):
                out.append({"text": t, "stats": None})
                continue
            text, stats = orbiq.auto_tag(t, it["style"], bool(it.get("extras", True)), rules)
            out.append({"text": text, "stats": stats})
        return JSONResponse({"items": out})

    async def editor_import(request):
        form = await request.form()
        up = form.get("file")
        if up is None:
            return err("Chưa có file")
        name = getattr(up, "filename", "") or "am_thanh.wav"
        os.makedirs(store.tmp_dir, exist_ok=True)
        path = os.path.join(store.tmp_dir, "sua_" + uuid.uuid4().hex + os.path.splitext(name)[1].lower())
        size = 0
        with open(path, "wb") as fh:
            while True:
                chunk = await up.read(1 << 22)
                if not chunk:
                    break
                fh.write(chunk)
                size += len(chunk)
        try:
            if size < 1000:
                return err("File trống hoặc hỏng")
            src = await run_in_threadpool(studio.editor_import, path, os.path.splitext(name)[0])
            return JSONResponse({"source": src})
        except ValueError as e:
            return err(str(e))
        finally:
            try:
                os.remove(path)
            except OSError:
                pass

    async def editor_vad(request):
        b = await body(request)
        try:
            return JSONResponse(await run_in_threadpool(studio.edit.speech, str(b.get("src") or "")))
        except ValueError as e:
            return err(str(e))

    async def editor_export(request):
        b = await body(request)
        try:
            return JSONResponse(await run_in_threadpool(studio.editor_export, b.get("edl") or [], b))
        except ValueError as e:
            return err(str(e))

    async def editor_words(request):
        b = await body(request)
        sid = str(b.get("src") or "")
        cp = studio.edit.path(sid, ".words.json")
        c = read_json(cp, None)
        if c and c.get("words") is not None:
            return JSONResponse({"result": c})
        return job_resp(worker.submit("asr", "Chép lời (Sửa âm thanh)", lambda j: studio.editor_words(j, sid)))

    async def editor_best(request):
        b = await body(request)
        if not b.get("edl"):
            return err("Chưa có đoạn âm thanh nào")
        return job_resp(side_worker.submit("analyze", "Tìm đoạn giọng tốt nhất", lambda j: studio.editor_best(j, b["edl"], b)))

    async def editor_speakers(request):
        b = await body(request)
        if not b.get("edl"):
            return err("Chưa có đoạn âm thanh nào")
        return job_resp(side_worker.submit("analyze", "Tách theo người nói", lambda j: studio.editor_speakers(j, b["edl"], b)))

    async def editor_separate(request):
        b = await body(request)
        if not b.get("edl"):
            return err("Chưa có đoạn âm thanh nào")
        return job_resp(worker.submit("denoise_gpu", "Tách giọng khỏi nhạc nền", lambda j: studio.editor_separate(j, b["edl"], b)))

    async def editor_denoise(request):
        b = await body(request)
        if not b.get("edl"):
            return err("Chưa có đoạn âm thanh nào")
        gpu = b.get("model") == "moss" or str(b.get("restore", "0")).lower() in ("1", "true")
        q = worker if gpu else side_worker
        return job_resp(q.submit("denoise_gpu" if gpu else "denoise", "Lọc tạp âm (Sửa âm thanh)",
                                 lambda j: studio.editor_denoise(j, b["edl"], b)))

    async def emotion_rules_get(request):
        return JSONResponse({"rules": studio.emotion_rules(), "defaults": orbiq.default_rules(),
                             "styles": orbiq.STYLE_NAMES})

    async def emotion_rules_set(request):
        b = await body(request)
        if b.get("reset"):
            try:
                os.remove(studio.rules_file)
            except OSError:
                pass
            r = studio.emotion_rules()
            orbiq.apply_custom_directions(r)
            return ok(rules=r)
        return ok(rules=studio.save_emotion_rules(b.get("rules")))

    async def emotion_tts(request):
        b = await body(request)
        if not orbiq.strip_tags(b.get("text") or ""):
            return err("Hãy nhập nội dung cần đọc")
        title = "Giọng cảm xúc: " + orbiq.strip_tags(b.get("text") or "")[:40]
        return job_resp(worker.submit("emotion", title, lambda j: studio.emotion_tts(j, b)))

    async def emotion_subs(request):
        b = await body(request)
        rel = b.get("file") or ""
        if not rel or not os.path.isfile(store.resolve(rel)):
            return err("Không tìm thấy file", 404)
        return job_resp(worker.submit("subs", "Tạo phụ đề: " + os.path.basename(rel)[:40],
                                      lambda j: studio.emotion_subs(j, rel)))

    async def emotion_srt(request):
        q = request.query_params
        rel = q.get("file") or ""
        if not rel or not os.path.isfile(store.resolve(rel)):
            return err("Không tìm thấy file", 404)
        mode = q.get("mode") if q.get("mode") in ("line1", "line2", "line3") else "line1"
        try:
            n = int(q.get("n") or 7)
        except ValueError:
            n = 7
        txt = await run_in_threadpool(studio.emotion_srt, rel, mode, n)
        if txt is None:
            return JSONResponse({"error": "File này chưa có mốc phụ đề", "code": "no_words"}, status_code=404)
        name = os.path.splitext(os.path.basename(rel))[0] + ".srt"
        return Response("\ufeff" + txt, media_type=subtitles.MIME["srt"],
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    async def denoise_status(request):
        return JSONResponse(await run_in_threadpool(studio.denoise_status))

    async def denoise_restore(request):
        b = await body(request)
        rel = b.get("file") or ""
        return job_resp(worker.submit("denoise_gpu", "Phục hồi giọng (Sidon)", lambda j: studio.denoise_restore(j, rel)))

    async def denoise_list(request):
        return JSONResponse(await run_in_threadpool(studio.denoise_list))

    async def denoise_delete(request):
        b = await body(request)
        files = b.get("files") or ([b["file"]] if b.get("file") else [])
        n = 0
        for f in files:
            n += await run_in_threadpool(studio.denoise_delete, f)
        return ok(deleted=n)

    async def denoise_run(request):
        """Loc on 1 file (am thanh/video). File luu tam ra dia, chay o hang doi phu (CPU) - song song voi tao giong."""
        form = await request.form()
        up = form.get("file")
        if up is None:
            return err("Chưa có file")
        name = getattr(up, "filename", "") or "am_thanh.wav"
        tdir = store.tmp_dir
        os.makedirs(tdir, exist_ok=True)
        path = os.path.join(tdir, "locon_" + uuid.uuid4().hex + os.path.splitext(name)[1].lower())
        size = 0
        with open(path, "wb") as fh:
            while True:
                chunk = await up.read(1 << 22)
                if not chunk:
                    break
                fh.write(chunk)
                size += len(chunk)
        if size < 1000:
            os.remove(path)
            return err("File trống hoặc hỏng")
        opts = {k: v for k, v in form.items() if isinstance(v, str)}
        opts["video"] = opts.get("video", "1") in ("1", "true")

        def run(j):
            try:
                return studio.denoise_file(j, path, name, opts)
            finally:
                try:
                    os.remove(path)
                except OSError:
                    pass
        if opts.get("restore", "0") in ("1", "true") or opts.get("model", "moss") == "moss":
            # Phuc hoi giong chay GPU -> xep vao hang doi chinh (khong tranh GPU voi viec tao giong)
            return job_resp(worker.submit("denoise_gpu", f"Lọc ồn: {name}", run))
        return job_resp(side_worker.submit("denoise", f"Lọc ồn: {name}", run))

    async def batch(request):
        b = await body(request)
        n = len([i for i in b.get("items") or [] if (i.get("text") or "").strip()])
        if not n:
            return err("Chưa có nội dung nào để chạy")
        # Luu dot nay ra dia ngay khi xep hang -> tat may / mat dien van chay tiep duoc
        pend = studio.pending_save(b)

        def run(j):
            studio.pending_drop(pend)
            return studio.batch(j, b)
        ttl = ((b.get("options") or {}).get("title") or "").strip()
        job = worker.submit("batch", f"{ttl} · {n} đoạn" if ttl else f"Hàng loạt {n} đoạn", run)
        job.pending_file = pend
        return job_resp(job)

    async def batch_unfinished(request):
        return JSONResponse(studio.unfinished_batches())

    async def batch_recent(request):
        """Cac dot hang loat da chay (moi nhat truoc) -> mo lai ket qua vao 1 the o trang Tao hang loat."""
        def scan():
            out = []
            try:
                names = sorted((f for f in os.listdir(store.out_dir) if f.startswith("HangLoat_")), reverse=True)
            except OSError:
                return out
            for f in names[:40]:
                m = read_json(os.path.join(store.out_dir, f, "batch.json"))
                if not m:
                    continue
                its = m.get("items") or []
                out.append({"folder": f, "title": m.get("title") or f, "time": m.get("time"), "count": len(its),
                            "ok": sum(1 for x in its if x.get("status") == "done" and x.get("file")),
                            "state": m.get("state") or "done", "voices": sorted({x.get("voice") or "" for x in its} - {""})})
            return out
        return JSONResponse(await run_in_threadpool(scan))

    async def batch_info(request):
        bid = os.path.basename(request.path_params["id"])
        m = read_json(os.path.join(store.out_dir, bid, "batch.json"))
        if not m:
            return err("Không tìm thấy đợt này", 404)
        m["folder"] = bid
        m.pop("req", None)
        return JSONResponse(m)

    async def batch_resume(request):
        b = await body(request)
        if b.get("pending"):
            req = read_json(os.path.join(studio.pending_dir, os.path.basename(b["pending"])))
            if not req:
                return err("Không tìm thấy đợt cần chạy tiếp")
            pend = b["pending"]

            def run(j):
                studio.pending_drop(pend)
                return studio.batch(j, req)
            n = len(req.get("items") or [])
            job = worker.submit("batch", f"Hàng loạt {n} đoạn (chạy tiếp)", run)
            job.pending_file = pend
            return job_resp(job)
        folder = os.path.basename(b.get("folder") or "")
        meta = read_json(os.path.join(store.out_dir, folder, "batch.json"))
        if not meta or not meta.get("req"):
            return err("Không tìm thấy đợt cần chạy tiếp")
        req = meta["req"]
        return job_resp(worker.submit("batch", f"Chạy tiếp: {meta.get('title', '')}", lambda j: studio.batch(j, req, resume=folder)))

    async def batch_dismiss(request):
        b = await body(request)
        if b.get("pending"):
            studio.pending_drop(b["pending"])
        else:
            studio.batch_dismiss(b.get("folder") or "")
        return ok()

    async def project_create(request):
        b = await body(request)
        if not (b.get("text") or "").strip():
            return err("Hãy nhập nội dung cần đọc")
        nv = int(b.get("variants") or 1)
        if nv > 1:
            return job_resp(worker.submit("tts", f"{min(nv, 4)} phiên bản: " + (b.get("text") or "")[:40],
                                          lambda j: studio.project_variants(j, b, nv)))
        return job_resp(worker.submit("tts", (b.get("text") or "")[:50], lambda j: studio.project_create(j, b)))

    async def project_get(request):
        return JSONResponse(studio.project_load(request.path_params["id"]))

    async def project_regen(request):
        pid = request.path_params["id"]
        b = await body(request)
        idx = int(b.get("index", 0))
        studio.project_load(pid)
        tempo = b.get("tempo") if b.get("tempo") in ("faster", "slower") else None
        job = worker.submit("regen", f"Tạo lại câu {idx + 1}" + (" (nhanh hơn)" if tempo == "faster" else " (chậm hơn)" if tempo == "slower" else ""),
                            lambda j: studio.project_regen(j, pid, idx, b.get("text"), tempo))
        job.meta = {"project": pid, "index": idx}
        return job_resp(job)

    async def project_select(request):
        pid = request.path_params["id"]
        b = await body(request)
        m = await run_in_threadpool(studio.project_select, pid, int(b["index"]), int(b["version"]))
        return ok(project=m)

    def _regen_busy(pid):
        return any(j.kind == "regen" and (j.meta or {}).get("project") == pid and j.status in ("queued", "running")
                   for j in list(worker.jobs.values()))

    async def project_delete_seg(request):
        pid = request.path_params["id"]
        b = await body(request)
        if _regen_busy(pid):
            return err("Đang có câu được tạo lại trong đoạn này — chờ xong rồi hãy xóa câu")
        m = await run_in_threadpool(studio.project_delete_seg, pid, int(b["index"]))
        return ok(project=m)

    async def project_pause(request):
        pid = request.path_params["id"]
        b = await body(request)
        m = await run_in_threadpool(studio.project_set_pause, pid, b.get("pause_ms", 250))
        return ok(project=m)

    async def project_export(request):
        pid = request.path_params["id"]
        fmt = request.query_params.get("fmt", "wav")
        if fmt not in ("wav", "mp3"):
            fmt = "wav"
        path = await run_in_threadpool(studio.project_export, pid, fmt)
        m = studio.project_load(pid)
        nice = f"{slugify(m.get('text', ''), 40)}{os.path.splitext(path)[1]}"
        return FileResponse(path, filename=nice, media_type="application/octet-stream")

    async def project_save_voice(request):
        b = await body(request)
        name = await run_in_threadpool(studio.project_save_voice, request.path_params["id"], b.get("name", ""), bool(b.get("overwrite")))
        return ok(name=name)

    async def batch_regen(request):
        fid = request.path_params["id"]
        b = await body(request)
        idx = int(b.get("index", 0))
        return job_resp(worker.submit("regen", f"Tạo lại đoạn {idx + 1}",
                                      lambda j: studio.batch_regen(j, fid, idx, b.get("text"), b.get("voice"),
                                                                   b.get("speed"), b.get("name"))))

    async def storage_get(request):
        return JSONResponse(await run_in_threadpool(studio.storage_info))

    async def storage_clean(request):
        b = await body(request)
        freed = await run_in_threadpool(studio.storage_clean, b.get("what") or [])
        n = 0
        if b.get("older_than_days"):
            n = await run_in_threadpool(studio.delete_old_outputs, int(b["older_than_days"]))
        return ok(freed=freed, deleted=n)

    def _slim_info():
        gs = slim.groups(store.data_dir, _omni_model_dir(studio))
        st = slim.read_state(store.data_dir)
        return {"groups": [{k: g[k] for k in ("key", "label", "desc", "size")} | {"count": len(g["paths"])} for g in gs],
                "total": sum(g["size"] for g in gs), "freed_total": st.get("freed_total", 0), "last_run": st.get("last_run")}

    async def storage_slim_info(request):
        return JSONResponse(await run_in_threadpool(_slim_info))

    async def storage_slim(request):
        res = await run_in_threadpool(slim.run, store.data_dir, None, None, False)
        info = await run_in_threadpool(_slim_info)
        return ok(freed=sum(res.values()), detail=res, info=info)

    async def storage_move(request):
        b = await body(request)
        return job_resp(worker.submit("move", "Chuyển thư mục kết quả",
                                      lambda j: studio.move_outputs(j, b.get("path", ""), bool(b.get("move_old", True)))))

    async def restart(request):
        restart_process(studio)
        return ok()

    upd = getattr(studio, "updater", None)

    async def update_status(request):
        if not upd:
            return err("Không có bộ cập nhật")
        return JSONResponse(upd.status())

    async def update_check(request):
        if not upd:
            return err("Không có bộ cập nhật")
        return JSONResponse(await run_in_threadpool(upd.check))

    async def update_apply(request):
        if not upd:
            return err("Không có bộ cập nhật")
        if not upd.apply_async():
            return err("Đang cập nhật rồi")
        return ok()

    async def update_skip(request):
        b = await body(request)
        upd.skip(str(b.get("version") or ""))
        return JSONResponse(upd.status())

    async def update_rollback(request):
        try:
            v = await run_in_threadpool(upd.rollback)
        except RuntimeError as e:
            return err(str(e))
        return ok(version=v)

    async def clone_pro(request):
        wav, sr, f = await read_upload(request)
        return job_resp(worker.submit("clone", f"Nhân bản chuyên sâu {f.get('name', '')}",
                                      lambda j: studio.clone_pro(j, wav, sr, f)))

    async def voice_score(request):
        name = request.path_params["name"]
        return job_resp(worker.submit("score", f"Chấm điểm giọng {name}", lambda j: studio.score_voice(j, name)))

    async def project_srt(request):
        m = studio.project_load(request.path_params["id"])
        fmt = request.query_params.get("fmt") or store.settings().get("sub_format", "srt")
        fmt = fmt if fmt in subtitles.MIME else "srt"
        q = request.query_params
        cues = await run_in_threadpool(studio.project_cues, m, 0.0, "", q.get("mode"), q.get("n"))
        name = slugify(expressive.strip_tags(m.get("text", "")), 40) + "." + fmt
        return Response("\ufeff" + subtitles.render(cues, fmt), media_type=subtitles.MIME[fmt],
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    async def project_opts(request):
        pid = request.path_params["id"]
        m = await run_in_threadpool(studio.project_set_opts, pid, await body(request))
        return ok(project=m)

    async def music_list(request):
        return JSONResponse(studio.music_list())

    async def music_upload(request):
        form = await request.form()
        up = form.get("file")
        if up is None:
            return err("Chưa chọn file nhạc")
        data = await up.read()
        name = safe_filename(os.path.splitext(up.filename or "nhac")[0]) + os.path.splitext(up.filename or ".mp3")[1].lower()
        try:
            audio_io.read_audio(data)
        except Exception:  # noqa: BLE001
            return err("Không đọc được file nhạc này — hãy dùng MP3, WAV, FLAC hoặc OGG")
        with open(os.path.join(studio.music_dir, name), "wb") as fh:
            fh.write(data)
        return ok(name=name)

    async def music_delete(request):
        fp = os.path.join(studio.music_dir, os.path.basename(request.path_params["name"]))
        if os.path.isfile(fp):
            os.remove(fp)
        return ok()

    async def music_file(request):
        fp = os.path.join(studio.music_dir, os.path.basename(request.path_params["name"]))
        if not os.path.isfile(fp):
            return err("Không tìm thấy", 404)
        return FileResponse(fp)

    async def dict_suggest(request):
        return JSONResponse(store.dict_suggestions())

    async def dict_ignore(request):
        store.ignore_word((await body(request)).get("word", ""))
        return ok()

    async def jobs_list(request):
        items = list(worker.jobs.values())[-40:]
        out = []
        for j in reversed(items):
            d = j.to_dict()
            d.pop("items", None)
            d["created"] = j.created
            out.append(d)
        return JSONResponse(out)

    async def after_done(request):
        b = await body(request)
        mode = b.get("mode", "none")
        if mode not in ("none", "notify", "shutdown", "sleep"):
            return err("Lựa chọn không hợp lệ")
        st = store.settings()
        st["after_done"] = mode
        write_json(store.settings_file, st)
        if mode in ("shutdown", "sleep") and worker.pending() == 0:
            return ok(warning="Hiện không có việc nào đang chạy — lựa chọn sẽ áp dụng cho lần chạy tiếp theo.")
        return ok()

    async def cancel_shutdown(request):
        studio.cancel_shutdown()
        return ok()

    async def shutdown(request):
        log.info("Tat ung dung theo yeu cau nguoi dung")
        threading.Timer(0.6, lambda: (studio.orbiq.stop(), os._exit(0))).start()
        return ok()

    async def parse_file(request):
        form = await request.form()
        up = form.get("file")
        data = await up.read()
        rows = parse_content_file(up.filename or "a.txt", data, form.get("mode") or "line")
        return ok(items=rows)

    async def split(request):
        b = await body(request)
        return ok(items=[{"text": t} for t in split_text(b.get("text", ""), b.get("mode", "line"))])

    # --- cong viec ---
    async def job_get(request):
        j = worker.jobs.get(request.path_params["id"])
        if not j:
            return err("Không tìm thấy công việc", 404)
        d = j.to_dict()
        if j.status == "queued":
            side = j.kind == "denoise"  # loc on co hang doi rieng
            ahead = [x for x in worker.jobs.values() if x.status in ("queued", "running") and x.created < j.created
                     and (x.kind == "denoise") == side]
            d["message"] = f"Đang chờ {len(ahead)} việc trước…" if ahead else ("Đang chờ model sẵn sàng…" if not engine.ready else "Đang chờ…")
        return JSONResponse(d)

    async def job_move(request):
        j = worker.jobs.get(request.path_params["id"])
        b = await body(request)
        if not j or j.status != "queued" or not j.worker:
            return err("Tác vụ này không còn trong hàng chờ")
        if b.get("to") == "now":
            ok_ = j.worker.prioritize(j.id)
        else:
            ok_ = j.worker.move(j.id, b.get("to"))
        return ok() if ok_ else err("Không đổi được thứ tự")

    async def job_cancel(request):
        j = worker.jobs.get(request.path_params["id"])
        if j:
            j.cancel_flag = True
            if j.status == "queued":
                j.status, j.message = "cancelled", "Đã hủy"
        return ok()

    # --- lich su / file ---
    async def history(request):
        return JSONResponse(store.history(request.query_params.get("q", "")))

    async def history_delete(request):
        b = await body(request)
        for hid in b.get("ids") or []:
            p = store.resolve(os.path.join("outputs", hid))
            if os.path.isdir(p):
                shutil.rmtree(p, ignore_errors=True)
            elif os.path.isfile(p):
                os.remove(p)
                side = os.path.splitext(p)[0] + ".json"
                if os.path.isfile(side):
                    os.remove(side)
        return ok()

    async def history_clear(request):
        # Xoa toan bo lich su (file don, ban doc van ban, lo hang loat). Khong dung toi ket qua Loc on.
        busy = [j for j in worker.jobs.values() if j.status in ("queued", "running") and j.kind != "denoise_gpu"]
        if busy:
            return JSONResponse({"error": "Không xoá được khi đang có việc tạo giọng trong hàng đợi. Hãy chờ xong (hoặc huỷ) rồi xoá lại."}, status_code=409)
        n = 0
        for it in store.history(limit=10 ** 9):
            p = store.resolve(os.path.join("outputs", it["id"]))
            try:
                if os.path.isdir(p):
                    shutil.rmtree(p, ignore_errors=True)
                elif os.path.isfile(p):
                    os.remove(p)
                    side = os.path.splitext(p)[0] + ".json"
                    if os.path.isfile(side):
                        os.remove(side)
                n += 1
            except OSError as e:
                log.warning("Khong xoa duoc %s: %s", p, e)
        log.info("Xoa toan bo lich su: %d muc", n)
        return JSONResponse({"ok": True, "deleted": n})

    async def history_batch(request):
        folder = store.resolve(os.path.join("outputs", request.path_params["id"]))
        m = read_json(os.path.join(folder, "batch.json"))
        if not m:
            return err("Không tìm thấy", 404)
        return JSONResponse(m)

    async def file_get(request):
        p = store.resolve(request.query_params.get("p", ""))
        if not os.path.isfile(p):
            return err("Không tìm thấy file", 404)
        mt = {".wav": "audio/wav", ".mp3": "audio/mpeg", ".srt": "text/plain; charset=utf-8"}.get(os.path.splitext(p)[1].lower())
        if request.query_params.get("dl"):
            return FileResponse(p, media_type=mt or "application/octet-stream", filename=os.path.basename(p))
        return FileResponse(p, media_type=mt)

    async def batch_zip(request):
        folder = store.resolve(os.path.join("outputs", request.path_params["id"]))
        if not os.path.isdir(folder):
            return err("Không tìm thấy", 404)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
            for f in sorted(os.listdir(folder)):
                fp = os.path.join(folder, f)
                if f == "batch.json" or not os.path.isfile(fp):
                    continue
                z.write(fp, f)
        name = os.path.basename(folder) + ".zip"
        return Response(buf.getvalue(), media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    async def open_folder(request):
        b = await body(request)
        what = b.get("what", "outputs")
        target = {"outputs": store.out_dir, "voices": store.voice_dir, "data": store.data_dir}.get(what)
        if target is None:
            target = store.resolve(what)
            if os.path.isfile(target):
                if sys.platform.startswith("win"):
                    subprocess.Popen(["explorer", "/select,", os.path.normpath(target)])
                    return ok()
                if sys.platform == "darwin":
                    subprocess.Popen(["open", "-R", target])
                    return ok()
                target = os.path.dirname(target)
        open_path(target)
        return ok()

    routes = [
        Route("/", index),
        Route("/api/ping", ping),
        Route("/api/status", status),
        Route("/api/meta", meta),
        Route("/api/settings", settings_get, methods=["GET"]),
        Route("/api/settings", guard(settings_set), methods=["POST"]),
        Route("/api/dictionary", dict_get, methods=["GET"]),
        Route("/api/dictionary", guard(dict_set), methods=["POST"]),
        Route("/api/normalize", guard(normalize), methods=["POST"]),
        Route("/api/voices", voices),
        Route("/api/clone-batch", guard(clone_batch), methods=["POST"]),
        Route("/api/voices/{name}/approve", guard(voice_approve), methods=["POST"]),
        Route("/api/voices/import", guard(voice_import), methods=["POST"]),
        Route("/api/voices/export-all", guard(voice_export_all), methods=["POST"]),
        Route("/api/voices/from-audio", guard(voice_from_audio), methods=["POST"]),
        Route("/api/voices/{name}/audio/{kind}", guard(voice_audio)),
        Route("/api/voices/{name}/rename", guard(voice_rename), methods=["POST"]),
        Route("/api/voices/{name}/eq", guard(voice_eq), methods=["POST"]),
        Route("/api/voices/{name}/update", guard(voice_update), methods=["POST"]),
        Route("/api/voices/{name}/optimize", guard(voice_optimize), methods=["POST"]),
        Route("/api/voices/{name}/score", guard(voice_score), methods=["POST"]),
        Route("/api/voices/{name}/export", guard(voice_export)),
        Route("/api/voices/{name}", guard(voice_delete), methods=["DELETE"]),
        Route("/api/transcribe", guard(transcribe), methods=["POST"]),
        Route("/api/clone", guard(clone), methods=["POST"]),
        Route("/api/denoise", guard(denoise_run), methods=["POST"]),
        Route("/api/denoise/status", guard(denoise_status)),
        Route("/api/denoise/list", guard(denoise_list)),
        Route("/api/denoise/delete", guard(denoise_delete), methods=["POST"]),
        Route("/api/denoise/restore", guard(denoise_restore), methods=["POST"]),
        Route("/api/tts", guard(tts), methods=["POST"]),
        Route("/api/design", guard(design), methods=["POST"]),
        Route("/api/batch", guard(batch), methods=["POST"]),
        Route("/api/parse-file", guard(parse_file), methods=["POST"]),
        Route("/api/project", guard(project_create), methods=["POST"]),
        Route("/api/batch/unfinished", guard(batch_unfinished)),
        Route("/api/batch/recent", guard(batch_recent)),
        Route("/api/batch/{id}/info", guard(batch_info)),
        Route("/api/batch/resume", guard(batch_resume), methods=["POST"]),
        Route("/api/batch/dismiss", guard(batch_dismiss), methods=["POST"]),
        Route("/api/project/{id:path}/regen", guard(project_regen), methods=["POST"]),
        Route("/api/project/{id:path}/srt", guard(project_srt)),
        Route("/api/project/{id:path}/select", guard(project_select), methods=["POST"]),
        Route("/api/project/{id:path}/delete-seg", guard(project_delete_seg), methods=["POST"]),
        Route("/api/project/{id:path}/pause", guard(project_pause), methods=["POST"]),
        Route("/api/project/{id:path}/opts", guard(project_opts), methods=["POST"]),
        Route("/api/music", guard(music_list)),
        Route("/api/music", guard(music_upload), methods=["POST"]),
        Route("/api/music/{name}", guard(music_delete), methods=["DELETE"]),
        Route("/api/music/{name}/file", guard(music_file)),
        Route("/api/project/{id:path}/export", guard(project_export)),
        Route("/api/project/{id:path}/save-voice", guard(project_save_voice), methods=["POST"]),
        Route("/api/project/{id:path}", guard(project_get)),
        Route("/api/batch/{id}/regen", guard(batch_regen), methods=["POST"]),
        Route("/api/storage", guard(storage_get)),
        Route("/api/shutdown", guard(shutdown), methods=["POST"]),
        Route("/api/clone-pro", guard(clone_pro), methods=["POST"]),
        Route("/api/dict-suggest", guard(dict_suggest)),
        Route("/api/dict-suggest/ignore", guard(dict_ignore), methods=["POST"]),
        Route("/api/jobs", guard(jobs_list)),
        Route("/api/after-done", guard(after_done), methods=["POST"]),
        Route("/api/cancel-shutdown", guard(cancel_shutdown), methods=["POST"]),
        Route("/api/restart", guard(restart), methods=["POST"]),
        Route("/api/storage/clean", guard(storage_clean), methods=["POST"]),
        Route("/api/update", update_status, methods=["GET"]),
        Route("/api/update/check", guard(update_check), methods=["POST"]),
        Route("/api/update/apply", guard(update_apply), methods=["POST"]),
        Route("/api/update/skip", guard(update_skip), methods=["POST"]),
        Route("/api/update/rollback", guard(update_rollback), methods=["POST"]),
        Route("/api/storage/slim", guard(storage_slim_info), methods=["GET"]),
        Route("/api/storage/slim", guard(storage_slim), methods=["POST"]),
        Route("/api/storage/move", guard(storage_move), methods=["POST"]),
        Route("/api/split", guard(split), methods=["POST"]),
        Route("/api/jobs/{id}", job_get),
        Route("/api/jobs/{id}/cancel", guard(job_cancel), methods=["POST"]),
        Route("/api/jobs/{id}/move", guard(job_move), methods=["POST"]),
        Route("/api/history", history, methods=["GET"]),
        Route("/api/history/delete", guard(history_delete), methods=["POST"]),
        Route("/api/history/clear", guard(history_clear), methods=["POST"]),
        Route("/api/emotion/status", emotion_status),
        Route("/api/emotion/install", guard(emotion_install), methods=["POST"]),
        Route("/api/emotion/cancel", guard(emotion_cancel), methods=["POST"]),
        Route("/api/emotion/uninstall", guard(emotion_uninstall), methods=["POST"]),
        Route("/api/emotion/release", guard(emotion_release), methods=["POST"]),
        Route("/api/emotion/subs", guard(emotion_subs), methods=["POST"]),
        Route("/api/emotion/srt", guard(emotion_srt)),
        Route("/api/emotion/tts", guard(emotion_tts), methods=["POST"]),
        Route("/api/emotion/autotag", guard(emotion_autotag), methods=["POST"]),
        Route("/api/emotion/autotag-batch", guard(emotion_autotag_batch), methods=["POST"]),
        Route("/api/emotion/rules", guard(emotion_rules_get)),
        Route("/api/editor/import", guard(editor_import), methods=["POST"]),
        Route("/api/editor/vad", guard(editor_vad), methods=["POST"]),
        Route("/api/editor/export", guard(editor_export), methods=["POST"]),
        Route("/api/editor/denoise", guard(editor_denoise), methods=["POST"]),
        Route("/api/editor/words", guard(editor_words), methods=["POST"]),
        Route("/api/editor/best", guard(editor_best), methods=["POST"]),
        Route("/api/editor/speakers", guard(editor_speakers), methods=["POST"]),
        Route("/api/editor/separate", guard(editor_separate), methods=["POST"]),
        Route("/api/emotion/rules", guard(emotion_rules_set), methods=["POST"]),
        Route("/api/history/batch/{id}", guard(history_batch)),
        Route("/api/file", guard(file_get)),
        Route("/api/batch/{id}/zip", guard(batch_zip)),
        Route("/api/open", guard(open_folder), methods=["POST"]),
        Mount("/static", app=StaticFiles(directory=web_dir), name="static"),
    ]
    return Starlette(routes=routes)


def open_path(path):
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)  # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception as e:  # noqa: BLE001
        log.warning("open_path failed: %s", e)


def find_app_browser():
    if sys.platform == "darwin":
        for app in ("Google Chrome", "Microsoft Edge", "Brave Browser", "Chromium", "Cốc Cốc", "CocCoc"):
            exe = f"/Applications/{app}.app/Contents/MacOS/{app}"
            if os.path.isfile(exe):
                return exe
            home_exe = os.path.expanduser("~" + exe)
            if os.path.isfile(home_exe):
                return home_exe
        return None
    if not sys.platform.startswith("win"):
        return None
    cands = []
    for env in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        base = os.environ.get(env)
        if base:
            cands.append(os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe"))
            cands.append(os.path.join(base, "Google", "Chrome", "Application", "chrome.exe"))
    for c in cands:
        if os.path.isfile(c):
            return c
    return None


def restart_process(studio):
    """Khoi dong lai may chu (de nap ban cap nhat)."""
    logging.getLogger("studio").info("Khoi dong lai de cap nhat")
    if os.environ.get("OVS_LAUNCHER") == "1":
        threading.Timer(0.6, lambda: (studio.orbiq.stop(), os._exit(3))).start()  # trinh khoi dong se tu chay lai
    else:
        argv = [a for a in sys.argv if a != "--open"]
        flags = 0
        if sys.platform.startswith("win"):
            flags = 0x08000000 | 0x00000008  # CREATE_NO_WINDOW | DETACHED_PROCESS
        kw = {"creationflags": flags} if sys.platform.startswith("win") else {"start_new_session": True}
        subprocess.Popen([sys.executable] + argv, close_fds=True, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, cwd=os.getcwd(), **kw)
        threading.Timer(0.6, lambda: (studio.orbiq.stop(), os._exit(0))).start()


def _omni_model_dir(studio):
    p = getattr(studio.engine, "model_path", None)
    return p if p and os.path.isdir(p) else None


def open_app_window(url, data_dir):
    exe = find_app_browser()
    if exe:
        prof = os.path.join(data_dir, "webview")
        if sys.platform == "darwin":
            subprocess.Popen([exe, f"--app={url}", f"--user-data-dir={prof}", "--window-size=1440,920",
                              "--disk-cache-size=52428800", "--no-first-run", "--no-default-browser-check"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            return
        subprocess.Popen([exe, f"--app={url}", f"--user-data-dir={prof}", "--window-size=1440,920", "--disk-cache-size=52428800",
                          "--no-first-run", "--no-default-browser-check", "--disable-component-update"])
    elif sys.platform == "darwin":
        subprocess.Popen(["open", url])
    else:
        import webbrowser
        webbrowser.open(url)


def main():
    ap = argparse.ArgumentParser(description="BAMBOO Voice")
    ap.add_argument("--model", default="k2-fsa/OmniVoice")
    ap.add_argument("--asr-model", default=None)
    ap.add_argument("--device", default=None)
    ap.add_argument("--ip", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8011)
    ap.add_argument("--data-dir", default=os.path.dirname(HERE))
    ap.add_argument("--mock", action="store_true", help="Gia lap model de kiem thu giao dien")
    ap.add_argument("--mock-delay", type=float, default=1.0)
    ap.add_argument("--no-warmup", action="store_true")
    ap.add_argument("--open", action="store_true", help="Tu mo cua so ung dung khi san sang")
    ap.add_argument("--log-file", default=None)
    args = ap.parse_args()

    # Chip Apple: phep toan nao MPS chua ho tro thi tu chay bang CPU thay vi bao loi
    os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
    # An cac canh bao ky thuat cua thu vien (khong anh huong ket qua)
    import warnings
    warnings.filterwarnings("ignore")
    os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    handlers = [logging.StreamHandler(sys.stdout)]
    if args.log_file:
        os.makedirs(os.path.dirname(os.path.abspath(args.log_file)), exist_ok=True)
        handlers.append(logging.handlers.RotatingFileHandler(args.log_file, maxBytes=2_000_000, backupCount=1, encoding="utf-8"))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s", handlers=handlers)
    # Windows: trinh duyet ngat ket noi khi tua/tat audio -> loi vo hai cua asyncio, khong ghi vao nhat ky
    logging.getLogger("asyncio").setLevel(logging.CRITICAL)

    import socket
    for _ in range(40):  # cho ban cu nha cong (khi khoi dong lai)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sk:
            if sk.connect_ex((args.ip, args.port)) != 0:
                break
        time.sleep(0.5)
    if args.mock:
        from engine import MockEngine
        engine = MockEngine(args.mock_delay)
    else:
        from engine import Engine
        engine = Engine(args.model, args.asr_model, args.device, warmup=not args.no_warmup)
    store = Store(args.data_dir)
    studio = Studio(engine, store)
    studio.updater = updater.Updater(store.data_dir, HERE, APP_VERSION, store.settings, lambda: restart_process(studio))
    if not args.mock:
        studio.updater.start_auto()
        studio.updater.mark_boot_ok()
    def _load():
        # Toi uu dung luong (bo phan khong dung, model float16) TRUOC khi nap model: file model chua bi mo
        if not args.mock:
            try:
                slim.run(store.data_dir, args.model if os.path.isdir(args.model) else None,
                         status=lambda m: setattr(engine, "status", m))
            except Exception:  # noqa: BLE001
                logging.getLogger("slim").exception("Toi uu dung luong loi")
        engine.load()
    threading.Thread(target=_load, daemon=True, name="loader").start()
    app = build_app(studio, os.path.join(HERE, "web"))

    url = f"http://{args.ip}:{args.port}"
    if args.open:
        threading.Timer(1.5, lambda: open_app_window(url, store.data_dir)).start()
    import uvicorn
    print(f"BAMBOO Voice {APP_VERSION} - {url}", flush=True)
    uvicorn.run(app, host=args.ip, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()

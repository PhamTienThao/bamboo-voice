"""Cap nhat BAMBOO Voice tu GitHub (Windows + macOS).

Repo co file version.json o goc:
  {"version": "1.0.1", "date": "2026-12-20", "notes": ["...", "..."],
   "pip": ["goi==1.2"],            # (tuy chon) thu vien Python can them
   "min_launcher": "1.0.0"}        # (tuy chon) ban trinh khoi dong toi thieu; thap hon -> phai tai bo cai moi

Quy trinh cap nhat (chi khi nguoi dung bam xac nhan):
 1. Tai zip cua nhanh main, kiem tra version.json ben trong dung ban da bao.
 2. Bien dich thu moi file .py, chay thu may chu moi o che do mo phong (--mock) tren cong khac -> phai tra loi /api/ping.
 3. Cai them thu vien (neu co) bang uv.
 4. Sao luu thu muc studio hien tai -> studio.prev, chep file moi de len (giu nguyen giong, file da tao, model, cai dat).
 5. Ghi dau "vua cap nhat"; may chu moi khoi dong on dinh 60 giay thi xoa dau. Trinh khoi dong thay may chu chet
    ma con dau -> tu chep studio.prev ve (quay lai ban cu).
Chi dung thu vien chuan cua Python.
"""
import io
import json
import logging
import os
import py_compile
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile

log = logging.getLogger("studio.update")

DEFAULT_REPO = "PhamTienThao/bamboo-voice"
BRANCH = "main"
API = os.environ.get("BAMBOO_UPDATE_API", "https://api.github.com").rstrip("/")   # doi duoc de thu nghiem
CHECK_EVERY = 6 * 3600
UA = {"User-Agent": "BambooVoice-Updater", "Accept": "application/vnd.github+json"}
# file ngoai thu muc studio duoc cap nhat kem (duong dan trong repo -> duong dan trong thu muc cai dat)
EXTRA_WIN = {"src/install.ps1": "install.ps1", "src/uninstall.ps1": "uninstall.ps1",
             "src/download_models.py": "download_models.py", "src/update.bat": "update.bat",
             "src/run_studio.ps1": "run_studio.ps1", "src/HUONG-DAN.txt": "HUONG-DAN.txt"}
EXTRA_MAC = {"mac/install_mac.sh": "setup/install_mac.sh", "src/download_models.py": "setup/download_models.py"}


def vtuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v or "0"))[:4]) or (0,)


def newer(a, b):
    """a moi hon b?"""
    return vtuple(a) > vtuple(b)


class Updater:
    def __init__(self, data_dir, studio_dir, current, settings_get, restart_cb, busy_cb=None):
        self.data_dir = data_dir
        self.studio_dir = studio_dir                     # thu muc chua server.py dang chay
        self.app_dir = os.path.dirname(studio_dir)
        self.current = current
        self.settings_get = settings_get                 # () -> dict cai dat
        self.restart_cb = restart_cb                     # () -> khoi dong lai may chu
        self.busy_cb = busy_cb or (lambda: False)
        self.dir = os.path.join(data_dir, "update")
        os.makedirs(self.dir, exist_ok=True)
        self.state_path = os.path.join(self.dir, "state.json")
        self.st = self._read(self.state_path, {})
        self.job = {"running": False, "step": "", "progress": 0.0, "error": None, "done": False}
        self.lock = threading.Lock()
        rb = os.path.join(self.dir, "rolled_back.txt")
        if os.path.isfile(rb):                           # trinh khoi dong vua quay ve ban truoc vi ban moi loi
            bad = (self.st.get("installed") or {}).get("version")
            if bad:
                self.st["skip"] = bad
            self.st["error"] = f"Bản {bad or 'mới'} bị lỗi khi khởi động nên đã tự quay về bản {current}."
            self._save()
            try:
                os.remove(rb)
            except OSError:
                pass

    # ------------------------------------------------------------------ tien ich
    @staticmethod
    def _read(p, default):
        try:
            with open(p, encoding="utf-8") as f:
                return json.load(f)
        except Exception:  # noqa: BLE001
            return default

    def _save(self):
        try:
            with open(self.state_path, "w", encoding="utf-8") as f:
                json.dump(self.st, f, ensure_ascii=False, indent=1)
        except OSError:
            pass

    def repo(self):
        r = (self.settings_get().get("update_repo") or DEFAULT_REPO).strip()
        r = re.sub(r"^https?://github\.com/", "", r).strip("/")
        return r[:-4] if r.endswith(".git") else r

    def _headers(self, raw=False):
        h = dict(UA)
        if raw:
            h["Accept"] = "application/vnd.github.raw"
        tok = (self.settings_get().get("update_token") or "").strip()
        if tok:
            h["Authorization"] = f"Bearer {tok}"
        return h

    def _open(self, url, raw=False, timeout=30):
        return urllib.request.urlopen(urllib.request.Request(url, headers=self._headers(raw)), timeout=timeout)

    # ------------------------------------------------------------------ kiem tra
    def check(self):
        """Hoi GitHub ban moi nhat. Tra ve trang thai cho giao dien."""
        repo = self.repo()
        try:
            with self._open(f"{API}/repos/{repo}/contents/version.json?ref={BRANCH}", raw=True, timeout=20) as r:
                info = json.loads(r.read().decode("utf-8-sig"))
            v = str(info.get("version") or "").strip()
            if not v:
                raise ValueError("version.json thiếu số phiên bản")
            self.st.update(latest=info, last_check=time.time(), error=None, repo=repo)
        except urllib.error.HTTPError as e:
            msg = {404: "Không tìm thấy repo hoặc repo chưa có version.json (repo riêng tư thì cần mã truy cập)",
                   401: "Mã truy cập GitHub không đúng", 403: "GitHub tạm từ chối (hỏi quá nhiều lần), thử lại sau"}.get(e.code, f"Lỗi GitHub {e.code}")
            self.st.update(last_check=time.time(), error=msg)
        except Exception as e:  # noqa: BLE001
            self.st.update(last_check=time.time(), error=f"Không kết nối được GitHub ({type(e).__name__})")
        self._save()
        return self.status()

    def status(self):
        latest = self.st.get("latest") or {}
        lv = latest.get("version")
        avail = bool(lv and newer(lv, self.current))
        return {"current": self.current, "repo": self.repo(), "latest": latest if lv else None,
                "available": avail, "skipped": avail and self.st.get("skip") == lv,
                "last_check": self.st.get("last_check"), "error": self.st.get("error"),
                "auto": self.settings_get().get("update_auto", True) is not False,
                "has_prev": os.path.isfile(os.path.join(self.app_dir, "studio.prev", "server.py")),
                "prev_version": self._read(os.path.join(self.app_dir, "studio.prev", ".bamboo_version.json"), {}).get("version"),
                "job": dict(self.job), "platform": "mac" if sys.platform == "darwin" else ("win" if os.name == "nt" else "linux")}

    def skip(self, version):
        self.st["skip"] = version
        self._save()

    def start_auto(self):
        """Kiem tra dinh ky (sau khi mo 90 giay, roi moi 6 gio)."""
        def loop():
            time.sleep(90)
            while True:
                if self.settings_get().get("update_auto", True) is not False:
                    last = self.st.get("last_check") or 0
                    if time.time() - last > CHECK_EVERY - 60:
                        self.check()
                time.sleep(1800)
        threading.Thread(target=loop, daemon=True, name="update-check").start()

    # ------------------------------------------------------------------ cap nhat
    def _step(self, txt, p=None):
        self.job["step"] = txt
        if p is not None:
            self.job["progress"] = p
        log.info("Cap nhat: %s", txt)

    def apply_async(self):
        with self.lock:
            if self.job.get("running"):
                return False
            self.job = {"running": True, "step": "Chuẩn bị…", "progress": 0.0, "error": None, "done": False}
        threading.Thread(target=self._apply_safe, daemon=True, name="updater").start()
        return True

    def _apply_safe(self):
        try:
            self._apply()
            self.job.update(running=False, done=True, step="Xong, đang khởi động lại…", progress=1.0)
            threading.Timer(1.5, self.restart_cb).start()
        except Exception as e:  # noqa: BLE001
            log.exception("Cap nhat loi")
            self.job.update(running=False, error=str(e) or type(e).__name__)

    def _download(self, url, dest):
        with self._open(url, timeout=60) as r:
            total = int(r.headers.get("Content-Length") or 0)
            done = 0
            with open(dest, "wb") as f:
                while True:
                    b = r.read(256 * 1024)
                    if not b:
                        break
                    f.write(b)
                    done += len(b)
                    self.job["progress"] = 0.05 + 0.35 * (done / total if total else min(0.95, done / 8e6))
                    self.job["step"] = f"Đang tải bản mới… {done / 1e6:.1f} MB"

    def _apply(self):
        latest = (self.st.get("latest") or {})
        want = latest.get("version")
        if not want or not newer(want, self.current):
            raise RuntimeError("Không có bản mới để cập nhật")
        minl = latest.get("min_launcher")
        if minl and newer(minl, self.launcher_version()):
            raise RuntimeError("Bản này cần cài lại bộ cài mới (trình khởi động đã thay đổi). Hãy tải bộ cài mới nhất trên GitHub.")
        free = shutil.disk_usage(self.data_dir).free
        if free < 300_000_000:
            raise RuntimeError("Ổ đĩa sắp đầy, cần trống ít nhất 300 MB để cập nhật")
        work = os.path.join(self.dir, "work")
        shutil.rmtree(work, ignore_errors=True)
        os.makedirs(work)
        zpath = os.path.join(work, "src.zip")
        self._step("Đang tải bản mới…", 0.05)
        self._download(f"{API}/repos/{self.repo()}/zipball/{BRANCH}", zpath)

        self._step("Đang giải nén…", 0.42)
        ex = os.path.join(work, "x")
        with zipfile.ZipFile(zpath) as z:
            for n in z.namelist():                       # chong duong dan xau trong zip
                if n.startswith("/") or ".." in n.replace("\\", "/").split("/"):
                    raise RuntimeError("File cập nhật không hợp lệ")
            z.extractall(ex)
        tops = [d for d in os.listdir(ex) if os.path.isdir(os.path.join(ex, d))]
        if len(tops) != 1:
            raise RuntimeError("File cập nhật không đúng cấu trúc")
        root = os.path.join(ex, tops[0])
        info = self._read(os.path.join(root, "version.json"), {})
        if str(info.get("version")) != str(want):
            raise RuntimeError(f"Bản tải về ({info.get('version')}) khác bản đã báo ({want}). Hãy kiểm tra lại cập nhật.")
        new_studio = os.path.join(root, "src", "studio")
        if not os.path.isfile(os.path.join(new_studio, "server.py")):
            raise RuntimeError("Bản cập nhật thiếu mã phần mềm (src/studio/server.py)")
        m = re.search(r'APP_VERSION\s*=\s*"([^"]+)"', open(os.path.join(new_studio, "server.py"), encoding="utf-8").read())
        if not m or m.group(1) != str(want):
            raise RuntimeError("Số phiên bản trong mã không khớp version.json")

        self._step("Đang kiểm tra mã mới…", 0.5)
        for r, _ds, fs in os.walk(new_studio):
            for f in fs:
                if f.endswith(".py"):
                    try:
                        py_compile.compile(os.path.join(r, f), cfile=os.path.join(work, "c.pyc"), doraise=True)
                    except py_compile.PyCompileError as e:
                        last = [x for x in str(e.msg).strip().splitlines() if x.strip()]
                        raise RuntimeError(f"Mã mới bị lỗi ({f}): {last[-1][:160] if last else 'lỗi cú pháp'}. Đã giữ nguyên bản hiện tại.") from None

        pip = [p for p in (info.get("pip") or []) if isinstance(p, str) and re.fullmatch(r"[A-Za-z0-9_.\-\[\],<>=!~ ]+", p)]
        if pip:
            self._step("Đang cài thêm thư viện…", 0.55)
            self._pip(pip)

        self._step("Đang chạy thử bản mới…", 0.65)
        self._smoke(new_studio)

        self._step("Đang sao lưu bản hiện tại…", 0.8)
        prev = os.path.join(self.app_dir, "studio.prev")
        shutil.rmtree(prev, ignore_errors=True)
        shutil.copytree(self.studio_dir, prev, ignore=shutil.ignore_patterns("__pycache__"))
        with open(os.path.join(prev, ".bamboo_version.json"), "w", encoding="utf-8") as f:
            json.dump({"version": self.current}, f)

        self._step("Đang cài bản mới…", 0.88)
        self._copy_over(new_studio, self.studio_dir)
        with open(os.path.join(self.studio_dir, ".bamboo_version.json"), "w", encoding="utf-8") as f:
            json.dump({"version": want}, f)
        if sys.platform == "darwin":
            with open(os.path.join(self.studio_dir, ".version"), "w") as f:   # launcher.sh mac: khong chep de ban cu
                f.write(str(want) + "\n")
        extra = EXTRA_MAC if sys.platform == "darwin" else (EXTRA_WIN if os.name == "nt" else {})
        for src, dst in extra.items():
            s = os.path.join(root, *src.split("/"))
            d = os.path.join(self.app_dir, *dst.split("/"))
            if os.path.isfile(s) and os.path.isdir(os.path.dirname(d)):
                try:
                    shutil.copy2(s, d)
                except OSError:
                    pass
        with open(os.path.join(self.app_dir, "update_pending.json"), "w", encoding="utf-8") as f:
            json.dump({"from": self.current, "to": want, "time": time.time()}, f)
        self.st.pop("skip", None)
        self.st["installed"] = {"version": want, "time": time.time(), "from": self.current}
        self._save()
        shutil.rmtree(work, ignore_errors=True)

    @staticmethod
    def _copy_over(src, dst):
        for r, ds, fs in os.walk(src):
            ds[:] = [d for d in ds if d != "__pycache__"]
            rel = os.path.relpath(r, src)
            tgt = dst if rel == "." else os.path.join(dst, rel)
            os.makedirs(tgt, exist_ok=True)
            for f in fs:
                s, d = os.path.join(r, f), os.path.join(tgt, f)
                tmp = d + ".new"
                shutil.copy2(s, tmp)
                os.replace(tmp, d)

    def _pip(self, pkgs):
        uv = os.path.join(self.app_dir, "uv", "uv.exe" if os.name == "nt" else "uv")
        if os.path.isfile(uv):
            cmd = [uv, "pip", "install", "--python", sys.executable] + pkgs
        else:
            cmd = [sys.executable, "-m", "pip", "install"] + pkgs
        kw = {"creationflags": 0x08000000} if os.name == "nt" else {}
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=1800, **kw)
        if r.returncode != 0:
            raise RuntimeError("Không cài được thư viện mới: " + (r.stderr or r.stdout)[-300:])

    def _smoke(self, new_studio):
        """Chay may chu moi o che do mo phong (khong nap model) -> phai tra loi ping trong 90 giay."""
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        tmpd = tempfile.mkdtemp(prefix="bamboo-test-")
        env = dict(os.environ)
        env.pop("OVS_LAUNCHER", None)
        kw = {"creationflags": 0x08000000} if os.name == "nt" else {}
        logf = open(os.path.join(self.dir, "smoke.log"), "w", encoding="utf-8", errors="replace")
        p = subprocess.Popen([sys.executable, os.path.join(new_studio, "server.py"), "--mock", "--port", str(port),
                              "--data-dir", tmpd], stdout=logf, stderr=subprocess.STDOUT, env=env, cwd=tmpd, **kw)
        ok = False
        try:
            for _ in range(180):
                if p.poll() is not None:
                    break
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=2) as r:
                        if r.status == 200:
                            ok = True
                            break
                except Exception:  # noqa: BLE001
                    pass
                time.sleep(0.5)
        finally:
            try:
                p.kill()
                p.wait(10)
            except Exception:  # noqa: BLE001
                pass
            logf.close()
            shutil.rmtree(tmpd, ignore_errors=True)
        if not ok:
            tail = ""
            try:
                tail = open(os.path.join(self.dir, "smoke.log"), encoding="utf-8", errors="replace").read()[-400:]
            except OSError:
                pass
            raise RuntimeError("Bản mới chạy thử không được, đã giữ nguyên bản hiện tại. " + tail.strip().splitlines()[-1][:200] if tail.strip() else "Bản mới chạy thử không được, đã giữ nguyên bản hiện tại.")

    def rollback(self):
        prev = os.path.join(self.app_dir, "studio.prev")
        if not os.path.isfile(os.path.join(prev, "server.py")):
            raise RuntimeError("Không có bản trước để quay về")
        pv = self._read(os.path.join(prev, ".bamboo_version.json"), {}).get("version")
        self._copy_over(prev, self.studio_dir)
        # file moi co trong ban sau ma ban truoc khong co thi giu lai (khong anh huong)
        if pv:
            with open(os.path.join(self.studio_dir, ".bamboo_version.json"), "w", encoding="utf-8") as f:
                json.dump({"version": pv}, f)
            if sys.platform == "darwin":
                with open(os.path.join(self.studio_dir, ".version"), "w") as f:
                    f.write(str(pv) + "\n")
            self.st["skip"] = (self.st.get("installed") or {}).get("version") or self.current
            self._save()
        threading.Timer(1.0, self.restart_cb).start()
        return pv

    def mark_boot_ok(self):
        """Goi khi may chu khoi dong xong; 60 giay sau van chay -> xoa dau 'vua cap nhat'."""
        pend = os.path.join(self.app_dir, "update_pending.json")
        if not os.path.isfile(pend):
            return

        def later():
            time.sleep(60)
            try:
                os.remove(pend)
                log.info("Cap nhat len %s chay on dinh", self.current)
            except OSError:
                pass
        threading.Thread(target=later, daemon=True).start()

    def launcher_version(self):
        try:
            with open(os.path.join(self.app_dir, "launcher_version.txt"), encoding="utf-8") as f:
                return f.read().strip() or "1.0.0"
        except OSError:
            return "1.0.0"

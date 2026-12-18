"""Dong goi ban cai BAMBOO Voice cho macOS (chay duoc tren Windows, chi can Python 3).

Tao dist/BambooVoice-<ver>-mac.zip gom "BAMBOO Voice.app" + HUONG-DAN-MAC.txt.
Giu dung quyen chay (chmod +x) cho file script ben trong de Mac mo duoc app.
Dung: python build_mac.py [thu_muc_build]
"""
import os
import re
import sys
import time
import zipfile

B = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.abspath(__file__)))
MAC = os.path.join(B, "mac")
SRC = os.path.join(B, "src")
APPN = "BAMBOO Voice.app"

ver = "dev"
try:
    m = re.search(r"\$Ver\s*=\s*'([^']+)'", open(os.path.join(B, "build.ps1"), encoding="utf-8-sig").read())
    if m:
        ver = m.group(1)
except OSError:
    pass

PLIST = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>BAMBOO Voice</string>
  <key>CFBundleDisplayName</key><string>BAMBOO Voice</string>
  <key>CFBundleIdentifier</key><string>vn.omnivoice.studio</string>
  <key>CFBundleVersion</key><string>{ver}</string>
  <key>CFBundleShortVersionString</key><string>{ver}</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleExecutable</key><string>BAMBOO Voice</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>CFBundleDevelopmentRegion</key><string>vi</string>
  <key>LSMinimumSystemVersion</key><string>12.3</string>
  <key>LSArchitecturePriority</key><array><string>arm64</string></array>
  <key>LSApplicationCategoryType</key><string>public.app-category.productivity</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSHumanReadableCopyright</key><string>BAMBOO Voice {ver}</string>
</dict>
</plist>
"""


def lf(data):
    return data.replace(b"\r\n", b"\n")


def main():
    need = [os.path.join(MAC, f) for f in ("launcher.sh", "install_mac.sh", "AppIcon.icns", "HUONG-DAN-MAC.txt")]
    need += [os.path.join(SRC, "studio", "server.py"), os.path.join(SRC, "download_models.py")]
    miss = [p for p in need if not os.path.exists(p)]
    if miss:
        print("LOI: thieu file:\n  " + "\n  ".join(miss))
        return 1
    dist = os.path.join(B, "dist")
    os.makedirs(dist, exist_ok=True)
    out = os.path.join(dist, f"BambooVoice-{ver}-mac.zip")
    tmp = out + ".tmp"
    now = time.localtime()[:6]
    dirs_done = set()

    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        def add_dirs(path):
            parts = path.split("/")[:-1]
            for i in range(1, len(parts) + 1):
                d = "/".join(parts[:i]) + "/"
                if d in dirs_done:
                    continue
                dirs_done.add(d)
                zi = zipfile.ZipInfo(d, now)
                zi.create_system = 3
                zi.external_attr = (0o40755 << 16) | 0x10
                z.writestr(zi, b"")

        def put(arc, data, exe=False):
            add_dirs(arc)
            zi = zipfile.ZipInfo(arc, now)
            zi.create_system = 3  # Unix -> Mac giu quyen file
            zi.external_attr = ((0o100755 if exe else 0o100644) << 16)
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, data)

        def rd(p):
            with open(p, "rb") as f:
                return f.read()

        C = f"{APPN}/Contents"
        put(f"{C}/Info.plist", PLIST.encode("utf-8"))
        put(f"{C}/PkgInfo", b"APPL????")
        put(f"{C}/MacOS/BAMBOO Voice", lf(rd(os.path.join(MAC, "launcher.sh"))), exe=True)
        put(f"{C}/Resources/AppIcon.icns", rd(os.path.join(MAC, "AppIcon.icns")))
        put(f"{C}/Resources/VERSION", ver.encode())
        put(f"{C}/Resources/install_mac.sh", lf(rd(os.path.join(MAC, "install_mac.sh"))), exe=True)
        put(f"{C}/Resources/download_models.py", lf(rd(os.path.join(SRC, "download_models.py"))))
        n = 0
        root = os.path.join(SRC, "studio")
        for dp, dns, fns in os.walk(root):
            dns[:] = sorted(d for d in dns if d != "__pycache__")
            for fn in sorted(fns):
                if fn.endswith((".pyc", ".pyo")) or fn == ".version":
                    continue
                rel = os.path.relpath(os.path.join(dp, fn), root).replace(os.sep, "/")
                put(f"{C}/Resources/studio/{rel}", rd(os.path.join(dp, fn)))
                n += 1
        put("HUONG-DAN-MAC.txt", lf(rd(os.path.join(MAC, "HUONG-DAN-MAC.txt"))))
    os.replace(tmp, out)
    print(f"XONG: {out}  ({os.path.getsize(out) // 1024} KB, {n} file giao dien, phien ban {ver})")
    return 0


if __name__ == "__main__":
    sys.exit(main())

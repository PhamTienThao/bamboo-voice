"""Toi uu dung luong cai dat: bo nhung phan di kem thu vien/model ma BAMBOO Voice khong bao gio dung khi chay.

Chi xoa trong danh sach co dinh duoi day (khong doan), khong dung toi giong, file da tao, cai dat.
- PyTorch: file .lib (thu vien tinh) + thu muc include (header C++) chi dung de bien dich, khong dung khi chay.
- Giao dien cu Gradio + pandas, tensorboardX (chi dung de huan luyen model).
- File cai dat cu, cong cu thu nghiem cua engine Orbiq, nhat ky tai model.
- Thanh phan tu tai them cua trinh duyet Edge trong cua so ung dung (mo hinh AI, goi nhan dang giong noi...).
- Model OmniVoice luu o dang float32 nhung luon chay float16 tren GPU -> luu lai float16 (khong doi ket qua).
"""
import glob
import json
import logging
import os
import shutil
import time

log = logging.getLogger("slim")

SITE_PKGS_REL = os.path.join("app", ".venv", "Lib", "site-packages")
UNUSED_PKGS = ["gradio", "gradio_client", "gradio-*.dist-info", "gradio_client-*.dist-info",
               "pandas", "pandas.libs", "pandas-*.dist-info",
               "tensorboardX", "tensorboardx-*.dist-info",
               "groovy", "groovy-*.dist-info", "safehttpx", "safehttpx-*.dist-info", "ffmpy", "ffmpy-*.dist-info"]
OLD_FILES = ["OmniVoiceStudio-Setup-*.exe", "Uninstall.exe", "offline-kit", "app_vi.py", "tao_goi_offline.ps1",
             "Tao-Goi-Cai-Offline.bat", os.path.join("models", "xet"), os.path.join("models", "hub")]
ORBIQ_EXTRA = ["orbiq-bench.exe", "orbiq-cli.exe", "orbiq-bench", "orbiq-cli"]
EDGE_COMPONENTS = ["EdgeSODALanguagePacks", "Speech Recognition", "OnDeviceHeadSuggestModel", "EdgeLanguageDetectionModel",
                   "ProvenanceData", "ProvenanceDataAllowList", "ProvenanceDataTensors", "Edge Shopping", "Edge Wallet",
                   "Edge Entity Extraction", "Edge3pSerp", "EdgeEmojiLocales", "hyphen-data", "MEIPreload",
                   "WidevineCdm", "component_crx_cache", "extensions_crx_cache", "BrowserMetrics", "Crashpad",
                   "GPUPersistentCache", "ShaderCache", "Typosquatting", "Domain Actions",
                   os.path.join("Default", "AutofillAiModelCache"), os.path.join("Default", "EntityExtraction"),
                   os.path.join("Default", "optimization_guide_hint_cache_store")]
FP16_MARK = ".bamboo_fp16"


def _size(p):
    if os.path.isfile(p):
        try:
            return os.path.getsize(p)
        except OSError:
            return 0
    t = 0
    for r, _d, fs in os.walk(p):
        for f in fs:
            try:
                t += os.path.getsize(os.path.join(r, f))
            except OSError:
                pass
    return t


def _expand(base, patterns):
    out = []
    for pat in patterns:
        out.extend(glob.glob(os.path.join(base, pat)))
    return out


def _st_dtype(path):
    """Kieu so cua file .safetensors (doc phan dau file, khong nap ca file)."""
    try:
        with open(path, "rb") as f:
            n = int.from_bytes(f.read(8), "little")
            if n <= 0 or n > 100_000_000:
                return None
            hdr = json.loads(f.read(n))
        kinds = {v.get("dtype") for k, v in hdr.items() if k != "__metadata__"}
        return "F32" if "F32" in kinds else ("F16" if kinds == {"F16"} else ",".join(sorted(kinds)))
    except Exception:  # noqa: BLE001
        return None


def _edge_running(wv):
    """Cua so ung dung (Edge) dang mo? Edge giu khoa file 'lockfile' trong thu muc ho so khi dang chay."""
    lf = os.path.join(wv, "lockfile")
    if not os.path.exists(lf):
        return False
    if os.name != "nt":
        return True   # Mac/Linux: khong xoa khi khong chac
    try:
        os.remove(lf)   # Edge dang chay -> Windows khong cho xoa
        return False
    except OSError:
        return True


def groups(data_dir, model_dir=None):
    """Danh sach cac nhom co the bo, kem dung luong. Moi nhom: key, label, desc, paths, size."""
    sp = os.path.join(data_dir, SITE_PKGS_REL)
    torch_dir = os.path.join(sp, "torch")
    g = []
    p = glob.glob(os.path.join(torch_dir, "lib", "*.lib"))
    if os.path.isdir(os.path.join(torch_dir, "include")):
        p.append(os.path.join(torch_dir, "include"))
    g.append(("torch_dev", "Bộ công cụ lập trình của PyTorch",
              "File .lib và header C++ chỉ dùng để biên dịch phần mở rộng, không dùng khi chạy", p))
    g.append(("old_pkgs", "Thư viện không dùng",
              "Giao diện cũ Gradio, pandas, tensorboardX (chỉ dùng khi huấn luyện model)", _expand(sp, UNUSED_PKGS)))
    p = _expand(data_dir, OLD_FILES)
    eng = os.path.join(data_dir, "models", "orbiq")
    for r, ds, fs in os.walk(eng):
        p += [os.path.join(r, f) for f in fs if f in ORBIQ_EXTRA]
        p += [os.path.join(r, d) for d in ds if d in ("include", "lib")]
    g.append(("leftover", "File cài đặt cũ, công cụ thử nghiệm",
              "Bộ cài cũ, công cụ đo tốc độ của engine Drama-3, nhật ký tải model", p))
    wv = os.path.join(data_dir, "webview")
    edge_busy = _edge_running(wv)
    g.append(("edge", "Thành phần tự tải của trình duyệt",
              "Mô hình AI, gói nhận dạng giọng nói, ví, mua sắm… của Edge trong cửa sổ ứng dụng (không dùng)",
              [] if edge_busy else [x for x in (os.path.join(wv, c) for c in EDGE_COMPONENTS) if os.path.exists(x)]))
    out = []
    for key, label, desc, paths in g:
        paths = [x for x in paths if os.path.exists(x)]
        out.append({"key": key, "label": label, "desc": desc, "paths": paths, "size": sum(_size(x) for x in paths)})
    mp = os.path.join(model_dir or os.path.join(data_dir, "models", "OmniVoice"), "model.safetensors")
    fp32 = os.path.isfile(mp) and _st_dtype(mp) == "F32"
    out.append({"key": "fp16", "label": "Model OmniVoice lưu dạng nửa độ chính xác",
                "desc": "Model luôn chạy float16 trên GPU nên lưu float16 cho gọn, kết quả không đổi. Làm khi khởi động lại.",
                "paths": [mp] if fp32 else [], "size": (_size(mp) // 2) if fp32 else 0})
    return out


def delete_paths(paths):
    freed = 0
    for p in paths:
        s = _size(p)
        try:
            if os.path.isdir(p):
                shutil.rmtree(p, ignore_errors=True)
            else:
                os.remove(p)
        except OSError:
            pass
        if not os.path.exists(p):
            freed += s
        else:
            freed += max(0, s - _size(p))   # xoa duoc mot phan (file dang mo)
    return freed


def convert_fp16(model_dir, status=None):
    """Luu lai model.safetensors o float16. Chi goi TRUOC khi nap model (file chua bi mo)."""
    mp = os.path.join(model_dir, "model.safetensors")
    if not os.path.isfile(mp) or _st_dtype(mp) != "F32":
        return 0
    import torch
    if not torch.cuda.is_available():   # chay CPU/Mac -> giu float32
        return 0
    before = os.path.getsize(mp)
    free = shutil.disk_usage(model_dir).free
    if free < before // 2 + 300_000_000:
        log.warning("Khong du cho trong de toi uu model (%d MB)", free // 1_000_000)
        return 0
    from safetensors import safe_open
    from safetensors.torch import save_file
    if status:
        status("Đang tối ưu dung lượng model (chỉ làm 1 lần, ~1 phút)…")
    t0 = time.time()
    tmp = mp + ".fp16.tmp"
    tensors = {}
    with safe_open(mp, framework="pt") as f:
        meta = f.metadata() or {}
        for k in f.keys():
            t = f.get_tensor(k)
            tensors[k] = t.half() if t.dtype == torch.float32 else t.clone()
            del t
    import gc
    gc.collect()
    meta = dict(meta)
    meta.setdefault("format", "pt")
    save_file(tensors, tmp, metadata=meta)
    del tensors
    gc.collect()
    if _st_dtype(tmp) in (None, "F32") or os.path.getsize(tmp) < before // 3:
        os.remove(tmp)
        raise RuntimeError("File model float16 khong hop le")
    os.replace(tmp, mp)
    with open(os.path.join(model_dir, FP16_MARK), "w") as f:
        f.write("float16\n")
    after = os.path.getsize(mp)
    log.info("Model OmniVoice -> float16: %d MB -> %d MB (%.0fs)", before // 1_000_000, after // 1_000_000, time.time() - t0)
    return before - after


def _state_path(data_dir):
    return os.path.join(data_dir, "slim.json")


def read_state(data_dir):
    try:
        with open(_state_path(data_dir), encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return {}


def _write_state(data_dir, st):
    try:
        with open(_state_path(data_dir), "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False, indent=1)
    except OSError:
        pass


def run(data_dir, model_dir=None, status=None, include_fp16=True, skip=()):
    """Bo cac phan khong dung. Tra ve so byte giai phong theo tung nhom."""
    res = {}
    for g in groups(data_dir, model_dir):
        if g["key"] in skip or g["key"] == "fp16":
            continue
        if g["paths"]:
            res[g["key"]] = delete_paths(g["paths"])
    if include_fp16 and model_dir:
        try:
            n = convert_fp16(model_dir, status)
            if n:
                res["fp16"] = n
        except Exception as e:  # noqa: BLE001
            log.warning("Khong toi uu duoc model float16: %s", e)
    st = read_state(data_dir)
    tot = st.get("freed_total", 0) + sum(res.values())
    st.update({"last_run": time.time(), "last": res, "freed_total": tot})
    _write_state(data_dir, st)
    if res:
        log.info("Toi uu dung luong: giai phong %.2f GB %s", sum(res.values()) / 1e9,
                 {k: round(v / 1e6) for k, v in res.items()})
    return res

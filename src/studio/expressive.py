"""Bieu cam cho giong doc: tu gan the cam xuc (kieu ElevenLabs) va quy doi the -> cach doc.

OmniVoice khong co the cam xuc truc tiep, nen moi cam xuc duoc the hien bang:
  - nhip doc (nhanh/cham), ngat nghi sau cau, am luong, chat giong (am/sang), dau cau;
  - am thanh phi ngon ngu ma model hieu that: [laughter] [sigh] [surprise-oh] ...;
  - che do thi tham (instruct "whisper").
Cac muc chinh deu nho de nghe tu nhien.
"""
import re

# Cam xuc theo cau (dat o dau cau): tempo = he so toc do, gain = dB, pause = ms nghi them sau cau
EMOTIONS = {
    "vui vẻ":     {"tempo": 1.04, "gain": 1.0, "tone": "bright", "pause": 0},
    "hào hứng":   {"tempo": 1.08, "gain": 2.0, "tone": "bright", "pause": 0, "punct": "!"},
    "ấm áp":      {"tempo": 0.97, "gain": 0.0, "tone": "warm", "pause": 80},
    "nhẹ nhàng":  {"tempo": 0.95, "gain": -2.0, "tone": "warm", "pause": 120},
    "trầm buồn":  {"tempo": 0.90, "gain": -2.5, "tone": "warm", "pause": 250},
    "nghiêm túc": {"tempo": 0.96, "gain": 0.5, "tone": "natural", "pause": 150},
    "ngạc nhiên": {"tempo": 1.03, "gain": 1.5, "tone": "bright", "pause": 0, "punct": "!"},
    "tò mò":      {"tempo": 0.98, "gain": 0.0, "tone": "natural", "pause": 80, "punct": "?"},
    "thì thầm":   {"tempo": 0.93, "gain": -7.0, "tone": "warm", "pause": 120, "instruct": "whisper"},
}

# Am thanh phi ngon ngu: ten tieng Viet -> the model hieu
SOUNDS = {
    "cười": "[laughter]",
    "thở dài": "[sigh]",
    "ồ": "[surprise-oh]",
    "à": "[surprise-ah]",
    "oa": "[surprise-wa]",
    "hả": "[question-ah]",
    "hửm": "[question-en]",
    "hừm": "[dissatisfaction-hnn]",
}
MODEL_TAGS = set(SOUNDS.values()) | {"[question-oh]", "[question-ei]", "[question-yi]", "[surprise-yo]",
                                     "[confirmation-en]"}

TAG_RE = re.compile(r"\[([^\[\]\n]{1,30})\]")


def _key(s):
    return re.sub(r"\s+", " ", s.strip().lower())


def strip_tags(text):
    """Bo moi the [..] (de kiem tra chu, dem tieng, phu de)."""
    text = re.sub(r"</?[a-zA-ZÀ-ỹ ]{2,20}>", "", text or "")   # the cap <nhấn mạnh>..</nhấn mạnh> (giong cam xuc)
    return re.sub(r"\s{2,}", " ", TAG_RE.sub(" ", text)).strip()


def parse_segment(text, intensity=1.0):
    """Tach the trong 1 cau -> (chu de doc co am thanh model, thong so cam xuc hoac None, ten cam xuc)."""
    emo_name, emo = None, None

    def sub(m):
        nonlocal emo_name, emo
        k = _key(m.group(1))
        if k in EMOTIONS:
            if emo is None:
                emo_name, emo = k, EMOTIONS[k]
            return " "
        if k in SOUNDS:
            return " " + SOUNDS[k] + " "
        if "[" + k + "]" in MODEL_TAGS:
            return " [" + k + "] "
        return m.group(0)  # the khac (VD phat am [B EY1 S]) giu nguyen

    out = re.sub(r"\s{2,}", " ", TAG_RE.sub(sub, text or "")).strip()
    if emo is None:
        return out, None, None
    p = dict(emo)
    f = max(0.0, float(intensity))
    p["tempo"] = 1.0 + (p["tempo"] - 1.0) * f
    p["gain"] = p["gain"] * f if p.get("instruct") is None else p["gain"]
    p["pause"] = int(p["pause"] * f)
    want = p.get("punct")
    if want and out and out[-1] not in "!?":
        out = out.rstrip(".…,;: ") + want
    return out, p, emo_name


# ---------------------------------------------------------------------------
# Tu gan the theo noi dung (tieng Viet)
# ---------------------------------------------------------------------------
_W = lambda *ws: re.compile(r"(?<![\w])(" + "|".join(ws) + r")(?![\w])", re.I)  # noqa: E731

LAUGH = re.compile(r"(?<![\w])(ha ?ha+|hi ?hi+|he ?he+|hô ?hô|kk+|=\)\)+|:\)\)+)(?![\w])[!.]*", re.I)
SIGH = _W("haiz+", "haizz+", "hầy", "hây da", "ôi chao")
SAD = _W("buồn", "tiếc", "tiếc nuối", "đau lòng", "mất mát", "chia buồn", "thương tiếc", "nhớ thương", "cô đơn",
         "khó khăn", "vất vả", "thất vọng", "xót xa", "ra đi", "tạm biệt")
EXCITE = _W("tuyệt vời", "quá đỉnh", "đỉnh", "siêu", "bùng nổ", "sốc", "cực sốc", "khủng", "hot", "chưa từng có",
            "duy nhất", "giảm", "ưu đãi", "khuyến mãi", "sale", "quà", "miễn phí", "tặng", "trúng", "săn", "nhanh tay",
            "mừng", "chào mừng", "khai trương", "ra mắt", "hấp dẫn", "wow")
HAPPY = _W("vui", "hạnh phúc", "hài lòng", "ưng ý", "thích", "yêu", "ấm cúng", "rạng rỡ", "phấn khởi", "may mắn")
WARM = _W("cảm ơn", "cám ơn", "trân trọng", "kính chúc", "chúc", "tri ân", "gia đình", "yêu thương", "đồng hành",
          "chân thành", "kính gửi", "thân mến")
SERIOUS = _W("lưu ý", "chú ý", "quan trọng", "cảnh báo", "cảnh giác", "tuyệt đối", "bắt buộc", "nghiêm cấm",
             "không được", "cẩn thận", "đảm bảo", "cam kết", "bảo hành", "quy định", "điều khoản")
SURPRISE_START = re.compile(r"^\s*(ồ|ô|ơ|ôi|ối|trời ơi|ôi trời|oa|wow|ủa|á|chà|úi)\b[,!.\s]*", re.I)
SURPRISE = _W("bất ngờ", "không ngờ", "thật sao", "thật không", "thật à", "không thể tin", "khó tin", "ngỡ ngàng")
WHISPER = _W("bí mật", "nói nhỏ", "thì thầm", "khẽ", "suỵt", "nhỏ thôi")
QUESTION_START = re.compile(r"^\s*(bạn có biết|anh chị có biết|các bạn có biết|liệu|tại sao|vì sao|làm sao|"
                            r"làm thế nào|có bao giờ|bạn đã bao giờ|bạn có từng)\b", re.I)


def _split_keep(text):
    """Tach cau, giu nguyen khoang trang/xuong dong de ghep lai."""
    parts = re.split(r"((?<=[.!?…])\s+|\n+)", text)
    return parts


def _classify(s):
    """Tra ve (cam xuc hoac None, chu da xu ly am thanh). Uu tien: am thanh that -> cam xuc ro -> trung tinh."""
    t = s
    sounds_added = False
    # Tieng cuoi viet tay -> [cười]
    if LAUGH.search(t):
        t = LAUGH.sub("[cười]", t, count=1)
        t = LAUGH.sub("", t)
        sounds_added = True
    if SIGH.search(t):
        t = SIGH.sub("[thở dài]", t, count=1)
        return "trầm buồn", t
    low = t.lower()
    excl = t.rstrip().endswith("!")
    ques = t.rstrip().endswith("?")
    if WHISPER.search(low):
        return "thì thầm", t
    if SURPRISE_START.search(t) and (excl or ques or SURPRISE.search(low)):
        return "ngạc nhiên", t
    if SURPRISE.search(low):
        return "ngạc nhiên", t
    if SAD.search(low) and not EXCITE.search(low):
        return "trầm buồn", t
    if SERIOUS.search(low) and not excl:
        return "nghiêm túc", t
    n_ex = len(EXCITE.findall(low))
    if excl and n_ex >= 1:
        return "hào hứng", t
    if n_ex >= 2:
        return "hào hứng", t
    if WARM.search(low):
        return "ấm áp", t
    if ques and QUESTION_START.search(t):
        return "tò mò", t
    if HAPPY.search(low) or sounds_added:
        return "vui vẻ", t
    if excl and len(strip_tags(t).split()) >= 3:
        return "vui vẻ", t
    return None, t


def auto_tag(text, density="vừa"):
    """Gan the cam xuc vao dau tung cau (moi the chi tac dung cho cau do) + doi tieng cuoi / thở dai
    viet tay thanh am thanh that. density: 'ít' (chi cau cam xuc ro), 'vừa', 'nhiều'.
    Cau trung tinh de nguyen cho tu nhien. Giu nguyen the nguoi dung da dat."""
    out = []
    for part in _split_keep(text or ""):
        if part is None:
            continue
        if not part.strip():
            out.append(part)
            continue
        lead = re.match(r"^\s*", part).group(0)
        body = part[len(lead):]
        m0 = TAG_RE.match(body)
        if m0 and _key(m0.group(1)) in EMOTIONS:  # nguoi dung da gan
            out.append(part)
            continue
        emo, body2 = _classify(body)
        body2 = re.sub(r"(\[(?:cười|thở dài)\])\s*[,.!]+\s*", r"\1 ", body2).strip()
        body2 = body2[:1].upper() + body2[1:] if body2[:1] != "[" else re.sub(r"^(\[[^\]]+\]\s*)(\w)", lambda m: m.group(1) + m.group(2).upper(), body2)
        strong = emo in ("hào hứng", "ngạc nhiên", "trầm buồn", "thì thầm") or body2 != body
        if density == "ít" and not strong:
            emo = None
        if density == "nhiều" and emo is None:
            t = body2.rstrip()
            if t.endswith("!"):
                emo = "vui vẻ"
            elif t.endswith("?"):
                emo = "tò mò"
        out.append(f"{lead}[{emo}] {body2}" if emo else lead + body2)
    return "".join(out)


def first_emotion(text, intensity=1.0):
    """Cam xuc dau tien trong ca van ban (dung cho che do doc 1 lan, khong chia cau)."""
    _, p, name = parse_segment(text, intensity)
    return p, name


def tag_list():
    return {"emotions": list(EMOTIONS.keys()), "sounds": list(SOUNDS.keys())}


def clean(text):
    """Da bo chuc nang bieu cam: xoa the cam xuc con sot trong noi dung cu (khong doc thanh chu),
    doi the am thanh tieng Viet cu ([cười]...) ve the model; the khac giu nguyen."""
    def sub(m):
        k = _key(m.group(1))
        if k in EMOTIONS:
            return " "
        if k in SOUNDS:
            return " " + SOUNDS[k] + " "
        return m.group(0)
    return re.sub(r"\s{2,}", " ", TAG_RE.sub(sub, text or "")).strip()

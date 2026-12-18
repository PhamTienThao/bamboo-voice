# -*- coding: utf-8 -*-
"""Chuan hoa van ban tieng Viet truoc khi doc: so, ngay, gio, tien te, don vi,
so dien thoai, viet tat + tu dien phat am do nguoi dung tu dinh nghia."""
import re

DIGITS = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]


class Reader:
    def __init__(self, thousand="nghìn", odd="lẻ"):
        self.thousand = thousand if thousand in ("nghìn", "ngàn") else "nghìn"
        self.odd = odd if odd in ("lẻ", "linh") else "lẻ"

    # --- so nguyen -------------------------------------------------------
    def _two(self, n, full):
        """0..99. full=True: dang o giua so (can 'lẻ' cho 0x)."""
        t, u = divmod(n, 10)
        if t == 0:
            if u == 0:
                return ""
            return (self.odd + " " + DIGITS[u]) if full else DIGITS[u]
        if t == 1:
            s = "mười"
            if u == 5:
                return s + " lăm"
            return s + ("" if u == 0 else " " + DIGITS[u])
        s = DIGITS[t] + " mươi"
        if u == 0:
            return s
        if u == 1:
            return s + " mốt"
        if u == 4:
            return s + " tư"
        if u == 5:
            return s + " lăm"
        return s + " " + DIGITS[u]

    def _three(self, n, full):
        """0..999. full=True: nhom khong dung dau -> doc ca 'không trăm'."""
        h, r = divmod(n, 100)
        if h == 0 and not full:
            return self._two(r, False)
        parts = [DIGITS[h] + " trăm"]
        if r:
            parts.append(self._two(r, True))
        return " ".join(parts)

    def integer(self, n):
        n = int(n)
        if n < 0:
            return "âm " + self.integer(-n)
        if n < 10:
            return DIGITS[n]
        if n >= 10 ** 15:
            return self.digits(str(n))
        units = ["", self.thousand, "triệu", "tỷ", self.thousand + " tỷ"]
        groups = []
        while n > 0:
            groups.append(n % 1000)
            n //= 1000
        words = []
        top = len(groups) - 1
        for i in range(top, -1, -1):
            g = groups[i]
            if g == 0:
                continue
            words.append(self._three(g, i != top))
            if units[i]:
                words.append(units[i])
        return " ".join(w for w in words if w)

    def digits(self, s):
        return " ".join(DIGITS[int(c)] for c in s if c.isdigit())

    def decimal(self, int_part, frac, sep_word="phẩy"):
        out = self.integer(int(int_part)) + " " + sep_word + " "
        frac = frac.rstrip("0") or "0"
        if len(frac) <= 2 and not frac.startswith("0"):
            out += self.integer(int(frac))
        else:
            out += self.digits(frac)
        return out


UNITS = {
    "km/h": "ki lô mét trên giờ", "kmh": "ki lô mét trên giờ",
    "km²": "ki lô mét vuông", "km2": "ki lô mét vuông",
    "m²": "mét vuông", "m2": "mét vuông", "m³": "mét khối", "m3": "mét khối",
    "cm²": "xăng ti mét vuông", "cm2": "xăng ti mét vuông",
    "km": "ki lô mét", "cm": "xăng ti mét", "mm": "mi li mét", "m": "mét",
    "kg": "ki lô gam", "mg": "mi li gam", "g": "gam", "gr": "gam",
    "ml": "mi li lít", "lít": "lít",
    "kw": "ki lô oát", "kwh": "ki lô oát giờ", "w": "oát", "v": "vôn",
    "gb": "gi ga bai", "mb": "mê ga bai", "tb": "tê ra bai", "ghz": "gi ga héc",
    "%": "phần trăm", "°c": "độ xê", "°": "độ",
    "đ": "đồng", "vnđ": "đồng", "vnd": "đồng", "đồng": "đồng",
    "usd": "đô la", "$": "đô la",
    "k": "nghìn", "tr": "triệu", "củ": "củ", "tỷ": "tỷ", "tỉ": "tỷ",
    "h": "giờ", "p": "phút", "s": "giây",
    "inch": "inch", "in": "inch",
    "px": "pixel", "fps": "khung hình trên giây", "hz": "héc", "mah": "mi li ampe giờ", "dB": "đề xi ben",
}

DEFAULT_DICTIONARY = [
    {"from": "TP.HCM", "to": "Thành phố Hồ Chí Minh"},
    {"from": "TPHCM", "to": "Thành phố Hồ Chí Minh"},
    {"from": "HCM", "to": "Hồ Chí Minh"},
    {"from": "VN", "to": "Việt Nam"},
    {"from": "ko", "to": "không"},
    {"from": "k0", "to": "không"},
    {"from": "vs", "to": "với"},
    {"from": "Freeship", "to": "Phờ ri síp"},
]

_WORD = r"[0-9A-Za-zÀ-ỹđĐ]"


def apply_dictionary(text, entries):
    """Thay the tu/cum tu theo tu dien (khong phan biet hoa thuong, nguyen tu)."""
    items = []
    for e in entries or []:
        src = (e.get("from") or "").strip()
        dst = e.get("to") or ""
        if src:
            items.append((src, dst))
    # cum dai truoc de tranh thay mot phan
    items.sort(key=lambda x: -len(x[0]))
    for src, dst in items:
        pat = re.compile(r"(?<!" + _WORD + r")" + re.escape(src) + r"(?!" + _WORD + r")", re.IGNORECASE)
        text = pat.sub(lambda m, d=dst: d, text)
    return text


def normalize_vi(text, thousand="nghìn", odd="lẻ"):
    r = Reader(thousand, odd)
    t = text

    # Ty le khung hinh: 9:16, 16:9, 4:3 (khong phai gio) -> "chín trên mười sáu"
    def _ratio(m):
        return f"{m.group(1) or ''}{r.integer(int(m.group(2)))} trên {r.integer(int(m.group(3)))}"

    t = re.sub(r"((?:[Tt][ỉỷ] lệ|[Kk]hung hình|[Kk]hung|[Rr]atio|[Mm]àn hình|[Đđ]ịnh dạng|[Vv]ideo|[Dd]ọc|[Nn]gang)\s+)?"
               r"(?<![\d:])(1|2|3|4|5|9|16|21)\s?:\s?(1|2|3|4|5|9|16)(?![\d:])",
               lambda m: _ratio(m) if (m.group(1) or (m.group(2), m.group(3)) in
                                       {("16", "9"), ("9", "16"), ("4", "3"), ("3", "4"), ("1", "1"), ("21", "9"),
                                        ("4", "5"), ("5", "4"), ("2", "3"), ("3", "2")}) and not re.search(
                   r"(lúc|vào|từ|giờ|đến|hẹn|khoảng)\s*$", t[:m.start()], re.I) else m.group(0), t)

    # Kich thuoc: 2000×1000px, 1m8 x 2m, 60x120cm -> "nhân"
    t = re.sub(r"(?<=[\dm²])\s*[×xX*]\s*(?=\d)", " nhân ", t)

    # Tong dai 1800/1900: doc tung so
    t = re.sub(r"(?<![\d.,])(1[89]00)[ .\-]?(\d{3,4})(?:[ .\-]?(\d{2,4}))?(?![\d.,])",
               lambda m: r.digits(re.sub(r"\D", "", m.group(0))), t)

    # Ma san pham: chu IN HOA + so (RTX 3060, GTX 1650, MSI B550) -> doc tung so
    t = re.sub(r"(?<![\w])([A-Z]{2,5})\s+(\d{3,5})(?![\w.,])", lambda m: f"{m.group(1)} {r.digits(m.group(2))}", t)

    # Ngay thang nam: 12/03/2026, 12-3-2026
    def _date3(m):
        pre, d, mo, y = m.group(1), int(m.group(2)), int(m.group(3)), m.group(4)
        if not (1 <= d <= 31 and 1 <= mo <= 12):
            return m.group(0)
        mo_w = "tư" if mo == 4 else r.integer(mo)
        return f"{pre or 'ngày '}{r.integer(d)} tháng {mo_w} năm {r.integer(int(y))}"

    t = re.sub(r"((?:[Nn]gày)\s+)?(?<![\d/])(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})(?![\d/])", _date3, t)

    # thang/nam: 03/2026
    def _monthyear(m):
        mo = int(m.group(1))
        if not 1 <= mo <= 12:
            return m.group(0)
        mo_w = "tư" if mo == 4 else r.integer(mo)
        return f"tháng {mo_w} năm {r.integer(int(m.group(2)))}"

    t = re.sub(r"(?<![\d/])(\d{1,2})/(\d{4})(?![\d/])", _monthyear, t)

    # ngay/thang sau chu "ngày": ngày 12/3
    def _daymonth(m):
        d, mo = int(m.group(2)), int(m.group(3))
        if not (1 <= d <= 31 and 1 <= mo <= 12):
            return m.group(0)
        mo_w = "tư" if mo == 4 else r.integer(mo)
        return f"{m.group(1)} {r.integer(d)} tháng {mo_w}"

    t = re.sub(r"([Nn]gày)\s+(\d{1,2})/(\d{1,2})(?![\d/])", _daymonth, t)

    # Khoang: 3-5, 8:00 - 21:30  -> "ba đến năm"
    t = re.sub(r"(?<=\d)\s*[-–]\s*(?=\d)", " đến ", t)

    # Kich thuoc kieu 1m6, 1m75 -> một mét sáu
    t = re.sub(r"(?<![\w.,])(\d+)m(\d{1,2})(?![\w])",
               lambda m: f"{r.integer(int(m.group(1)))} mét {r.integer(int(m.group(2)))}", t)

    # Gio: 14h30, 8h, 8:30, 08:30:15
    def _hm(m):
        h, mi = int(m.group(1)), m.group(2)
        if h > 24:
            return m.group(0)
        s = f"{r.integer(h)} giờ"
        if mi and int(mi) > 0:
            s += f" {r.integer(int(mi))} phút" if len(mi) == 2 else f" {r.integer(int(mi))}"
        return s

    t = re.sub(r"(?<![\d:])(\d{1,2})h(\d{2})?(?![\w])", _hm, t)

    def _clock(m):
        h, mi, sec = int(m.group(1)), int(m.group(2)), m.group(3)
        if h > 24 or mi > 59:
            return m.group(0)
        s = f"{r.integer(h)} giờ"
        if mi:
            s += f" {r.integer(mi)} phút"
        if sec and int(sec) > 0:
            s += f" {r.integer(int(sec))} giây"
        return s

    t = re.sub(r"(?<![\d:])(\d{1,2}):(\d{2})(?::(\d{2}))?(?![\d:])", _clock, t)

    # So dien thoai: 0901 234 567, 0901.234.567, +84 901...
    def _phone(m):
        raw = m.group(0)
        digs = re.sub(r"\D", "", raw)
        lead = "cộng " if raw.strip().startswith("+") else ""
        return lead + r.digits(digs)

    t = re.sub(r"(?<![\d.,])(?:\+84|0)\d{2,3}[ .\-]?\d{3}[ .\-]?\d{3,4}(?![\d.,])", _phone, t)

    # Thu tu: thứ 4 -> thứ tư, thứ 1 -> thứ nhất
    def _ordinal(m):
        n = int(m.group(2))
        w = {1: "nhất", 4: "tư"}.get(n) or r.integer(n)
        return f"{m.group(1)} {w}"

    t = re.sub(r"([Tt]hứ)\s+(\d{1,2})(?!\d)", _ordinal, t)


    # So co don vi / tien te / phan tram
    unit_keys = sorted(UNITS, key=len, reverse=True)
    unit_re = "|".join(re.escape(u) for u in unit_keys)
    num_re = r"(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d+))?"

    def _num_unit(m):
        ip, fp, unit = m.group(1), m.group(2), m.group(3)
        ip_clean = ip.replace(".", "")
        if fp:
            words = r.decimal(ip_clean, fp)
        else:
            words = r.integer(int(ip_clean))
        uw = UNITS.get(unit.lower(), UNITS.get(unit, unit))
        if unit.lower() == "k":
            uw = r.thousand
        return f"{words} {uw}"

    t = re.sub(r"(?<![\w.,])" + num_re + r"\s?(" + unit_re + r")(?![\w])", _num_unit, t, flags=re.IGNORECASE)

    # $100 -> một trăm đô la
    t = re.sub(r"\$\s?(\d+(?:[.,]\d+)?)", lambda m: _plain_number(r, m.group(1)) + " đô la", t)

    # Con lai: so thuong
    def _num(m):
        return _plain_number(r, m.group(0))

    t = re.sub(r"(?<![\w])\d{1,3}(?:\.\d{3})+(?:,\d+)?(?![\w])|(?<![\w])\d+(?:[.,]\d+)?(?![\w])", _num, t)

    # Ma co chu + so (ATT98): tach de doc ro so
    def _code(m):
        letters, num = m.group(1), m.group(2)
        num_w = r.digits(num) if len(num) > 3 or num.startswith("0") else r.integer(int(num))
        return f"{letters} {num_w}"

    t = re.sub(r"(?<![\w])([A-Za-zÀ-ỹđĐ]{1,6})(\d+)(?![\w])", _code, t)

    t = re.sub(r"[ \t]{2,}", " ", t)
    return t


def _plain_number(r, s):
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?", s):
        ip, _, fp = s.partition(",")
        ip = ip.replace(".", "")
        return r.decimal(ip, fp) if fp else r.integer(int(ip))
    if "," in s:
        ip, fp = s.split(",", 1)
        if re.fullmatch(r"\d{1,3}", ip) and re.fullmatch(r"\d{3}", fp) and len(s) > 5:
            return r.integer(int(ip + fp))
        return r.decimal(ip, fp)
    if "." in s:
        ip, fp = s.split(".", 1)
        return r.decimal(ip, fp, "chấm")
    if len(s) > 1 and s.startswith("0"):
        return r.digits(s)
    return r.integer(int(s))


_SYL = re.compile(r"^(ngh|ng|nh|ch|gh|gi|kh|ph|qu|th|tr|[bcdghklmnprstvx])?([aeiouy]{1,3})(ch|nh|ng|[cmnpt])?$")
_CAPS_WORD = re.compile(r"[A-Za-zÀ-ỹđĐ]+")


def _base(w):
    import unicodedata
    w = w.lower().replace("đ", "d")
    return "".join(c for c in unicodedata.normalize("NFD", w) if not unicodedata.combining(c))


def fix_caps(text):
    """Cau viet IN HOA (VD: HANH TRINH GIAO HANG...) -> chu thuong de AI doc thanh tu,
    khong danh van tung chu cai. Giu nguyen chu viet tat (TV, HCM, BIDV...)."""
    words = list(_CAPS_WORD.finditer(text))
    if not words:
        return text

    def caps(w):
        return len(w) >= 2 and w.isupper()

    def syl(w):
        return caps(w) and bool(_SYL.match(_base(w)))

    def readable(w):
        """Tu ngoai (SALE, SOFA, SHOWROOM, COMBO) doc duoc nhu 1 tu; BIDV, HCM thi khong."""
        b = _base(w)
        if len(b) < 3 or not re.search(r"[aeiouy]", b):
            return False
        cl = re.findall(r"[^aeiouy]+", b)
        if any(len(c) > 2 for c in cl):
            return False
        tail = re.search(r"[^aeiouy]+$", b)
        return not tail or len(tail.group()) == 1 or tail.group() in ("ng", "nh", "ch", "st", "nt", "nd", "rt", "rd", "ck", "ll", "ss", "th", "sh", "ks", "ts", "ns", "rs", "rk", "lt", "ft", "pt", "ct", "mp", "nk", "sk", "rm", "rn", "lm")

    ok = [syl(m.group()) for m in words]
    # Trong cum chu IN HOA (>= 2 tu lien nhau), tu ngoai doc duoc va chu cai don co dau cung chuyen thuong
    for i, m in enumerate(words):
        w = m.group()
        if ok[i]:
            continue
        nb = [j for j in (i - 1, i + 1) if 0 <= j < len(words) and syl(words[j].group())
              and "\n" not in text[min(m.end(), words[j].end()):max(m.start(), words[j].start())]]
        if not nb:
            continue
        if caps(w) and readable(w):
            ok[i] = True
        elif len(w) == 1 and w.isupper() and ord(w) > 127:
            ok[i] = True
    out, last = [], 0
    for i, m in enumerate(words):
        w = m.group()
        if not ok[i]:
            continue
        nonascii = any(ord(c) > 127 for c in w) or len(w) == 1 or not _SYL.match(_base(w))
        def near(j):
            if not (0 <= j < len(words)) or not caps(words[j].group()):
                return False
            a, b = (words[j].end(), m.start()) if j < i else (m.end(), words[j].start())
            return "\n" not in text[a:b]
        if not (nonascii or near(i - 1) or near(i + 1)):
            continue  # tu ASCII dung mot minh (AI, VIP...) -> coi la viet tat
        low = w.lower()
        before = text[:m.start()].rstrip()
        if not before or before[-1] in ".!?:\n":
            low = low[:1].upper() + low[1:]
        out.append(text[last:m.start()])
        out.append(low)
        last = m.end()
    out.append(text[last:])
    return "".join(out)


def prepare_text(text, settings, dictionary, normalize=True, language="vi"):
    t = (text or "").replace("\r\n", "\n").strip()
    # Giu nguyen the dieu khien trong ngoac vuong: [laughter], [B EY1 S]...
    parts = re.split(r"(\[[^\]\n]{1,40}\])", t)
    out = []
    for i, p in enumerate(parts):
        if i % 2 == 1:
            out.append(p)
            continue
        p = apply_dictionary(p, dictionary)
        if language in ("vi", "", None):
            p = fix_caps(p)
        if normalize and (language in ("vi", "", None)):
            p = normalize_vi(p, settings.get("thousand", "nghìn"), settings.get("odd", "lẻ"))
        out.append(p)
    return "".join(out)


if __name__ == "__main__":
    samples = [
        "Giá chỉ 12.500.000đ, giảm 15% còn 10,5tr. Gọi 0901 234 567 trước 17h30 ngày 12/3/2026.",
        "Bộ bàn ăn ATT98 dài 1m6, nặng 45kg, bảo hành 24 tháng. Thứ 4 và thứ 2.",
        "Năm 2026 có 365 ngày, 1005 người, 21 cái ghế, 105 bàn, 1.000.050 đồng, 3,14 và 2.5.",
        "Mở cửa 8:00 - 21:30, số lượng 3-5 chiếc. Giá 500k, $20. TP.HCM, ko phí ship.",
    ]
    for s in samples:
        print(prepare_text(s, {}, DEFAULT_DICTIONARY))

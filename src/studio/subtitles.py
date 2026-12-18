"""Phu de kieu CapCut: moi cue 1 dong ngan (<= ~33 ky tu), ngat theo cum nghia,
khong tach ten rieng / tu ghep, moc thoi gian bam theo cho ngat hoi trong giong doc."""
import re

import numpy as np

# Tu ghep hay gap (khong ngat giua 2 tieng nay)
COMPOUND_PAIRS = set()
for line in """hạnh phúc|nhân viên|khách hàng|sản phẩm|gia đình|phòng khách|phòng ngủ|phòng bếp|nội thất|cửa hàng|giao hàng|bàn ăn|bàn trà|bàn làm|làm việc|ghế sofa|tủ bếp|tủ quần|quần áo|giường ngủ|đệm mút|khung gỗ|gỗ sồi|gỗ óc|óc chó|da thật|chất lượng|giá cả|giá trị|ưu đãi|khuyến mãi|miễn phí|bảo hành|vận chuyển|lắp đặt|tư vấn|thiết kế|không gian|sang trọng|hiện đại|tinh tế|ấm cúng|thoải mái|tiện nghi|rộng rãi|chắc chắn|bền bỉ|êm ái|mềm mại|cao cấp|anh chị|cô chú|bộ sofa|về chơi|chỗ ngồi|ghé thăm|ông bà|bố mẹ|vợ chồng|con cái|con cháu|bạn bè|anh em|chị em|cả nhà|mọi người|quý khách|hôm nay|ngày mai|hôm qua|cuối tuần|buổi sáng|buổi chiều|buổi tối|hằng ngày|năm nay|tháng này|trung tâm|thành phố|việt nam|hà nội|việt kiều|bình dương|cần thơ|an giang|kiên giang|sóc trăng|bến tre|thế hệ|đồng hành|tin tưởng|hài lòng|ưng ý|lựa chọn|trải nghiệm|mua sắm|nhiệt tình|chu đáo|cẩn thận|sạch sẽ|đẹp mắt|hoàn hảo|tuyệt vời|đặc biệt|nổi bật|phù hợp|đầy đủ|nhanh chóng|dễ dàng|an toàn|màu sắc|kích thước|chất liệu|mẫu mã|phong cách|xu hướng|đẳng cấp|thương hiệu|uy tín|sofa góc|chữ l|mặt đá|bàn giao|bố trí|sắp xếp|kiểm tra|xuất phát|phối hợp|có mặt|vệ sinh|tiến hành|nhận hàng|chọn mua|hỗ trợ|lo lắng|công ty|điện thoại|mét vuông|phần trăm|triệu đồng|nghìn đồng|tặng kèm|đi kèm|bàn đá|mặt bàn|ghé thăm|ghé showroom|mua hàng|đặt hàng|nhận quà""".split("|"):
    a, b = line.split(" ", 1)
    COMPOUND_PAIRS.add((a, b))

# Uu tien ngat TRUOC cac tu noi nay
BREAK_BEFORE = {"và", "nhưng", "rồi", "để", "cho", "với", "khi", "vì", "nên", "mà", "thì", "hay", "hoặc", "cùng",
                "từ", "đến", "tại", "ở", "của", "như", "nếu", "sau", "trước", "trong", "bằng", "giúp", "đã", "sẽ",
                "đang", "vừa", "lại", "còn", "chỉ", "luôn", "rất"}
# Khong ngat NGAY SAU cac tu nay (chung di lien voi tu sau: "một | bộ", "bộ | sofa", "cô | Hà")
NO_BREAK_AFTER = {"một", "các", "những", "bộ", "chiếc", "cái", "mỗi", "từng", "rất", "đã", "sẽ", "đang", "được", "bị",
                  "cô", "anh", "chị", "ông", "bà", "em", "chú", "bác", "nhà", "tại", "ở", "của", "về", "đến", "cho",
                  "với", "và", "là", "có", "không", "chưa", "hơn", "nhất", "thật", "quá", "bạn", "khoảng", "gần", "hơn",
                  "mua", "chọn", "đi", "lên", "xuống", "vào", "ra", "thêm", "mới", "nơi", "sự", "niềm", "việc"}
_UNITS = {"phút", "giây", "giờ", "ngày", "tháng", "năm", "tuần", "m²", "m2", "m", "cm", "mm", "mét", "người", "bộ",
          "chiếc", "cái", "triệu", "nghìn", "ngàn", "tỷ", "đồng", "k", "lần", "tầng", "phòng", "mẫu", "món", "kg", "gói",
          "thế", "khách", "cửa", "sản", "xe", "anh", "nhân"}
_PUNCT_END = re.compile(r"[,.;:!?…]$")
_TAG = re.compile(r"\[[^\[\]\n]{1,30}\]")


def _plain(w):
    return re.sub(r"[^\w]", "", w.lower())


def _brk_cost(prev, nxt):
    """Chi phi ngat dong giua 2 tu (thap = cho ngat tu nhien)."""
    if _PUNCT_END.search(prev):
        return 0.0
    pa, pb = _plain(prev), _plain(nxt)
    c = 20.0
    if pb in BREAK_BEFORE:
        c = 6.0
    if pa in NO_BREAK_AFTER:
        c += 60.0
    if (pa, pb) in COMPOUND_PAIRS:
        c += 200.0
    # ten rieng: 2 tu viet hoa lien nhau (Tân Á, Bình Dương, Nội Thất)
    if prev[:1].isupper() and nxt[:1].isupper():
        c += 150.0
    if re.fullmatch(r"\d[\d.,]*", pa) and pb in _UNITS:  # "30 | phút", "20 | m²"
        c += 120.0
    if re.match(r"\d", pb):  # "cửa hàng | 1", "giảm | 50%": so di lien voi tu dung truoc
        c += 150.0
    return c


def split_lines(text, maxc=33, hard=36):
    """Chia 1 cau thanh cac dong ngan. Tra ve list chuoi."""
    text = re.sub(r"\s+", " ", _TAG.sub(" ", text or "")).strip()
    if not text:
        return []
    if len(text) <= maxc or (len(text) <= hard and _PUNCT_END.search(text)):
        return [text]
    toks = text.split(" ")
    n = len(toks)

    def length(i, j):
        return sum(len(t) for t in toks[i:j]) + (j - i - 1)

    def brk_cost(k):  # ngat giua toks[k-1] va toks[k]
        return _brk_cost(toks[k - 1], toks[k])

    INF = float("inf")
    best = [INF] * (n + 1)
    back = [0] * (n + 1)
    best[0] = 0.0
    for j in range(1, n + 1):
        for i in range(j - 1, -1, -1):
            L = length(i, j)
            lim = hard if _PUNCT_END.search(toks[j - 1]) else maxc
            if L > lim and j - i > 1:
                break
            c = best[i] + 100.0  # moi dong them
            if j < n:
                c += brk_cost(j)
            if L < 10 and n > 3:
                c += 40.0
            c += ((maxc - min(L, maxc)) ** 2) * 0.03
            if c < best[j]:
                best[j], back[j] = c, i
    out, j = [], n
    while j > 0:
        i = back[j]
        out.append(" ".join(toks[i:j]))
        j = i
    return out[::-1]


def _syl(s):
    return max(1, len(re.findall(r"[^\W_]+", s)))


def _pauses(w, sr, a, b, min_gap=0.08):
    """Tim cac cho ngat hoi (giua khoang lang) trong doan [a,b] giay. Tra ve list thoi diem (giay)."""
    if w is None:
        return []
    x = np.asarray(w[int(a * sr):int(b * sr)], dtype=np.float64)
    hop = max(1, int(sr * 0.01))
    n = len(x) // hop
    if n < 10:
        return []
    e = np.sqrt((x[: n * hop].reshape(n, hop) ** 2).mean(axis=1) + 1e-12)
    thr = max(np.percentile(e, 90) * 0.06, 1e-4)
    sil = e < thr
    out, run = [], 0
    for i in range(n):
        if sil[i]:
            run += 1
        else:
            if run * 0.01 >= min_gap:
                out.append(a + (i - run / 2) * 0.01)
            run = 0
    return out


def sentence_cues(text, start, end, wav=None, sr=24000, maxc=33, prefix=""):
    """Chia 1 cau [start,end] thanh cac cue 1 dong; thoi diem chia ty le theo so tieng, bam vao cho ngat hoi gan nhat."""
    lines = split_lines(text, maxc)
    if not lines:
        return []
    if prefix:
        lines[0] = f"{prefix}{lines[0]}"
    if len(lines) == 1:
        return [(start, end, lines[0])]
    total = sum(_syl(l) for l in lines)
    dur = max(0.01, end - start)
    gaps = _pauses(wav, sr, start, end) if wav is not None else []
    cut, acc, out, t0 = [], 0, [], start
    for l in lines[:-1]:
        acc += _syl(l)
        t = start + dur * acc / total
        near = [g for g in gaps if abs(g - t) <= 0.35]
        if near:
            t = min(near, key=lambda g: abs(g - t))
        cut.append(t)
    times = [start] + cut + [end]
    for k, l in enumerate(lines):
        a, b = times[k], times[k + 1]
        if b - a < 0.25:  # qua ngan: noi voi dong truoc
            b = a + 0.25
        out.append((a, min(b, end), l))
    return out


def _t_srt(t):
    ms = int(round(max(0, t) * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _t_vtt(t):
    return _t_srt(t).replace(",", ".")


def _t_ass(t):
    cs = int(round(max(0, t) * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def render(cues, fmt="srt"):
    cues = [(a, b, t) for a, b, t in cues if t.strip()]
    if fmt == "vtt":
        body = "\n".join(f"{_t_vtt(a)} --> {_t_vtt(b)}\n{t}\n" for a, b, t in cues)
        return "WEBVTT\n\n" + body
    if fmt == "ass":
        head = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\nWrapStyle: 2\n\n"
                "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
                "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
                "MarginL, MarginR, MarginV, Encoding\n"
                "Style: Default,Arial,72,&H000FC7F4,&H000000FF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,4,2,2,60,60,420,1\n\n"
                "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
        return head + "\n".join(f"Dialogue: 0,{_t_ass(a)},{_t_ass(b)},Default,,0,0,0,,{t}" for a, b, t in cues) + "\n"
    return "\n".join(f"{k}\n{_t_srt(a)} --> {_t_srt(b)}\n{t}\n" for k, (a, b, t) in enumerate(cues, 1))


# ---------------------------------------------------------------------------
# Phu de theo moc thoi gian TUNG CHU (giong cam xuc): khop loi thoai voi chu Whisper nghe duoc
# ---------------------------------------------------------------------------
def _wlen(t):
    return max(1, len(_plain(t)))


def align_times(tokens, ref, lo, hi):
    """Gan [a,b] cho tung tu trong `tokens` dua tren `ref` = [{w,a,b}] (chu da co moc thoi gian).
    Tu khop -> lay moc cua chu do; cum khong khop -> chia ty le do dai trong khoang thoi gian tuong ung.
    lo/hi: gioi han thoi gian cua doan. Tra ve list (a,b)."""
    from difflib import SequenceMatcher
    n = len(tokens)
    if not n:
        return []
    hi = max(hi, lo + 0.05)
    times = [None] * n
    ref = [r for r in ref if _plain(r["w"])]
    A = [_plain(t) for t in tokens]
    B = [_plain(r["w"]) for r in ref]

    def spread(idx, a, b):
        tot = sum(_wlen(tokens[i]) for i in idx) or 1
        t = a
        for i in idx:
            d = (b - a) * _wlen(tokens[i]) / tot
            times[i] = (t, t + d)
            t += d
    if ref:
        for tag, i1, i2, j1, j2 in SequenceMatcher(None, A, B, autojunk=False).get_opcodes():
            if tag == "equal":
                for k in range(i2 - i1):
                    times[i1 + k] = (ref[j1 + k]["a"], ref[j1 + k]["b"])
            elif tag == "replace":
                spread(range(i1, i2), ref[j1]["a"], ref[j2 - 1]["b"])
    # bo cac moc di nguoc thoi gian (Whisper khop nham sang cho khac) -> de noi suy lai
    import bisect
    for i in range(n):
        if times[i] is not None and (times[i][0] > hi or times[i][1] < lo):
            times[i] = None
    anc = [i for i in range(n) if times[i] is not None]
    # giu chuoi moc tang dan dai nhat (LIS), cac moc con lai coi nhu khong khop
    tails, tail_idx, prev_of = [], [], {}
    for i in anc:
        a = times[i][0]
        k = bisect.bisect_right(tails, a)
        if k == len(tails):
            tails.append(a)
            tail_idx.append(i)
        else:
            tails[k] = a
            tail_idx[k] = i
        prev_of[i] = tail_idx[k - 1] if k else None
    keep = set()
    i = tail_idx[-1] if tail_idx else None
    while i is not None:
        keep.add(i)
        i = prev_of[i]
    for i in anc:
        if i not in keep:
            times[i] = None
    for i in range(n - 1):                         # tu khong duoc keo dai sang tu sau
        if times[i] is not None:
            nx = next((times[k][0] for k in range(i + 1, n) if times[k] is not None), None)
            if nx is not None and times[i][1] > nx:
                times[i] = (times[i][0], max(times[i][0] + 0.02, nx))
    # cac tu chua co moc: noi suy giua 2 moc ke ben (thieu cho thi "muon" them cua tu ben canh)
    i = 0
    while i < n:
        if times[i] is not None:
            i += 1
            continue
        j = i
        while j < n and times[j] is None:
            j += 1
        idx = list(range(i, j))
        left = times[i - 1][1] if i > 0 else lo
        right = times[j][0] if j < n else hi
        if right - left < 0.12 * len(idx):
            if i > 0:
                idx = [i - 1] + idx
                left = times[i - 1][0]
            if j < n:
                idx = idx + [j]
                right = times[j][1]
            if right - left < 0.12 * len(idx):
                right = min(hi, left + 0.25 * len(idx)) if j >= n else right
                left = max(lo, right - 0.25 * len(idx)) if right - left < 0.12 * len(idx) else left
        spread(idx, left, max(right, left + 0.05))
        i = j
    out, prev = [], lo
    for a, b in times:          # don dieu, nam trong [lo, hi]
        a = min(max(a, prev, lo), hi)
        b = min(max(b, a + 0.02), hi)
        out.append((round(a, 3), round(b, 3)))
        prev = a
    return out


def _sentences(words):
    out, cur = [], []
    for w in words:
        cur.append(w)
        if re.search(r"[.!?…;]['\"”’)]*$", w["w"]):
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def _group_words(toks, n):
    """Chia 1 cau thanh cac nhom <= n tu, ngat o cho tu nhien, cac nhom deu nhau."""
    m = len(toks)
    if m <= n:
        return [m]
    INF = float("inf")
    best = [INF] * (m + 1)
    back = [0] * (m + 1)
    best[0] = 0.0
    for j in range(1, m + 1):
        for i in range(max(0, j - n), j):
            c = best[i] + 60.0 + ((n - (j - i)) ** 2) * 1.5
            c += 150.0 * sum(1 for t in toks[i:j - 1] if _PUNCT_END.search(t))   # dau phay nam giua nhom
            if j < m:
                c += _brk_cost(toks[j - 1], toks[j])
            if c < best[j]:
                best[j], back[j] = c, i
    sizes, j = [], m
    while j > 0:
        sizes.append(j - back[j])
        j = back[j]
    return sizes[::-1]


def _split_k(toks, n, kmax):
    """Chia toks thanh TOI DA kmax dong, moi dong <= n tu, ngat cho tu nhien, cac dong deu nhau."""
    m = len(toks)
    if m <= n:
        return [m]
    kmin = -(-m // n)
    INF = float("inf")
    best_all = None
    for K in range(kmin, max(kmin, kmax) + 1):
        dp = [[INF] * (m + 1) for _ in range(K + 1)]
        bk = [[0] * (m + 1) for _ in range(K + 1)]
        dp[0][0] = 0.0
        avg = m / K
        for g in range(1, K + 1):
            for j in range(1, m + 1):
                for i in range(max(0, j - n), j):
                    if dp[g - 1][i] == INF:
                        continue
                    c = dp[g - 1][i] + ((j - i) - avg) ** 2 * 4.0
                    c += 150.0 * sum(1 for t in toks[i:j - 1] if _PUNCT_END.search(t))
                    if j < m:
                        c += _brk_cost(toks[j - 1], toks[j])
                    if c < dp[g][j]:
                        dp[g][j], bk[g][j] = c, i
        cost = dp[K][m] + 40.0 * K
        if cost < INF and (best_all is None or cost < best_all[0]):
            sizes, j = [], m
            for g in range(K, 0, -1):
                i = bk[g][j]
                sizes.append(j - i)
                j = i
            best_all = (cost, sizes[::-1])
    return best_all[1] if best_all else _group_words(toks, n)


def _two_lines(toks):
    """Chia 1 cue thanh 2 dong can doi."""
    if len(toks) < 2:
        return [" ".join(toks)]
    tot = len(" ".join(toks))
    best, bk = None, 1
    for k in range(1, len(toks)):
        l1 = len(" ".join(toks[:k]))
        c = abs(l1 - (tot - l1 - 1)) * 2.0 + _brk_cost(toks[k - 1], toks[k])
        if best is None or c < best:
            best, bk = c, k
    return [" ".join(toks[:bk]), " ".join(toks[bk:])]


def word_cues(words, mode="line1", n=7, maxc=None):
    """words = [{w,a,b}] (theo dung loi goc). mode: line1/line2/line3 = toi da 1/2/3 dong moi lan hien,
    n = so tu toi da MOI DONG. Tra ve [(a, b, text)]."""
    n = max(1, min(30, int(n or 7)))
    k_lines = {"line1": 1, "line2": 2, "line3": 3}.get(mode, 1)
    groups = []                                  # [(cac tu, text)]
    for sent in _sentences(words):
        toks = [w["w"] for w in sent]
        lines, k = [], 0                                     # 1) chia cau thanh cac dong tu nhien <= n tu
        for sz in _group_words(toks, n):
            lines.append((sent[k:k + sz], " ".join(toks[k:k + sz])))
            k += sz
        L = len(lines)                                       # 2) ghep deu cac dong thanh tung lan hien <= k_lines dong
        C = -(-L // k_lines)
        base, extra = divmod(L, C)
        j = 0
        for c in range(C):
            sz = base + (1 if c < extra else 0)
            chunk = lines[j:j + sz]
            j += sz
            groups.append(([w for part, _ in chunk for w in part], "\n".join(t for _, t in chunk)))
    cues = []
    for part, txt in groups:
        cues.append([part[0]["a"], part[-1]["b"], txt])
    MIN = 0.4
    for i, c in enumerate(cues):                 # khong chong nhau, khong nhap nhay, hien du lau de doc, khong mat cau nao
        if i:
            c[0] = max(c[0], cues[i - 1][1])
        c[1] = max(c[1], c[0] + MIN)
        nxt = cues[i + 1][0] if i + 1 < len(cues) else None
        if nxt is None:
            c[1] += 0.3
        elif nxt - c[1] < 0.35:
            c[1] = max(nxt, c[1])
        else:
            c[1] = min(c[1] + 0.3, nxt)
    return [(round(a, 3), round(b, 3), t) for a, b, t in cues]


MIME = {"srt": "application/x-subrip", "vtt": "text/vtt", "ass": "text/x-ssa"}

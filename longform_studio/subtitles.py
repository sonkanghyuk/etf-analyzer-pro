"""자막 나누기(바이블 §6) + ASS(고정 폭 라운드 바, 흰 글자 + 검은 테두리)·SRT 쓰기.

단어 = {"s": 시작초, "e": 끝초, "w": "어절"}; 문장 = 단어 리스트.
"""
from __future__ import annotations

import math
import re

from .brand import ass_font, brand

UNIT = re.compile(r"^(%|%p|퍼센트|포인트|달러|원|원대|억|조|만|천|배|주|bp|개|위|년|월|일|분기|선|대)")
NUM_END = re.compile(r"[\d.,]$")
JOINED = [("S&P", r"^500"), ("나스닥", r"^100"), ("다우", r"^존스"), ("러셀", r"^2000")]
# 끊는 자리 점수(+ 끊기 좋음, - 붙임). 레퍼런스 자막 615문장의 끊긴 자리 통계를 말 종류별로 묶은 값
END_SCORE = [(re.compile(p), v) for p, v in (
    (r"(니까|는데|은데|인데|텐데|던데|다면|라면|지만|면서|더니|아니라)$", 3.0),
    (r"(고요|구요|데요|거든요|잖아요|까요|네요|세요|죠|해요|예요|에요|아요|어요|와요|워요|면요|는요|은요|니다)$", 3.0),      # 말로 풀어 하는 방송의 말끝
    (r"[했었았였됐있없갔왔났겠]고$", 2.4), (r"([았었였했됐왔갔났졌켰겠한된는있없]다|[가-힣]냐|구나)$", 2.2),      # 마침표 없는 문장 끝
    (r"(날|뒤|후)$", 1.0), (r"[!?]$", 2.0), (r"(면|때|때문에|때는)$", 2.0),
    (r"(어서|아서|라서|려서|해서|워서|와서|서)$", 1.6), (r"(만|는지|은지|라도|해도|되자|도록|더라도)$", 1.5), (r"(고|며)$", 1.2),
    (r"^(수|그|이|저|각|약|총|더|또|및|잘|못|안|꽤|곧|한|두|세|네|몇|첫|전|현)$", -2.6),
    (r"(하는|되는|있는|없는|라는|다는|이런|그런|저런|어떤|모든|다른|새로운|무려|가장|크게|다시|함께|바로|더욱|아주|매우|너무|아직|이미|계속|직접|먼저|약간|조금|낮은|높은|좋은|작은|많은|적은|같은|넓은)$", -1.8),
    (r"(%|년|월|일|원|달러|억|조|배|주|개|명|위)$", -1.6), (r"[한할될된던인킨린낸운른큰진친]$", -1.3), (r"의$", -1.2),
    (r"(히|게|어|아)$", -1.0), (r"[은는을를이가]$", -0.2), (r"(에|로|도|와|과|에서|부터|까지)$", 0.1), (r"[가-힣A-Za-z0-9]$", -1.3))]
NEXT_SCORE = [(re.compile(p), v) for p, v in (
    (r"^아니", -2.4),
    (r"^(있|수$|수도|수가|수는|때|거[^래대]|것|건$|게$|걸$|겁|않|없|되|될|됩|됐|된|받|많|보[^유험통합장안수]|합니|하[고는면며]$|했)", -1.6),
    (r"^(정도|동안|대비|대한|대해|때문|이상|이하|만큼|처럼|중에|중$|번째|이후|이전|위해|따라|통해|가능성|좋|높|낮|안$|못$|적)", -1.0),
    (r"^(그리고|그런데|그래서|그러나|하지만|반면|특히|결국|심지어|오히려|여전히|다행히|상당히|즉|또한|추가로|올해|내년|지난|이번|현재|지금|총$|그$|몇$|약$)", 1.2))]


VALUE_END, NEW_LABEL = re.compile(r"\d(대|개|명|주|배|%|원|달러|만원|억원|조원)$"), re.compile(r"^\d+(시간|년|월|분기|분|일|위)")


def break_score(prev: str, nxt: str) -> float:
    """prev | nxt 사이를 끊기 좋은 정도."""
    core = prev.rstrip(",")
    v = next((s for r, s in END_SCORE if r.search(core)), 0.0) + (0.8 if core != prev else 0.0)
    if VALUE_END.search(core) and NEW_LABEL.match(nxt):          # 1시간에 24대 | 8시간에 192대
        v = 1.5
    return v + 0.7 * next((s for r, s in NEXT_SCORE if r.search(nxt)), 0.0)


FILLERS = {"어", "음", "어어", "음음", "으음", "엄"}
SOFT_FILLERS = {"아", "그", "에", "뭐", "이제", "인제", "막"}       # 말을 고르느라 뜸 들일 때만(뒤에 쉼) 군말로 본다


def is_filler(words: list[dict], i: int) -> bool:
    w = words[i]["w"].strip(",. …")
    if w in FILLERS:
        return True
    return w in SOFT_FILLERS and (words[i]["w"].rstrip()[-1:] in ",…" or i + 1 < len(words) and words[i + 1]["s"] - words[i]["e"] > 0.15)


BREAK_WEIGHT, CHUNK_COST, SHORT, LONG = 1.0, 1.0, 7.0, 8.0      # 레퍼런스 분할과 가장 잘 맞는 값


def _len(tokens: list[str]) -> int:
    return len(" ".join(tokens))


BIG_NUM, NUM_REST = re.compile(r"\d[조억만천백]+$"), re.compile(r"^(\d|원|여)")      # 1억 4,550만원, 1,280만 원
AUX_AFTER_GO = re.compile(r"^(있|없|싶|계시|계신|계셨)")
AUX_AFTER_EO = re.compile(r"^(보|봐|봤|볼|주|줘|준|줄|드리|드릴|드립|두|둔|둘|놓|버리|버린|있|오|와|온|가|간|갈)")


def can_break(prev: str, nxt: str) -> bool:
    if NUM_END.search(prev) and UNIT.match(nxt) or BIG_NUM.search(prev) and NUM_REST.match(nxt):
        return False
    p = prev.rstrip(",")
    if p == prev and p.endswith("고") and AUX_AFTER_GO.match(nxt):      # 보유하고 있는
        return False
    if p == prev and re.search(r"(어|아|여|해|워|와|봐|겨|져|쳐|켜|려)$", p) and AUX_AFTER_EO.match(nxt):  # 눈여겨 볼
        return False
    for a, b in JOINED:
        if prev.endswith(a) and re.match(b, nxt):
            return False
    return True


def split_sentence(tokens: list[str], max_chars: int | None = None, gaps: list[float] | None = None,
                   times: list[tuple[float, float]] | None = None, rules: dict | None = None) -> list[tuple[int, int]]:
    """토큰 인덱스 구간 [(i, j), ...]. 한 줄 길이가 ideal에 가깝고, 말이 끊기는 자리에서 나뉘는 조합을 고른다.
    gaps[j] = j번째 단어 앞의 쉼(초). 숨 쉬는 자리에서 끊기 쉽게 한다. times = 단어별 (시작, 끝): 너무 짧게 스치는 줄을 피한다."""
    r = rules or brand()["subtitle_rules"]
    mx, ideal = max_chars or r["max_chars"], r["ideal_chars"]
    n = len(tokens)
    if n == 0:
        return []
    INF = float("inf")
    dp, back, L = [INF] * (n + 1), [0] * (n + 1), [0]
    dp[0] = 0.0
    for w in tokens:
        L.append(L[-1] + len(w) + 1)
    for j in range(1, n + 1):
        if j < n and not can_break(tokens[j - 1], tokens[j]):
            continue
        gain = 0.0
        if j < n:
            gain = BREAK_WEIGHT * break_score(tokens[j - 1], tokens[j]) + (2.5 * min(1.0, gaps[j] / 0.3) if gaps else 0.0)
        for i in range(j - 1, -1, -1):
            ln = L[j] - L[i] - 1
            if ln > mx and j - i > 1:
                break
            if dp[i] == INF:
                continue
            cost = CHUNK_COST + ((ln - ideal) / (SHORT if ln < ideal else LONG)) ** 2 - gain
            if times and (i > 0 or j < n):
                cost += 6 * max(0.0, 1 - (times[j - 1][1] - times[i][0]) / r["short"])
            if dp[i] + cost < dp[j]:
                dp[j], back[j] = dp[i] + cost, i
    if dp[n] == INF:  # 끊을 수 없는 긴 묶음 — 글자 수 기준으로 강제
        out, i = [], 0
        while i < n:
            j = i + 1
            while j < n and _len(tokens[i:j + 1]) <= mx:
                j += 1
            out.append((i, j))
            i = j
        return out
    out, j = [], n
    while j > 0:
        out.append((back[j], j))
        j = back[j]
    return out[::-1]


def clean_text(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"[.。,…\s]+$", "", text)      # 줄 끝의 마침표·쉼표는 뺀다(?!와 줄 가운데 쉼표는 유지)
    return text.replace("{", "(").replace("}", ")")


def make_cues(sentences: list[list[dict]], drop_fillers: bool = True, rules: dict | None = None) -> list[dict]:
    """문장(단어 목록)들 → 자막. rules = 세로 쇼츠처럼 다른 글자 수를 쓸 때(brand.yaml 값 위에 덮어쓴다)."""
    r = {**brand()["subtitle_rules"], **(rules or {})}
    cues = []
    for no, sent in enumerate(sentences):
        words = [w for k, w in enumerate(sent) if not (drop_fillers and is_filler(sent, k))]
        if not words:
            continue
        toks = [w["w"].strip() for w in words]
        gaps = [0.0] + [max(0.0, b["s"] - a["e"]) for a, b in zip(words, words[1:])]
        for i, j in split_sentence(toks, gaps=gaps, times=[(w["s"], w["e"]) for w in words], rules=r):
            cues.append({"s": words[i]["s"], "e": words[j - 1]["e"], "text": clean_text(" ".join(toks[i:j])), "no": no})
    # 말이 짧아 0.8초도 안 되는 청크는 앞 청크와 합친다(합쳐도 max_chars 이하일 때). keep_sentences 면 다른 문장과는 합치지 않는다
    merged = []
    for c in cues:
        if merged and c["e"] - c["s"] < r["min_duration"] and \
                len(merged[-1]["text"]) + 1 + len(c["text"]) <= r["max_chars"] and c["s"] - merged[-1]["e"] < 0.3 and \
                (c["no"] == merged[-1]["no"] or not r.get("keep_sentences") or c["e"] - c["s"] < r.get("flash", 0)):
            merged[-1] = {"s": merged[-1]["s"], "e": c["e"], "text": f"{merged[-1]['text']} {c['text']}", "no": c["no"]}
        else:
            merged.append(c)
    cues = [{k: v for k, v in c.items() if k != "no"} for c in merged]
    # 시작: 말보다 lead초 먼저(앞말이 끝나기 전에는 바꾸지 않는다). 끝: 다음 자막 시작까지 이어 붙인다
    starts = [max(0.0, c["s"] - r["lead"], cues[k - 1]["e"] + 0.03 if k else 0.0) for k, c in enumerate(cues)]
    starts = [min(a, c["s"]) if c["s"] > 0 else a for a, c in zip(starts, cues)]
    for k, c in enumerate(cues):
        nxt = starts[k + 1] if k + 1 < len(cues) else None
        end = c["e"] + r["tail_after_gap"]
        if nxt is not None:
            end = nxt if nxt - c["e"] <= r["hold_gap_max"] else min(end, nxt)
        if end - starts[k] < r["min_duration"]:
            end = starts[k] + r["min_duration"] if nxt is None else min(nxt, starts[k] + r["min_duration"])
        c["s"], c["e"] = round(starts[k], 3), round(max(end, starts[k] + 0.1), 3)
    return cues


def _ts(t: float, sep: str = ",", cs: bool = False) -> str:
    t = max(0.0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    if cs:
        return f"{int(h)}:{int(m):02d}:{s:05.2f}"
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d}{sep}{int(round((s % 1) * 1000)) % 1000:03d}"


def write_srt(cues: list[dict], path) -> None:
    with open(path, "w", encoding="utf-8") as f:
        for i, c in enumerate(cues, 1):
            f.write(f"{i}\n{_ts(c['s'])} --> {_ts(c['e'])}\n{c['text']}\n\n")


def bar_path(w: int, h: int, r: int) -> str:
    k = 0.5523 * r
    return (f"m {r} 0 l {w - r} 0 b {w - r + k:.1f} 0 {w} {r - k:.1f} {w} {r} l {w} {h - r} "
            f"b {w} {h - r + k:.1f} {w - r + k:.1f} {h} {w - r} {h} l {r} {h} b {r - k:.1f} {h} 0 {h - r + k:.1f} 0 {h - r} "
            f"l 0 {r} b 0 {r - k:.1f} {r - k:.1f} 0 {r} 0")


def _cut(spans: list[tuple[float, float]], holes: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """spans에서 holes를 뺀 구간."""
    for a, b in holes:
        spans = [q for s, e in spans for q in ((s, min(e, a)), (max(s, b), e)) if q[1] - q[0] > 1e-3]
    return spans


def write_ass(cues: list[dict], path, total: float | None = None, hidden: list[tuple[float, float]] = (),
              raised: list[tuple[float, float]] = (), spec: dict | None = None) -> None:
    """바는 영상 내내 떠 있고 글자만 바뀐다. hidden(로고 스팅 등)에서는 바를 끄고, raised(하단 배너)에서는 위로 올린다.
    spec = 화면 규격(canvas·subtitle_bar·subtitle)이 다른 세로 쇼츠용 값."""
    b = brand()
    cv = (spec or b)["canvas"]
    L = spec["subtitle_bar"] if spec else b["layout"]["subtitle_bar"]
    F = {**ass_font("subtitle", spec["subtitle"]["px"]), "outline": spec["subtitle"]["outline"]} if spec else ass_font("subtitle")
    w, h = L["x1"] - L["x0"], L["y1"] - L["y0"]
    total = total if total is not None else max((c["e"] for c in cues), default=1.0)
    alpha = f"{round(255 * (1 - L['opacity'])):02X}"
    cx, cy = (L["x0"] + L["x1"]) / 2, (L["y0"] + L["y1"]) / 2 + F.get("dy", 0)
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {cv['width']}
PlayResY: {cv['height']}
WrapStyle: 2
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Bar,{F['name']},20,&H{alpha}000000,&H{alpha}000000,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1
Style: Sub,{F['name']},{F['size']},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,{F['bold']},0,0,0,100,100,{F['spacing']},0,1,{F['outline']},0,5,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    path_cmd = bar_path(w, h, L["radius"])
    up = sorted(raised)
    normal = _cut([(0.0, total)], sorted(hidden) + up)
    high = _cut(up, sorted(hidden))
    with open(path, "w", encoding="utf-8") as f:
        f.write(head)
        for spans, dy in ((normal, 0), (high, -L["raise"])):
            for s, e in spans:
                f.write(f"Dialogue: 0,{_ts(s, cs=True)},{_ts(e, cs=True)},Bar,,0,0,0,,"
                        f"{{\\pos({L['x0']},{L['y0'] + dy})\\p1}}{path_cmd}{{\\p0}}\n")
        for c in cues:
            for spans, dy in ((_cut([(c["s"], c["e"])], sorted(hidden) + up), 0),
                              ([(max(c["s"], a), min(c["e"], b)) for a, b in high if min(c["e"], b) - max(c["s"], a) > 1e-3], -L["raise"])):
                for s, e in spans:
                    f.write(f"Dialogue: 1,{_ts(s, cs=True)},{_ts(e, cs=True)},Sub,,0,0,0,,{{\\pos({cx:.0f},{cy + dy:.0f})}}{c['text']}\n")

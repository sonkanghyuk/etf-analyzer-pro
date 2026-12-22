"""자막 낱말 시각을 실제 목소리에 맞추기: 음절 세기·쉼과 낱말 사이 짝짓기·핀."""
import numpy as np
import pytest

from longform_studio import align
from longform_studio.media import HOP

TEXT = ("그래서 지금 보면 GV90이 2억 3,950만원 입니다 | 다음에 니오는 1억 2천 정도 하거든요 | 그런데 배터리는 거의 똑같다고 볼 수 있습니다 | "
        "충전은 22분 걸리고요 | 스피커는 뱅앤올룹슨 25개가 들어가 있고 | 뒷좌석 냉장고도 있다 | 이게 진짜 대단하거든요 | 여러분 생각은 어떠세요").split()


@pytest.fixture
def talk():
    """'|' 마다 0.35초 쉬며 한 음절에 0.16초씩 말한 소리. (실제 시각, 자막처럼 어긋난 시각, 소리 크기)"""
    t, true, k = 1.0, [], 0
    rng = np.random.default_rng(3)
    for w in TEXT:
        if w == "|":
            t += 0.35
            continue
        d = align.syllables(w) * 0.16
        true.append({"s": t, "e": t + d, "w": w})
        t += d
    db = np.full(int((t + 1) / HOP), -70.0)
    for w in true:
        db[int(w["s"] / HOP):int(w["e"] / HOP)] = -20
    late = np.repeat(rng.uniform(-0.3, 0.3, len(true) // 3 + 1), 3)[:len(true)]          # 자막 시각은 몇 낱말씩 한꺼번에 어긋난다
    raw = [{"s": w["s"] + v, "e": w["e"] + v, "w": w["w"]} for w, v in zip(true, late)]
    return true, raw, db


def _off(words, true):
    return np.abs([a["s"] - b["s"] for a, b in zip(words, true)])


@pytest.mark.parametrize("word, n", [("1200", 3), ("GV90이", 6), ("2억", 2), ("3,950만원이고요", 11), ("HDA2", 7), ("123.5kWh의", 12), ("22분이", 5), ("10에서", 3), ("?", 1)])
def test_syllables_as_spoken(word, n):
    assert align.syllables(word) == n


def test_words_move_to_where_they_are_heard(talk):
    true, raw, db = talk
    out = align.align(raw, db, -40)
    assert [w["w"] for w in out] == [w["w"] for w in raw]
    assert _off(raw, true).mean() > 0.1 and _off(out, true).max() < 0.06
    assert all(a["e"] <= b["s"] + 1e-6 and a["s"] < b["s"] for a, b in zip(out, out[1:]))
    assert raw[0]["s"] != out[0]["s"]                                        # 받은 목록은 그대로 두고 새 목록을 준다


def test_pin_wins_over_the_guess(talk):
    true, raw, db = talk
    i = align.find(raw, "냉장고도", raw[[w["w"] for w in raw].index("냉장고도")]["s"] + 0.4)
    t = true[i]["s"] + 0.1
    out = align.align(raw, db, -40, [(i, t)])
    assert out[i]["s"] == pytest.approx(t, abs=0.02)
    assert _off(out[:i - 1], true[:i - 1]).max() < 0.12 and _off(out[i + 2:], true[i + 2:]).max() < 0.12        # 먼 낱말은 흔들리지 않는다


def test_mistyped_pin_is_reported(talk):
    with pytest.raises(ValueError, match="없는말"):
        align.find(talk[1], "없는말", 3.0)
    with pytest.raises(ValueError, match="배터리는"):
        align.find(talk[1], "배터리는", 500.0)                               # 있는 말이지만 시각이 멀다


def test_silence_keeps_subtitle_times(talk):
    _, raw, db = talk
    assert align.align(raw, np.full_like(db, -90), -40) == raw

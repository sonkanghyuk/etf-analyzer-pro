"""릴스 전용 경로(app/reels.py) 검증. 기존 쇼츠 테스트와 독립."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def test_markup_and_number_spans():
    from app import reels

    text, spans = reels.parse_markup("금리 0.25%보다\n무서운 건 {4.6%}")
    assert text == "금리 0.25%보다\n무서운 건 4.6%"
    assert text[spans[0][0]:spans[0][1]] == "4.6%"
    t = "환율은 1,450원, 금리는 0.25%p 내렸고 12월 17일"
    got = [t[a:b].strip() for a, b in reels.number_spans(t)]
    assert got == ["1,450원", "0.25%p", "12월", "17일"]
    assert reels.numbers_in("1,450원 {4.6%}") == ["1450", "4.6"]


def test_split_chunks_short_balanced_and_lossless():
    from app import reels

    src = "결론적으로 기준금리 0.25%보다 무서운 건 장기 금리 4.6%입니다."
    chunks = reels.split_chunks(src)
    assert chunks == ["결론적으로 기준금리", "0.25%보다 무서운 건", "장기 금리 4.6%입니다"]
    assert all(len(c.replace(" ", "")) <= reels.SUB_MAX_CHARS for c in chunks)
    # 단어를 빼거나 바꾸지 않는다(마지막 마침표만 생략)
    assert " ".join(chunks) == src.rstrip(".")
    assert reels.split_chunks("다음 확인 일정은 12월 17일 FOMC 회의입니다.")[0].endswith("12월 17일")


def test_timeline_reorders_and_maps_subtitles():
    from app import reels

    clips = [{"start": "00:01:10.0", "end": "00:01:15.0"}, {"start": 5, "end": 20, "cuts": [[10, 15]]}]
    tl = reels.build_timeline(clips, 90_000)
    assert tl.clip_spans == [(0.0, 5000.0), (5000.0, 15000.0)]
    assert [p.src_start for p in tl.pieces] == [70000, 5000, 15000]
    cues = [
        {"start_ms": 70200, "end_ms": 74800, "text": "결론은 4.6%입니다."},
        {"start_ms": 5200, "end_ms": 9800, "text": "금리를 0.25%p 내렸습니다."},
        {"start_ms": 10200, "end_ms": 14800, "text": "잘려 나간 문장입니다."},
        {"start_ms": 19000, "end_ms": 23000, "text": "구간 끝에 걸친 문장입니다."},
    ]
    subs, ledger, warns = reels.map_subtitles(cues, tl, {"0.25%p": "0.25%포인트"})
    assert subs[0]["text"].startswith("결론은") and subs[0]["out_start_ms"] == pytest.approx(200)
    assert "잘려 나간" not in " ".join(s["text"] for s in subs)          # cuts로 지운 발화는 자막도 없음
    assert "구간 끝에" not in " ".join(s["text"] for s in subs)          # 25%만 걸친 문장은 제외하고 경고
    assert any("제외" in w for w in warns)
    assert ledger[1]["fixes"] == [("0.25%p", "0.25%포인트")]
    with pytest.raises(reels.ReelPlanError):
        reels.build_timeline([{"start": 80, "end": 95}], 90_000)


def test_validate_reel_rules():
    from app import reels

    base = {"id": "01", "cover_text": "a", "clips": [{}], "caption": "질문?", "hashtags": ["#a"] * 5, "pinned_comment": "c"}
    assert reels.validate_reel(base) == []
    assert any("5개" in e for e in reels.validate_reel({**base, "hashtags": ["#a"] * 4}))
    assert any("질문" in e for e in reels.validate_reel({**base, "caption": "끝."}))


def test_safe_zone():
    from app import reels

    assert reels.safe_zone_issues("자막", {"x": 60, "y": 1236, "w": 860, "h": 160}) == []
    assert reels.safe_zone_issues("자막", {"x": 60, "y": 1500, "w": 860, "h": 100})      # 캡션 영역
    assert reels.safe_zone_issues("자막", {"x": 60, "y": 1236, "w": 960, "h": 100})      # 오른쪽 버튼 열


def _run_demo(tmp_path: Path, patch=None) -> dict:
    plan = json.loads((ROOT / "samples/reels/demo_plan.json").read_text(encoding="utf-8"))
    plan["source"] = str(ROOT / "samples/input/lecture_sample.mp4")
    plan["subtitles"] = str(ROOT / "samples/reels/demo_lecture.srt")
    if patch:
        patch(plan)
    p = tmp_path / "plan.json"
    p.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    subprocess.run([sys.executable, str(ROOT / "tools/make_reel.py"), str(p), "--out", str(tmp_path / "out")], check=True)
    return json.loads((tmp_path / "out/01_rate-46/package.json").read_text(encoding="utf-8"))


def test_demo_reel_end_to_end(tmp_path):
    from app import media

    pkg = _run_demo(tmp_path)
    d = tmp_path / "out/01_rate-46"
    info = media.probe(d / "reel.mp4")
    assert (info["width"], info["height"]) == (1080, 1920)
    assert info["vcodec"] == "h264" and info["acodec"] == "aac"
    assert 35_000 <= info["duration_ms"] <= 45_000
    for f in ("cover.jpg", "cover_grid_3x4.jpg", "reel.srt", "package.md", "qa_frames.jpg"):
        assert (d / f).stat().st_size > 0
    assert (tmp_path / "out/candidates.md").exists()
    status = {q["check"]: q["status"] for q in pkg["qa"]}
    assert "FAIL" not in status.values(), status
    assert pkg["source_ranges"][0]["start"] == "00:01:10.000"            # 결론 구간이 맨 앞
    md = (d / "package.md").read_text(encoding="utf-8")
    for needle in ("표지 문구", "인스타그램 캡션", "고정 댓글", "원본 롱폼 사용 구간", "원문 대조표"):
        assert needle in md
    # 첫 프레임 = 표지(훅 카드): 검은 바탕 + 노란 숫자
    from PIL import Image

    media.extract_frame(d / "reel.mp4", tmp_path / "f.png", 0.5)
    with Image.open(tmp_path / "f.png") as im, Image.open(d / "cover.jpg") as cover:
        a, b = im.convert("RGB").resize((108, 192)), cover.convert("RGB").resize((108, 192))
        diff = sum(abs(x - y) for x, y in zip(a.tobytes(), b.tobytes())) / (108 * 192 * 3)
        # 훅 구간에는 자막만 추가로 올라간다
        assert diff < 6


def test_unverified_number_fails_qa(tmp_path):
    def patch(plan):
        plan["reels"][0]["caption"] = "금리가 9.9%까지 올랐습니다. 어떻게 보시나요?"

    pkg = _run_demo(tmp_path, patch)
    q = next(q for q in pkg["qa"] if q["check"].startswith("숫자"))
    assert q["status"] == "FAIL" and "9.9" in q["detail"]

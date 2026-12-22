# 레퍼런스 영상 분석 도구

[`docs/supetv_editing_bible.md`](../../docs/supetv_editing_bible.md)와 [`docs/ed_dark_minimal_bible.md`](../../docs/ed_dark_minimal_bible.md)의 수치를 만든 스크립트들이다. 표준 라이브러리, Pillow, numpy, ffmpeg만 쓴다.

| 스크립트 | 하는 일 |
|---|---|
| `fetch_and_extract.py` | yt-dlp로 영상(720p 이하 mp4)·한국어 자막·메타데이터 받기 → ffmpeg 장면 전환 검출(`scenes.csv` + 전환 프레임) → N초 간격 대표 프레임. **내 PC에서 실행**(클라우드 IP는 YouTube가 막음) |
| `vtt_clean.py` | YouTube 자동자막 VTT → 롤링 중복 제거 SRT, 문장 단위 대본, 단어 타임라인 JSON |
| `script_stats.py` | 말 속도, 문장 길이, 어미 분포, 자막 청크 추정 |
| `storyboard_stats.py` | 일정 간격 프레임으로 화면 유형 비율, 화면 변화 빈도, 슬라이드 배경색 |
| `motion_events.py` | 1080p 영상을 240×135 흑백 전체 프레임으로 풀어, 화면 변화를 프레임 단위로 컷·페이드·닦아내기·이동으로 분류(바이블 v2 §8의 근거). `ffmpeg -i 영상.mp4 -vf fps=30,scale=240:135 -f rawvideo -pix_fmt gray <폴더>/<id>.gray.raw` 로 풀고 `python -I motion_events.py <폴더> <id>` |
| `contact_sheet.py` | 타임스탬프 라벨을 붙인 5×4 컨택트시트 |
| `storyboard_fetch.py` | info.json → 가장 큰 스토리보드를 타임스탬프 프레임으로 자르고, 고해상도 자동 프레임(maxres1~3)·썸네일을 받음(영상 본편이 막힌 환경용) |
| `talkinghead_stats.py` | 토킹헤드형 레퍼런스: A-Roll·PIP·다이어그램·B-roll 비율, 구간 길이, 펀치인(머리 폭 변화) 횟수 |
| `spec_preview.py` | (v1 규격) 바이블 수치만으로 1920×1080 규격 프레임을 그림. `--overlay ref.jpg`로 레퍼런스와 겹쳐 정렬 검증 |

```bash
python tools/reference_analysis/fetch_and_extract.py               # 기본 레퍼런스 4편
python -I tools/reference_analysis/vtt_clean.py reference_videos/*.ko.vtt
python -I tools/reference_analysis/script_stats.py reference_videos
python -I tools/reference_analysis/spec_preview.py out.png --grid
```

결과물은 `reference_videos/`(git 제외)에 쌓이고, 요약 수치는 `docs/reference_analysis/`에 있다.

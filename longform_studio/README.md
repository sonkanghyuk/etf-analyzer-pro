# 존버나드TV 롱폼 편집기 (`longform_studio`)

녹화·녹음 파일 하나를 [수페TV 스타일 바이블 v2](../docs/supetv_editing_bible.md) 규격으로 편집한다.
쉼 줄이기, 받아쓰기, 자막, 화면 28종, 파워포인트식 움직임, 로고, 소리 맞추기, 품질 검사까지 한다.

화면 견본: [1](../docs/assets/template_gallery_1.jpg) · [2](../docs/assets/template_gallery_2.jpg) · [3](../docs/assets/template_gallery_3.jpg)

## 이렇게 시키면 된다

Claude Code를 **이 저장소 폴더에서 PC로** 열고 말한다.

> `D:\녹화\2026-12-22 신규상장ETF.mp4` 를 수페TV 스타일로 편집해줘

결과를 보고 "3분 20초 차트 빼줘", "로봇 부품주 표로 바꿔줘"처럼 말하면 그 장면만 다시 만든다.

## 설치 (PC에서 한 번)

Python 3.10 이상과 ffmpeg가 필요하다. ffmpeg 6.1과 9.1에서 시험했다.

```powershell
winget install Gyan.FFmpeg          # Mac: brew install ffmpeg
pip install -r longform_studio/requirements.txt
python -m longform_studio fonts     # 글꼴 준비(첫 실행 때 자동으로도 받는다)
```
- 받아쓰기(`faster-whisper`)는 첫 실행 때 음성 모델을 내려받는다(large-v3 약 3GB).
- **채널 로고:** 배경이 투명한 PNG를 `longform_studio/assets/logo.png`로 넣는다. 없으면 임시 글자 로고가 들어간다.
- 에스코어 드림 8 Heavy(`SCDream8.otf`)를 PC에 설치하면 라벨 글꼴이 레퍼런스와 완전히 같아진다(선택).
- 직접 고른 소리를 쓰려면 `longform_studio/assets/sfx/`에 `chime` `sting` `pop` `tick` `swish` `whoosh` 이름으로 wav·mp3·m4a를 넣는다.

> ⚠️ PC에 이미 고쳐 쓰던 `longform_studio`가 있으면 덮어쓰지 말고, 이 버전을 **다른 폴더에 새로 받아서** 비교한 뒤 옮긴다.

## 편집 순서 (Claude가 하는 일)

```bash
python -m longform_studio prepare "D:/녹화/원본.mp4" --name 1222 --prompt "샤오펑 유비테크 호라이즌로보틱스"
python -m longform_studio cut    episodes/1222 01:12.3-01:18.9     # 말실수·다시 말한 곳 지우기
#  … episodes/1222/plan.md 에 장면을 적는다 …
python -m longform_studio check  episodes/1222                     # 규격 검사
python -m longform_studio still  episodes/1222                     # 장면마다 완성된 화면 한 장씩 → out/stills_*.jpg
python -m longform_studio render episodes/1222 --preview           # 빠른 저화질
python -m longform_studio render episodes/1222                     # 최종 → out/final.mp4
```

1. **prepare**: 쉼을 줄이고 받아쓴다. 나오는 파일은 `trimmed.mp4`, `transcript.txt`, `words.json`, `retakes.txt`(다시 말한 듯한 곳), `plan.md`(뼈대), `preview/source_*.jpg`(원본 10초 간격 화면).
2. **cut**: `retakes.txt`를 보고 지울 구간을 정한다. 원본에서 다시 자르므로 화질이 나빠지지 않고, `plan.md`의 시각도 함께 옮겨진다.
3. **plan.md**: `transcript.txt`를 읽고 장면을 고른다. 무엇을 말할 때 어떤 화면을 쓰는지는 바이블 §7-1에 있다.
4. **still → render**: 화면을 먼저 보고 고친 뒤 렌더한다. 바뀐 장면만 다시 만든다.

`out/`에는 `final.mp4`, `subtitles.srt`, `chapters.txt`(설명란 타임스탬프), `qa_report.json`, `contact_*.jpg`가 생긴다.

prepare 옵션: `--srt 자막.srt`(받아쓰기 대신 쓸 자막, 원본 기준 시각), `--no-trim`(쉼 안 줄이기), `--title`, `--model`, `--force`(계획서 덮어쓰기).

## plan.md 쓰는 법

```markdown
---
source: trimmed.mp4
title: 중국 휴머노이드 로봇
color_convention: us          # us: 상승 초록·하락 빨강 / kr: 상승 빨강·하락 파랑
sfx: false                    # true: 움직임마다 작은 효과음(레퍼런스에는 없음)
---
## 로봇 양산 임박                                              ← 챕터
::: notice at=00:00 clip=intro.mp4                             ← 투자 주의 카드(1.2초, 끼워 넣음)
::: broll at=00:00 clip=robot1.mp4 credit="샤오펑 공식 영상"
::: sting at=00:21.4 text="중국 휴머노이드 로봇"                  ← 로고 등장(3초, 끼워 넣음)
::: nodes at=00:21.4 title="양산 일정" items="9월 8일:생산 라인/가동|2027년 1월!:양산/목표" cues=00:22.0,00:29.5
```

- 장면은 `at`부터 다음 장면 `at`까지 이어진다. 시각은 **쉼을 줄인 뒤**(`transcript.txt`) 기준이다.
- `cues`는 항목이 하나씩 나오는 시각이다. **그 항목을 말하는 순간**에 맞춘다. 적은 시각은 뒤쪽 항목부터 배정되고, 안 적은 앞 항목은 장면이 시작될 때 이어서 나온다.
- `at`은 0.45초 안에서 가장 가까운 자막 시작으로 저절로 맞춰진다(`snap=0`이면 그대로).
- `!`는 빨강 강조, `|`는 항목 구분, `/`는 줄바꿈이나 설명 구분이다.
- `notice`와 `sting`은 끼워 넣는 장면이다. 그동안 목소리가 멈추고 뒤쪽 자막과 챕터는 저절로 밀린다.

### 공통 값
`title` 제목 · `credit` 출처(`(출처: …)`로 표시) · `bg=news|white` 배경 · `lower=배너.png` 하단 배너(자막 바가 위로 올라감) · `logo_off=1` 로고 숨김 · `in=cut|dissolve` 실사 전환 · `sfx=0|1` 이 장면만 효과음

### 원본·영상
| 이름 | 화면 | 값 |
|---|---|---|
| `video` | 원본 화면 | `zoom="x,y,w,h"`(픽셀이나 %) `fit=cover\|contain` `title` |
| `broll` | 다른 영상이나 사진 | `clip=파일 from=초 zoom sound=1 vol=0.8` |
| `bignum` | 실사를 어둡게 + 큰 숫자 | `label value red=1` 또는 `items="직장인:+2.7만원\|지역:+16.3만원!"` `clip` `dim` |
| `quote` | 실사를 어둡게 + 문장 | `quote="줄1\|줄2" by=이름 clip` |
| `popup` | 실사 위에 캡처가 튀어나옴 | `file crop hl` |

`clip`을 안 적으면 바로 앞 실사가 이어지고, 앞이 실사가 아니면 원본 화면을 쓴다.

### 숫자
| 이름 | 화면 | 값 |
|---|---|---|
| `rings` | 등락 링 1~5개 | `data="다우존스:1.1\|나스닥100:-1.8"` `scale=8` |
| `equation` | 더하기 링 | `data="S&P500:3.1\|환율:1.3" result=계좌` |
| `vbar` | 세로 막대 | `data="1시간:24\|24시간:576!"` `unit max avg avg_label inner`, `16.3/2.7`처럼 쓰면 쌓은 막대 |
| `hbar` | 가로 막대 | `data style=button\|folder\|jar\|label note inner side unit max` |
| `line` | 꺾은선 | `data="'26.12:1.4\|…"` 또는 `x="1월\|2월" data="PPI:3.1,3.4!\|CPI:2.4,2.5" show=last\|all\|max` |
| `slider` | 눈금선 위의 점 | `data="평균 하락률:-10.7" max left right note data2 max2` |
| `treemap` | 비중 | `data="삼성전자:34\|기타:66"` |
| `grid` | 100칸 | `data="가동:30\|통과:65\|탈락:5!"` |
| `table` | 표 1·2·5개 | `heads="빅테크\|고배당" data1="엔비디아,NVDA:-41.9\|…" data2 total1`, 셋째 칸 `^0.3` 상승 배지, 끝 `!` 체크 |
| `chart` | 주가 차트 | `ticker=NVDA period=6mo style=candle\|area marks="circle:2026-11-17\|box:날짜~날짜\|tag:날짜:글자\|big:-45.3%"` `csv=파일` |

`chart`는 야후 시세를 받아 에피소드의 `prices/`에 저장하고 계속 그것을 쓴다. 새로 받으려면 그 파일을 지운다.

### 구조·설명
| 이름 | 화면 | 값 |
|---|---|---|
| `nodes` | 일정·단계 | `items="1월:시티/인상\|11월:골드만/인하!"`, 이름을 빨갛게는 `AI분석!:설명` |
| `flow` | 흐름도 | `items="3억원/현금 > 6,616주!/SCHD > …" icons="car\|robot" loop=1` |
| `icons` | 아이콘 2~4개 | `items="bank:은행 전망/5,000달러\|coin:금" arrow=1` |
| `shift` | A → B 여러 줄 | `rows="미국주식 > 한국주식:2024년\|…"` |
| `fork` | 두 갈래 | `start="채권발행/감소" up="성장\|증가" down="정체\|축소" mid="매출\|현금흐름"` |
| `bullets` | ✕ ✓ 점검 | `items="실질금리 2.9%:x\|중앙은행 매수:o" fly=1` |
| `folders` | 폴더 → 이름들 | `items="동결:영국!, 호주/스위스\|인하:멕시코"` (폴더와 이름이 따로 나와 줄마다 두 단계) |
| `hub` | 이슈 목록 | `items="제목1\|제목2" show=2` |
| `calendar` | 달력 + 목록 | `month=2026-12 hl=2026-12-21~2026-12-25 items="12/23  메드트로닉(MDT)\|…"` |
| `schedule` | 이번 주 일정 | `days="21\|22:이벤트\|23:PCE/3Q GDP" icons="\|cake\|\|\|xmas"` |
| `person` | 인물 + 양쪽 | `file=컷아웃.png left="flag-us:수출/허가" right="flag-cn:반도체!"` |
| `image` | 기사·캡처 | `file crop hl="box:3%,4%,80%,8%\|under:…\|circle:50%,50%\|arrow:…" full=1 banner="문장\|다음 문장"` |
| `paper` | 큰 글자 | `text="줄1\|강조 줄!"` |

아이콘은 141개가 들어 있다. 이름은 `python -c "from longform_studio import draw; print(draw.icon_names())"`로 본다. 에피소드 폴더의 PNG 파일 이름도 쓸 수 있다.

### 끼워 넣는 장면
| 이름 | 화면 | 값 |
|---|---|---|
| `notice` | 투자 주의 카드 1.2초 + 벨 | `text="줄1\|줄2" head clip mute=1` |
| `sting` | 로고 등장 3초 + 소리 | `text logo clip=직접 만든 로고 영상 mute=1` |

## 품질 검사

| 구분 | 항목 |
|---|---|
| 오류 | 자막 25자 초과, 자막 겹침, 숫자·단위 분리, 출력 규격, 계획과 다른 길이 |
| 경고 | 0.8초 미만 자막, 15초 넘게 멈춘 화면, 2.5초 넘게 제목만 뜬 화면, 출처 없는 데이터 화면, 소리 크기(−14±1.5 LUFS) |

## 테스트와 사용 권리

```bash
python -m pytest -q longform_studio/tests/test_core.py      # 2초
python -m pytest -q longform_studio/tests/test_render.py    # 약 20초(짧은 영상을 실제로 만든다)
```
- 글꼴: Pretendard(SIL OFL, `fonts/Pretendard-LICENSE.txt`), SB 어그로 B와 에스코어 드림은 무료 글꼴이며 저장소에 넣지 않고 각 PC에서 받는다.
- 아이콘: Fluent Emoji, flag-icons (MIT, `assets/icons/LICENSE.txt`)
- 벨·로고·효과음과 종이 배경은 이 편집기가 직접 만든다.

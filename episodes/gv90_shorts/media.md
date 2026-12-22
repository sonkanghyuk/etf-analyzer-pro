# media/ 에 넣는 파일 (개인 사진·원본이라 저장소에는 올리지 않는다)

| 파일 | 어디서 온 것 | 출처 표기 |
|---|---|---|
| `gv90_voice.m4a` | Drive의 `현대 GV90_롱폼.mp4`(1317.1초)에서 소리만 그대로 떼어 낸 것: `ffmpeg -i 롱폼.mp4 -vn -c:a copy gv90_voice.m4a`. 화면 속 자막 14곳을 대조해 시각이 `long.srt`와 같음을 확인했다 | 직접 녹음 |
| `reel1.mp4` `reel2.mp4` `reel3.mp4` | 이미 만든 GV90 릴스 3편(맛보기 편의 소리) | 직접 제작 |
| `gv90_*.jpg` | GV90 발표 자료(pptx) 안의 사진 | Damian B Oh, CC BY-SA 4.0 |
| `es9_*.jpg` `m9_wide.jpg` | 같은 발표 자료 | JustAnotherCarDesigner, CC0 |
| `zeekr_wide.jpg` · `swap.jpg` · `lidar.jpg` | 같은 발표 자료(아직 안 씀) | Alexander Migl, CC BY-SA 4.0 · Premeditated, CC BY-SA 4.0 · Retired electrician, CC0 |
| `hq.jpg` | 같은 발표 자료 | HappyMidnight, CC BY-SA 3.0 |
| `sh_h5.mp4` `sh_s9t_seat.mp4` `sh_s9t_menu.mp4` `sh_m8.mp4` | 상하이 매장에서 직접 찍은 영상. Drive의 `상하이_화웨이자동차_편집연습_7개영상_12분27초.zip` 안 01·04·06·07번 | 직접 촬영 |
| `nio_interior.jpg` `aito_m8.jpg` `li_*.jpg` `xiaomi_n90.jpg` | 중국 매장에서 직접 찍은 사진 | 직접 촬영 |

사람이 나온 곳은 `shorts.md`의 `crop`·`mosaic` 값으로 가렸다. 사진을 바꾸면 그 값도 다시 정하고, 완성 화면을 크게 확대해 얼굴이 없는지 본다.

영상에서 얼굴이 없는 것을 0.2초 간격으로 확인한 구간(초, `crop`과 함께 써야 한다):

| 파일 | 구간 | crop |
|---|---|---|
| `sh_h5.mp4` (상제 H5 앞모습) | 0.3~6.3 | `0,0,960,720` |
| `sh_s9t_seat.mp4` (스텔라토 S9T 마사지 화면) | 10.2~12.6 | `250,40,906,680` |
| `sh_s9t_menu.mp4` (스텔라토 S9T 주행 보조 메뉴) | 44.9~50.5 | `150,70,853,640` |
| `sh_m8.mp4` (아이토 M8 앞모습) | 17.4~21.6 | `195,165,740,555` |
| `sh_m8.mp4` (아이토 M8 전조등) | 22.0~24.8 | `255,200,692,519` |
| `sh_m8.mp4` (아이토 M8 계기판) | 141.5~144.5 | `60,80,853,640` |

`sh_m8.mp4`는 94~110초와 168~192초에 직원 얼굴이 크게 나오고, 141초 전과 146.6초 뒤에도 지나가는 사람이 있다.

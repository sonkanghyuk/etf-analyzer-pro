---
sources:
  main:
    srt: long.srt
    audio: media/gv90_voice.m4a
    speed: 1.05                                 # 1.1배로 하면 71~73초라 목표(75초)에 모자란다
    skip: 616.70-617.80, 786.45-787.06          # 지울 군말("음…", "어…")
    pins: >-
      98.99 거의 | 187.05 그래서 | 187.74 GV90의 | 195.74 이야 | 206.00 그래서 | 206.81 지금 | 236.47 그래서 | 239.96 4인승 | 259.37 GV90을 | 282.02 그리고 |
      344.13 엄청난 | 370.40 다음에 | 374.745 그래서 | 375.79 때 | 382.50 2억 | 387.80 그래서 | 393.77 네오룬 | 404.47 다음에 | 405.24 네오룬 | 440.13 그래서 |
      548.00 다음에 | 549.57 이 | 572.00 라이다가 | 573.10 공식 | 574.80 GV90은 | 617.85 대망의 | 630.40 한번 | 634.61 스피커는 | 635.70 네오룬이 | 661.35 그리고 |
      675.00 그리고 | 676.35 실내 | 689.97 B필러에 | 720.85 그래서 | 787.13 거의 | 871.66 가격을 | 916.29 도심 | 922.46 지금 | 924.91 2억 | 927.90 이거를 |
      985.68 GV90 | 994.42 다음에 | 1007.09 연산 | 1008.30 TOPS라고 | 1009.56 2000TOPS | 1021.92 그리고 | 1023.00 니오는 | 1030.68 그리고 | 1041.26 이런 |
      1063.38 그래서 | 1115.46 HDA2랑 | 1156.17 그래서 | 1156.73 현대는 | 1188.37 그럼 | 1214.70 현대가 | 1254.63 그러니까 | 1265.86 그래서 | 1278.84 그런
  reel1: {srt: reel1.srt, audio: media/reel1.mp4, speed: 1}
  reel2: {srt: reel2.srt, audio: media/reel2.mp4, speed: 1}
  reel3: {srt: reel3.srt, audio: media/reel3.mp4, speed: 1}
fix:
  - "홍치가 => 훙치가"
  - "2억 3천 9백 50만원 => 2억 3,950만원"
  - "1억 3천 9백 50만원 => 1억 3,950만원"
  - "490kw => 490kW"
  - "한계 기준이 => 한 개 기준이"
  - "한계가 => 한 개가"
  - "254에요 => 254예요"
  - "놓고 했을까 => 놓고 뭐 했을까"
  - "네오룬 일반형 => GV90 일반형"
  # 띄어쓰기와 숫자 쓰는 법을 화면 글과 똑같이
  - "코치 도어 => 코치도어"
  - "안되겠지만 => 안 되겠지만"
  - "안됐고요 => 안 됐고요"
  - "나와있고 => 나와 있고"
  - "미공개 되어 => 미공개되어"
  - "이런거를 => 이런 거를"
  - "도심주행보조 => 도심 주행 보조"
  - "사생활보호도 => 사생활 보호도"
  - "AI칩도 => AI 칩도"
  - "LG꺼가 => LG 거가"
  - "사오든 => 사 오든"
  - "사와야 => 사 와야"
  - "두개가 => 2개가"
  - "1000으로 => 1,000으로"
  - "1400 => 1,400"
  - "2000이 => 2,000이"
  - "1,280만 원이 => 1,280만원이"
  - "4천만 원짜리에 => 4천만원짜리에"
---
<!-- 시각은 모두 본편 자막(long.srt)의 초. say 의 시작·끝은 실제 소리에 맞춘 초(! = 정확히 그 자리). 말은 편끼리 겹치지 않는다. 사진은 media/ 에 있고 얼굴이 나오는 곳은 자르거나 모자이크했다. -->

# 1억 더 냈는데 | 배터리·모터가 똑같다
file: 01_1억더냈는데_배터리모터똑같다
fix: 이야 이거 => |이야 이거
fix: 저는 그렇게 볼 => 저는 |그렇게 볼
fix: 이렇게 볼 => |이렇게 볼
fix: 180도 회전하는 => |180도 회전하는
fix: 대단하다 주행 => 대단하다 |주행
say: 187.72!-195.55, 206.45-236.37, 259.3-281.85, 239.95-259.3, 195.6-205.985!
title: 1억 더 비싼 GV90, 배터리·모터는 똑같다
desc: 가장 싼 GV90은 1억 3,950만원, 가장 비싼 네오룬 4인승은 2억 3,950만원. 딱 1억 차이인데 배터리 123.5kWh, 모터 490kW, 충전 22분이 네 트림 모두 같습니다. 그 1억은 어디로 갔을까요?
tags: #GV90 #제네시스 #네오룬 #전기차 #현대차
pin: 성능은 같고 문과 좌석이 다릅니다. 1억 더 내고 네오룬, 가시겠습니까?
::: hook at=187.72 photo=media/gv90_black.jpg top="1억 더 냈는데" main="배터리·모터가/똑같다?" label="GV90 네오룬" \
    tags="최고가/2억 3,950만원|이 돈이면/지방 아파트" cues=190.4,194.0 credit="Damian B Oh, CC BY-SA 4.0"
::: big at=206.45 icon=car label="가장 싼 GV90" value="1억 3,950만원" sub="*이것도 후덜덜*" cues=209.6,211.7
::: rank at=213.97 head="GV90 트림별 가격" data="스탠다드 7인승:13950|인디비주얼 6인승:14550|네오룬 6인승:18990|네오룬 4인승:23950!" \
    show="1억 3,950만|1억 4,550만|1억 8,990만|2억 3,950만" stamp="딱 1억 차이" cues=214.1,217.0,221.7,226.4,230.1
::: pic at=232.4 photo=media/gv90_red.jpg label="GV90 네오룬" cap="가장 비싼 차 = *4인승 코치도어*" cues=234.0 credit="Damian B Oh, CC BY-SA 4.0"
::: say at=259.3 icon=think lines="1억 더 비싸면|*성능도* 더 좋을까?" cues=259.4,261.1
::: same at=263.07 heads="1억/3,950만|1억/4,550만|1억/8,990만|2억/3,950만!" subs="7인승|6인승|네오룬 6인|네오룬 4인" \
    rows="배터리:123.5:kWh|모터 합산 출력:490:kW|최대 토크:800:Nm|10→80% 급속 충전:22:분" cues=265.0,269.7,274.5,278.2 \
    note="주행거리는 500km, 네오룬 6인승 460km, 4인승 432km"
::: cards at=239.95 head="그럼 1억은 어디에?" items="sofa:4인승 라운지|rotate:180도 회전 앞좌석|snow:냉장고|window:앞뒤 파티션" stamp="이게 현대의 자랑" cues=240.1,241.4,245.0,246.0,247.3
::: say at=250.46 icon=money lines="주행 성능 차이 X|*공간의 차이*" cues=251.6,253.6
::: pic at=255.39 photo=media/gv90_seats.jpg label="GV90 시트·소재" cap="1억은 *문과 좌석*에 있다" cues=255.6 credit="Damian B Oh, CC BY-SA 4.0"
::: ask at=195.6 q="성능은 같은데/1억 더 낸다?" a="낸다" b="안 낸다" cues=198.0,202.3

# GV90 한 대 값이면 | 니오 ES9 거의 두 대
file: 02_GV90한대값이면_ES9거의두대
fix: 그래서 약 => |그래서 약
fix: 홍치가 => |훙치가
fix: 양왕이 => |양왕이
fix: 그래서 1.1배에서 => |그래서 1.1배에서
fix: 와 우리나라 => |와 우리나라
fix: 그리고 지금 => |지금
say: 393.68-404.46, 344.05-370.35, 374.735!-382.47, 404.46-440.1, 382.47-387.72
title: GV90 한 대 값이면 니오 ES9 거의 두 대
desc: GV90 네오룬 4인승 2억 3,950만원, 니오 ES9 최고급 1억 2,670만원. 차이만 1억 1,280만원, 1.89배입니다. 한국과 중국 최고급 전기차 7대를 가격순으로 줄 세워 봤습니다. (중국 판매가, 1위안=201.75원 환산. 세금·조건이 달라 단순 비교입니다)
tags: #GV90 #니오ES9 #중국전기차 #제네시스 #전기차가격
pin: 같은 돈이면 GV90 1대, ES9 거의 2대. 어느 쪽인가요?
::: hook at=393.68 photo=media/gv90_red_wide.jpg focus="0,0.5" photo2=media/es9_wide.jpg focus2="0,0.5" mid="VS" top="GV90 한 대 값이면" main="ES9 거의 두 대" label="GV90 네오룬|니오 ES9" \
    tags="2억 3,950만|1억 2,670만" cues=394.4,395.6 credit="Damian B Oh, CC BY-SA 4.0 / JustAnotherCarDesigner, CC0"
::: big at=397.68 icon=coin label="최고급끼리 가격 차이" value="1억 1,280만원" sub="*1.89배*" cues=399.2,401.6 note="중국 판매가를 1위안=201.75원으로 환산"
::: pic at=344.05 photo=media/m9_wide.jpg crop="140,0,1480,525" mosaic="185,0,380,122" focus="0,0.5" photo2=media/es9_wide.jpg focus2="0,0.5" label="아이토 M9|니오 ES9" cap="중국 최고급 전기차도 있다" \
    cues=344.5 credit="JustAnotherCarDesigner, CC0"
::: rank at=347.75 head="최고급 가격 줄 세우기" data="니오 ES9:12670|아이토 M9:13311|GV90 6인승:14550|훙치 E-HS9:15732|양왕 U7:17915|GV90 네오룬:23950!|양왕 U8L:26228" \
    show="1억 2,670만|1억 3,311만|1억 4,550만|1억 5,732만|1억 7,915만|2억 3,950만|2억 6,228만" cues=350.4,353.3,355.2,359.5,361.8,366.4,375.7 \
    note="최고급 트림, 1위안=201.75원 환산"
::: big at=379.0 label="최고급 7대 가운데" value="2위" sub="GV90 네오룬" cues=379.2,380.9
::: pic at=404.46 photo=media/m9_wide.jpg crop="140,0,1480,525" mosaic="185,0,380,122" focus="0,0.5" label="아이토 M9" cap="GV90 네오룬과 차이|*1억 639만원*" cues=406.7,410.5 \
    credit="JustAnotherCarDesigner, CC0"
::: vs at=414.3 topic="가장 싼 GV90이라면?" a="GV90 7인승:1억 3,950만" b="니오 ES9:1억 2,670만" win="=" mark="차이 1,280만원" cues=415.3,417.7,420.5
::: big at=422.25 icon=chart label="GV90이 이만큼 비싸다" value="1.1~1.9배" cues=422.6
::: pic at=426.6 photo=media/gv90_front_wide.jpg label="GV90 네오룬" cap="이 가격에 판다는 *자신감*" cues=428.4 credit="Damian B Oh, CC BY-SA 4.0"
::: full at=433.15 band=1 clip=media/sh_h5.mp4 from=0.3 crop="0,0,960,720" label="상하이 매장 상제 H5 · 직접 촬영" lines="중국 가격, 한국 가격|*단순 비교*는 안 되지만" cues=433.3,435.8
::: ask at=382.47 q="같은 돈이라면?" a="GV90/1대" b="ES9/거의 2대" cues=383.6,385.6

# 2억 4천 vs 1억 2천 | 9판 붙여 봤다
file: 03_2억4천vs1억2천_9판승부
fix: 충전은 또 => |충전은 또
fix: 맞대 보니까 => |맞대 보니까
fix: 이겼고요 배터리는 => 이겼고요 |배터리는
fix: 102니까요 이겼고 => |102니까요 이겼고
fix: 이렇게 볼 => |이렇게 볼
fix: 520 으로 => 520으로
fix: 승리 했고요 => 승리했고요
fix: 1200만원 => 1,200만원
fix: 이렇게 한번 => |이렇게 한번
say: 787.07-871.62
title: 2억 4천 GV90 vs 1억 2천 ES9, 9판 붙여 봤다
desc: 가격, 모터, 배터리, 충전, 스피커, 길이, AI 칩, 문, 한국 정비까지 9가지를 하나씩 맞대 봤습니다. 결과는 6 대 3. 그래도 GV90이 이긴 세 가지가 있습니다.
tags: #GV90 #니오ES9 #전기차비교 #제네시스 #중국전기차
pin: 6 대 3이면 어느 차를 고르시겠습니까? 이유도 같이 적어 주세요.
::: hook at=787.07 side=1 photo=media/gv90_front.jpg crop="222,100,386,502" photo2=media/es9_wide.jpg crop2="60,0,430,525" mid="VS" top="2억 4천 vs 1억 2천" main="9판 붙여 봤다" \
    label="GV90 네오룬|니오 ES9" tags="2억 3,950만|1억 2,670만" cues=787.3,788.5 credit="Damian B Oh, CC BY-SA 4.0 / JustAnotherCarDesigner, CC0"
::: say at=792.45 icon=scale lines="1억 1,280만원 차이|*값을 할까?*" cues=792.7,793.5
::: score at=794.99 a="GV90" b="ES9" upto=7 rounds="가격/2억 3,950만/1억 2,670만:b|모터/490kW/520kW:b|배터리/123.5kWh/102kWh:a|충전/22분/3분 교환:b|스피커/25개/47개:b|길이/5,285mm/5,365mm:b|AI 칩/성능 미공개/자체 칩:b|문/코치도어/전동 도어:a|한국 정비/전국망/미진출:a" \
    cues=797.7,802.5,806.5,810.8,812.7,815.0,818.2
::: pic at=819.3 photo=media/gv90_body.jpg label="GV90 네오룬 차체" cap="*코치도어*는 진짜 대단하다" cues=820.6 credit="Damian B Oh, CC BY-SA 4.0"
::: score at=824.2 a="GV90" b="ES9" done=7 upto=8 rounds="가격/2억 3,950만/1억 2,670만:b|모터/490kW/520kW:b|배터리/123.5kWh/102kWh:a|충전/22분/3분 교환:b|스피커/25개/47개:b|길이/5,285mm/5,365mm:b|AI 칩/성능 미공개/자체 칩:b|문/코치도어/전동 도어:a|한국 정비/전국망/미진출:a" cues=824.7
::: pic at=826.3 photo=media/hq.jpg focus="0.93,0.5" label="현대차그룹 양재 사옥" cap="한국 판매·정비망|니오는 *아직 없다*" cues=826.6,828.8 credit="HappyMidnight, CC BY-SA 3.0"
::: score at=831.37 a="GV90" b="ES9" done=8 rounds="가격/2억 3,950만/1억 2,670만:b|모터/490kW/520kW:b|배터리/123.5kWh/102kWh:a|충전/22분/3분 교환:b|스피커/25개/47개:b|길이/5,285mm/5,365mm:b|AI 칩/성능 미공개/자체 칩:b|문/코치도어/전동 도어:a|한국 정비/전국망/미진출:a" cues=832.0
::: big at=834.4 icon=trophy label="9판 결과 (GV90 : ES9)" value="3 : 6" cues=834.6
::: say at=836.2 icon=question lines="2억 GV90이|*파는 건 뭘까?*" cues=836.3,837.4
::: cards at=838.67 head="성능은 어떨까?" items="battery:배터리|bolt:충전|gear:모터|road:주행 보조" cues=839.6,840.6,841.5,842.0
::: full at=842.9 band=1 clip=media/sh_m8.mp4 from=22.0 crop="255,200,692,519" label="화웨이 계열 아이토 M8 · 직접 촬영" lines="중국차와 비교하면|*비슷하거나 뒤처진다*" cues=843.0,843.9
::: cards at=846.3 head="대신 GV90이 앞서는 것" items="door:코치도어|sofa:4인승 라운지|medal:제네시스 브랜드|mechanic:한국 정비망" stamp="이게 2억의 이유" cues=847.9,849.2,853.6,856.3,860.4
::: pic at=864.1 photo=media/gv90_black.jpg label="GV90 네오룬" cap="니네 *2억짜리* 있어?" cues=865.4 credit="Damian B Oh, CC BY-SA 4.0"
::: ask at=867.88 q="3 대 6,/그래도 GV90?" a="GV90" b="ES9" cues=868.4,869.6

# 스피커 25개 vs 47개 | GV90의 진짜 자랑은?
file: 04_스피커25vs47_진짜자랑은
fix: 멀티 챔버 => |멀티 챔버
fix: 네오룬 코치 => |네오룬 코치
fix: 니오는 전동 => |니오는 전동
fix: 이런 서스펜션이 => |서스펜션이
fix: 이렇게 볼 => |이렇게 볼
fix: 180도 회전 => |180도 회전
fix: 업무 식사용 => |업무 식사용
fix: 있다고 하고 디밍 => |있다고 하고 |디밍
tail: 0.8
say: 634.605!-661.33!, 617.78-630.32, 661.33!-674.99!, 689.85-720.55
title: 2억 GV90, 스피커도 마사지도 졌다? 진짜 자랑은 이것
desc: 스피커 25개 vs 47개, 서스펜션, 사생활 보호 유리까지 니오 ES9과 실내를 비교했습니다. 그런데 GV90이 내세우는 것은 따로 있습니다. 마주 보고 열리는 코치도어와 180도 돌아가는 앞좌석입니다.
tags: #GV90 #네오룬 #코치도어 #니오ES9 #제네시스
pin: 문과 좌석에 2억, 값어치를 한다고 보시나요?
::: hook at=634.605 photo=media/gv90_seats.jpg photo2=media/es9_interior.jpg crop2="50,20,883,560" focus2="0.4,0.12" mosaic2="750,45,170,110" mid="VS" top="스피커 25개 vs 47개" main="GV90의 진짜 자랑은?" \
    label="GV90 네오룬|니오 ES9" tags="25개|47개" cues=635.7,636.9 credit="Damian B Oh, CC BY-SA 4.0 / JustAnotherCarDesigner, CC0"
::: vs at=641.3 topic="스피커" icon=speaker a="GV90 네오룬:25개" b="니오 ES9:47개" sub_a="뱅앤올룹슨" sub_b="라이라" win=b cues=641.4,641.9,643.9
::: vs at=644.71 topic="마사지" icon=seat a="GV90:공기주머니/+ 진동" b="니오 ES9:시트 22곳/+ 발 20곳" cues=646.2,648.0
::: full at=651.0 band=1 clip=media/sh_s9t_seat.mp4 from=10.2 crop="250,40,906,680" label="스텔라토 S9T 마사지 화면 · 직접 촬영" lines="마사지는|*둘 다 있다*" cues=651.1,651.8
::: vs at=653.53 topic="서스펜션" icon=car-front a="GV90:멀티 챔버/에어" b="니오 ES9:유압식/완전 능동형" cues=654.6,657.0
::: pic at=617.78 photo=media/gv90_black.jpg label="GV90 네오룬" cap="그런데 GV90의 자랑은" cues=618.5 credit="Damian B Oh, CC BY-SA 4.0"
::: cards at=621.8 items="door:코치도어/마주 보고 열리는 문|rotate:돌아가는 앞좌석/180도 회전!" cues=622.7,626.7
::: vs at=661.33 topic="문" icon=door a="GV90 네오룬:코치/도어" b="니오 ES9:전동/도어" win=a cues=663.5,667.9,669.2
::: vs at=669.7 topic="사생활 보호" icon=window a="GV90:스마트/비전 루프" b="니오 ES9:디밍/유리" cues=671.2,673.0
::: pic at=689.85 photo=media/gv90_body.jpg label="GV90 네오룬 차체" cap="기둥(B필러)을 *문 안에* 숨겼다|이게 *2억짜리의 자랑*" cues=690.0,695.8 credit="Damian B Oh, CC BY-SA 4.0"
::: cards at=699.73 head="2억 실내에 있는 것" items="rotate:180도 회전 앞좌석|snow:뒷좌석 냉장고|plate:뒷좌석 테이블|door:코치도어" stamp="엄청나게 좋다" cues=701.9,705.6,708.0,711.9,713.6
::: ask at=717.2 q="2억 값,/한다고 보세요?" a="한다" b="못 한다" cues=717.7,718.71

# 2억 넘는 차인데 | 라이다가 사양표에 없다
file: 05_2억넘는차_라이다가없다
fix: NOP 플러스 => |NOP 플러스
fix: 화웨이 ADS를 => |화웨이 ADS를
fix: 6개 들어가고요 => |6개 들어가고요
fix: 니오에 이 지금 => 니오에 |지금
fix: 지원 다음에 => 지원 |다음에
fix: 좀 지원이 => |좀 지원이
say: 924.85-927.9!, 571.95-574.7, 1021.86-1030.67!, 547.95-571.95, 916.2-922.42!, 1115.4-1156.05
title: 2억 넘는 GV90, 라이다가 공식 사양에 없다
desc: 니오 ES9 3개, 지커 9X 하이퍼 5개, 아이토 M9 6개. GV90은 공식 사양에 라이다가 보이지 않습니다. 고속도로 보조는 되는데 도심은 어떨까요? 7가지를 표로 비교했습니다. (모두 운전자가 봐야 하는 레벨 2 기준)
tags: #GV90 #라이다 #자율주행 #니오 #화웨이
pin: 2억 넘는 차에 도심 주행 보조, 꼭 있어야 할까요?
::: hook at=924.85 photo=media/gv90_front.jpg crop="0,80,622,430" top="2억 넘는 GV90에" main="라이다가/안 보인다?" label="GV90 네오룬" credit="Damian B Oh, CC BY-SA 4.0"
::: pic at=571.95 photo=media/aito_m8.jpg crop="1620,60,1010,718" mosaic="2230,70,100,190" label="아이토 M8 · 직접 촬영" cap="지붕 위 이것이 *라이다*" ring="37,20,29,24" cues=572.0
::: rank at=1021.86 head="라이다 몇 개?" data="GV90:?!|니오 ES9:3|아이토 M9:6|지커 9X 하이퍼:5" show="공식 사양에 없음|3개|6개|5개" cues=1022.4,1023.3,1026.2,1029.4 note="각 사 공식 사양 기준"
::: cards at=547.95 head="주행 보조 이름표" items="road:GV90 HDA2/고속도로 위주|car-front:니오 NOP+/도심까지|computer:니오 자체 칩/직접 개발|brain:화웨이 ADS/아이토에 들어감" cues=550.9,554.9,557.9,561.8
::: full at=564.55 band=1 clip=media/sh_m8.mp4 from=17.4 crop="195,165,740,555" label="화웨이 계열 아이토 M8 · 직접 촬영" lines="화웨이 주행 보조는|*중국에서 손꼽힌다*" cues=564.83,566.5
::: full at=568.5 band=1 clip=media/sh_s9t_menu.mp4 from=45.9 crop="150,70,853,640" label="화웨이 계열 스텔라토 S9T · 직접 촬영" lines="차 안에 있는|*주행 보조 메뉴*" cues=568.6,569.6
::: cards at=916.2 head="GV90 공식 사양에서" items="traffic:도심 경로 주행 보조/안 보임!|ban:레벨 3 자율주행/없음!" cues=916.8,919.2
::: full at=1115.4 photo=media/nio_interior.jpg crop="1500,0,1267,2252" mosaic="2480,450,180,180" label="니오 매장 · 직접 촬영" lines="GV90 HDA2 vs|*중국 도심 주행 보조*" cues=1115.9,1117.4
::: full at=1119.6 band=1 clip=media/sh_m8.mp4 from=141.5 crop="60,80,853,640" label="화웨이 계열 아이토 M8 · 직접 촬영" lines="화웨이와 니오에는|*도심 주행 보조* 있음" cues=1119.7,1121.8
::: check at=1122.78 cols="GV90|니오/화웨이" rows="차간거리 유지:o,o|차선 가운데 유지:o,o|고속도로 차선 변경:o,o|도심 신호등 통과:x,o|도심 교차로 회전:x,o|목적지까지 도심 주행:x,o|자동주차:o,o" \
    cues=1123.0,1127.4,1129.4,1132.0,1136.4,1138.9,1141.7 note="없음 = 공식 사양에 없음 (운전자가 봐야 하는 레벨 2 기준)"
::: pic at=1143.64 photo=media/es9_wide.jpg focus="0,0.5" photo2=media/m9_wide.jpg crop2="140,0,1480,525" mosaic2="185,0,380,122" focus2="0,0.5" label="니오 ES9|화웨이 아이토 M9" cap="*둘 다 된다*" cues=1145.4 credit="JustAnotherCarDesigner, CC0"
::: ask at=1147.1 q="2억 넘는 차,/이대로 괜찮나?" a="괜찮다" b="아쉽다" cues=1149.4,1152.6

# 2억 4천짜리 차 | 한 화면에 OS가 2개
file: 06_2억4천차_한화면에OS2개
fix: 최고 트림은 => |최고 트림은
fix: 서로 다른 => |서로 다른
fix: 확장 모드에서는 => 확장 |모드에서는
fix: 그러니까 이게 => |그러니까 이게
fix: 저는 그렇게 => |저는 그렇게
fix: 1억이 넘는 => |1억이 넘는
fix: 심각한 거다 설계가 => |심각한 거다 |설계가
fix: 별도의 앱이 작동을 한다고 => |별도의 앱이 작동을 |한다고
fix: 달리 현대차는 => 달리 |현대차는
say: 98.88-186.9
title: 2억 4천 GV90, 한 화면에 운영체제가 2개
desc: 달릴 때는 23.6인치 플레오스 커넥트, 멈추거나 화면을 넓히면 24.6인치 LG webOS. 화면은 하나인데 운영체제는 둘입니다. 이게 왜 문제인지 짧게 정리했습니다.
tags: #GV90 #플레오스커넥트 #webOS #SDV #제네시스
pin: 화면만 잘 나오면 괜찮다? 아니면 2억이면 하나로 만들었어야 한다?
::: hook at=98.88 photo=media/gv90_red.jpg top="2억 4천짜리 차" main="한 화면에/OS가 2개?" label="GV90 네오룬" tags="최고가/2억 3,950만원" cues=101.3 credit="Damian B Oh, CC BY-SA 4.0"
::: say at=104.6 icon=shock lines="소프트웨어가|*하나가 아니다*" cues=104.8,106.6
::: vs at=109.94 topic="화면은 하나인데" icon=laptop a="현대차:플레오스/커넥트" b="LG:webOS" sub_a="운영체제 ①" sub_b="운영체제 ②" win="=" mark="서로 다른 OS" cues=111.7,112.7,115.2
::: screen at=117.8 a="주행할 때:23.6인치:플레오스 커넥트:현대차" b="정차·화면 확장:24.6인치:webOS:LG" stamp="앱도 따로 돈다" cues=117.9,119.5,122.4,126.5,128.7,131.3,134.6
::: say at=137.62 icon=link lines="결국 하나로|*통합하지 못했다*" cues=138.8,141.2
::: pic at=143.6 photo=media/gv90_front_wide.jpg label="GV90 네오룬" cap="2억 넘는 차의 *현주소*" cues=145.6 credit="Damian B Oh, CC BY-SA 4.0"
::: vs at=150.5 topic="왜 문제일까?" a="테슬라:소프트웨어/중심 개발" b="현대차:자체 화면 +/외부 플랫폼" sub_a="처음부터 하나" sub_b="나중에 결합" win="=" mark="통합의 한계" cues=152.9,157.3,161.7
::: say at=165.2 icon=warning lines="진짜 심각하다|1억 넘는 차,|2억 넘는 차가|*이렇다고?*" cues=165.8,167.9,170.4,173.0
::: ask at=177.52 q="2억에 OS 2개,/이해되세요?" a="괜찮다" b="이해 안 됨" cues=180.2,183.4

# 2억 GV90의 두뇌 | AI 칩 성능 미공개
file: 07_2억GV90의두뇌_성능미공개
fix: 이거가 궁금하거든요 => |이거가 궁금하거든요
fix: 왜냐? 1억밖에 안됩니다 => |왜냐, 1억밖에 안 됩니다
fix: 하이퍼에는 두개가 => 하이퍼에는 |2개가
fix: 근데 지커 => |근데 지커
fix: 다음에 니오는 => |다음에 니오는
fix: 그래서 반도체 => |그래서 반도체
say: 985.63-994.3, 1041.23-1063.3, 1007.02-1009.5, 1063.3-1115.2
title: 2억 GV90의 AI 칩 성능은 왜 미공개일까
desc: 지커 9X 하이퍼 1,400 TOPS, 니오 칩 2개 2,000 TOPS 이상. GV90은 주행 AI 칩의 이름도 성능도 공개하지 않았습니다. 숫자가 크다고 운전을 잘하는 것은 아니지만, 비교조차 할 수 없는 게 문제입니다. (니오 수치는 회사 발표 기준)
tags: #GV90 #AI칩 #자율주행칩 #니오 #지커9X
pin: 성능 숫자를 공개하지 않는 이유, 뭐라고 보시나요?
::: hook at=985.63 photo=media/gv90_front_wide.jpg crop="60,30,609,376" top="2억 GV90의 두뇌" main="AI 칩 성능/미공개" label="GV90 네오룬" tags="AI 주행 칩/미공개|연산 성능/미공개" cues=989.6,993.0 credit="Damian B Oh, CC BY-SA 4.0"
::: say at=1041.23 icon=search lines="2억 넘는 차에|*왜 안 보일까?*" cues=1043.4,1045.6
::: vs at=1048.9 topic="값은 이런데" icon=money a="GV90 네오룬:2억 3,950만" b="니오 ES9:1억 2,670만" sub_a="AI 칩 성능 미공개" sub_b="자체 AI 칩 2개" cues=1049.0,1051.5
::: say at=1056.14 icon=question lines="GV90은 왜|*공개를 안 할까?*|그게 궁금하다" cues=1056.3,1058.4,1061.6
::: big at=1007.02 icon=brain label="AI 칩의 계산 속도" value="TOPS" sub="1 = 1초에 1조 번 계산" cues=1008.2,1009.0
::: rank at=1064.6 head="AI 칩 계산 속도 (TOPS)" data="엔비디아 오린X 1개:254|지커 9X 기본:700|지커 9X 하이퍼:1400|니오 칩 1개:1000|니오 칩 2개:2000|GV90:?!" show="254|700|1,400|1,000|2,000+|미공개" \
    cues=1067.0,1071.4,1076.0,1080.4,1082.2,1086.0 note="니오는 회사 발표 기준"
::: say at=1089.15 icon=scale lines="숫자 크다고|운전을 잘하는 건 *아니지만*" cues=1090.1,1091.4
::: full at=1092.8 band=1 clip=media/sh_s9t_menu.mp4 from=44.9 crop="150,70,853,640" label="스텔라토 S9T 주행 보조 메뉴 · 직접 촬영" lines="계산이 빠르면|*실수가 준다*" cues=1093.3,1094.3
::: full at=1100.08 photo=media/nio_interior.jpg crop="1500,0,1267,2252" mosaic="2480,450,180,180" label="니오 매장 · 직접 촬영" lines="니오는 칩부터|*교환소까지* 직접" cues=1100.4,1101.1
::: cards at=1102.64 head="니오가 직접 만드는 것" items="computer:반도체|gear:운영체제|brain:AI 모델|satellite:센서|cloud:데이터 인프라" cues=1103.2,1104.1,1105.0,1105.8,1106.4
::: ask at=1109.2 q="제네시스도/다 할 수 있을까?" a="할 수 있다" b="어렵다" cues=1110.8,1113.0

# 2억 GV90은 | '영포티' 럭셔리?
file: 08_2억GV90은_영포티럭셔리
fix: 이거 아재들이 => |이거 아재들이
fix: 다음에 자체 => |다음에 자체
fix: 데이터 경쟁력이 => |데이터 경쟁력이
fix: 그러니까 미래에 => |그러니까 미래에
fix: 이거 갖다 => |이거 갖다
fix: 2억을 줘야 => |2억을 줘야
fix: 저는 의문이거든요 => |저는 의문이거든요
fix: 이런 게 그런 => 이런 게 |그런
fix: 자체 AI는 => |자체 AI는
fix: 기반의 L2 => 기반의 |L2
fix: 다음에 하반기에 => |다음에 하반기에
fix: 이거를 확대를 => |이거를 확대를
fix: 다음에 29년 => |다음에 29년
fix: 아트리아 AI => |아트리아 AI
fix: 자율주행 기술을 => |자율주행 기술을
say: 1214.65-1254.5, 1156.7-1188.5, 1265.84-1278.9
title: 2억 GV90은 ‘영포티’ 럭셔리? 현대차 자율주행 시간표
desc: 가죽, 코치도어, 마사지 시트, 정숙성은 최고 수준. 그런데 AI와 자율주행은 언제 될까요? 현대차그룹 일정표에는 엔비디아 기반 L2+가 2028년 상반기, 자체 AI 아트리아가 2029년 하반기로 나와 있습니다.
tags: #GV90 #영포티 #현대차 #자율주행 #아트리아AI
pin: 기술을 사 온다 vs 직접 개발한다. 현대차는 어느 쪽이 맞을까요?
::: hook at=1214.65 photo=media/gv90_seats.jpg top="2억 GV90은" main="'영포티'/럭셔리?" label="GV90 시트·소재" \
    tags="최고가/2억 3,950만원|그런데/자율주행은?" cues=1216.0,1218.9 credit="Damian B Oh, CC BY-SA 4.0"
::: cards at=1221.44 head="GV90이 가진 것" items="gem:고급 가죽|door:코치도어|seat:마사지 시트|speaker:고급 오디오|medal:정숙성·브랜드" stamp="아재들이 좋아할 가치" cues=1221.5,1222.4,1223.4,1224.6,1225.8,1228.0
::: full at=1230.76 band=1 clip=media/sh_m8.mp4 from=141.5 crop="60,80,853,640" label="요즘 중국차 화면 · 아이토 M8 · 직접 촬영" lines="중요한 건|*미래 가치*" cues=1230.8,1231.4
::: cards at=1232.9 head="앞으로 필요한 것" items="computer:AI 반도체|gear:자체 차량 OS|brain:엔드투엔드 AI|traffic:도심 주행 보조|cloud:OTA·데이터" stamp="라이다는 공식 사양에 없음" cues=1233.0,1234.6,1236.5,1239.0,1241.2,1245.3
::: say at=1248.0 icon=think lines="미래 경쟁력,|*2억 값을 할까?*" cues=1248.8,1251.2
::: pic at=1156.7 photo=media/hq.jpg focus="0.93,0.5" label="현대차그룹 양재 사옥" cap="먼저 *엔비디아*|자체 AI는 *2029년*" cues=1159.6,1161.6 credit="HappyMidnight, CC BY-SA 3.0"
::: road at=1163.58 head="현대차그룹 자율주행 시간표" upto=2 items="2026년 11월/HDA2 (고속도로 위주)|2028년 상반기/엔비디아 기반 L2+|2028년 하반기/도심으로 확대 L2++|2029년 하반기/자체 AI 아트리아 L2++!" cues=1163.96,1167.4
::: big at=1171.02 icon=calendar label="엔비디아 L2+까지" value="1년 넘게" sub="기다려야 한다" cues=1172.0,1174.0
::: road at=1175.8 head="현대차그룹 자율주행 시간표" done=2 items="2026년 11월/HDA2 (고속도로 위주)|2028년 상반기/엔비디아 기반 L2+|2028년 하반기/도심으로 확대 L2++|2029년 하반기/자체 AI 아트리아 L2++!" stamp="아직은 계획" cues=1176.3,1181.1,1185.8
::: say at=1265.84 icon=money lines="2억에 팔려면|*자율주행 기술*은|있어야 한다" cues=1266.2,1269.3,1271.8
::: ask at=1274.08 q="기술, 어떻게/해야 할까?" a="사 온다" b="직접/만든다" cues=1274.4,1276.6

# 2억 4천짜리 GV90에 | 없는 것 3가지
file: 맛보기_없는것3가지
fix: 이야 이거 => |이야 이거
fix: 지원 그 다음에 => 지원 |그 다음에
fix: 확장 모드에서는 => 확장 |모드에서는
say: reel1@0-2.33, reel2@6.57-16.95, reel3@0-30.0, reel1@2.33-4.37, reel1@9.57-39.05
fix: 6개가 달렸다 => 6개가 달렸다.
fix: 2억 넘는 차량이 자율주행이 => 2억 넘는 차량이, 자율주행이
title: 2억 4천 GV90에 없는 것 3가지
::: hook at=reel1@0 photo=media/gv90_black.jpg top="2억 4천짜리 GV90에" main="없는 것/3가지" \
    label="제네시스 GV90 네오룬" credit="Damian B Oh, CC BY-SA 4.0"
::: pic at=reel2@6.57 photo=media/gv90_red.jpg label="GV90 네오룬" cap="최고가 *2억 3,950만원*|지방 아파트 한 채 값" cues=reel2@8.5,reel2@11.0 \
    credit="Damian B Oh, CC BY-SA 4.0"
::: cards at=reel2@13.1 items="gear:① 하나로 된 OS?|eyes:② 라이다?|car:③ 도심 주행 보조?" cues=reel2@13.2,reel2@14.4,reel2@15.4
::: say at=reel3@0 icon=computer lines="첫 번째,|소프트웨어가|*하나가 아니다*" cues=reel3@0.05,reel3@0.7,reel3@1.6
::: vs at=reel3@3.3 topic="화면은 하나인데" icon=laptop a="현대차:플레오스/커넥트" b="LG:webOS" sub_a="운영체제 ①" sub_b="운영체제 ②" cues=reel3@5.3,reel3@6.0
::: screen at=reel3@10.27 a="주행할 때:23.6인치:플레오스 커넥트:현대차" b="정차·화면 확장:24.6인치:webOS:LG" stamp="앱도 따로 돈다" \
    cues=reel3@11.0,reel3@12.27,reel3@13.67,reel3@16.47,reel3@18.7,reel3@20.73,reel3@23.0
::: say at=reel3@25.67 icon=laptop lines="화면은 하나|운영체제는 *둘*" cues=reel3@25.8,reel3@27.6
::: rank at=reel1@2.33 data="GV90:?!|니오 ES9:3|아이토 M9:6" show="공식 사양에 없음|3개|6개" cues=reel1@2.4,reel1@9.57,reel1@11.6 note="라이다 개수, 각 사 공식 사양 기준"
::: check at=reel1@13.5 cols="GV90|니오/화웨이" rows="차간거리 유지:o,o|차선 가운데 유지:o,o|고속도로 차선 변경:o,o|도심 신호등 통과:x,o|도심 교차로 회전:x,o|목적지까지 도심 주행:x,o|자동주차:o,o" \
    cues=reel1@14.0,reel1@17.0,reel1@18.6,reel1@20.6,reel1@24.67,reel1@26.53,reel1@28.33 note="없음 = 공식 사양에 없음 (운전자가 봐야 하는 레벨 2 기준)"
::: full at=reel1@29.8 photo=media/nio_interior.jpg crop="1500,0,1267,2252" mosaic="2480,450,180,180" label="니오 매장 · 직접 촬영" lines="니오는 *된다*" cues=reel1@30.2
::: full at=reel1@31.0 band=1 clip=media/sh_s9t_menu.mp4 from=48.1 crop="150,70,853,640" label="화웨이 계열 스텔라토 S9T · 직접 촬영" lines="화웨이도 *된다*" cues=reel1@31.1
::: ask at=reel1@32.4 q="2억 4천,/여러분이라면?" a="산다" b="안 산다" cues=reel1@34.2,reel1@36.6

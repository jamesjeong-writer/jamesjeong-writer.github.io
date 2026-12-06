# 〈내 그림자〉 10초 시험 제작: HyperFrames 합성 템플릿

계획서 6장 「〈내 그림자〉 10초 시험 제작」을 HyperFrames 프로젝트로 옮긴 템플릿입니다.
16:9 · 1920×1080 · 30fps · 10초.

## 구성

| 시간 | 내용 | 파일 |
|---|---|---|
| 0 ~ 5초 | SHOT A 정면 상반신 가창, 후반에서 느린 전진(줌 1.00→1.06) | `assets/video/shot_a_front.mp4` |
| 5 ~ 10초 | SHOT B 45도 클로즈업, 거의 정적(1.00→1.01) | `assets/video/shot_b_45deg.mp4` |
| 0 ~ 10초 | 원곡 10초 구간(보컬+반주), 앞 0.3초 페이드인, 끝 0.6초 페이드아웃 | `assets/audio/song_10s.wav` |
| 0.4 ~ 3.6초 | 좌상단 타이틀 「내 그림자」 · 정이헌 | `compositions/title-card.html` |
| 0.3 ~ 9.6초 | 하단 중앙 가사 자막(최대 두 줄), 컷마다 한 덩어리 | `compositions/lyrics.html` |

지금 들어 있는 영상과 음원은 **자리만 잡아 둔 임시 파일**입니다. 어두운 무대 화면에 장면 이름이 적혀 있고, 음원은 화음 톤입니다.

## 실제 소재로 바꾸는 법

1. Kling(fal.ai) 클립 두 개를 같은 파일명으로 `assets/video/`에 덮어씁니다. 각각 5초 이상이어야 합니다.
2. 원곡에서 자른 10초 구간을 `assets/audio/song_10s.wav`로 덮어씁니다.
3. 가사는 `index.html`의 `#lyrics` 태그에 있는 `data-variable-values`를 고칩니다.
   - `line1`, `line2`: 가사. 두 줄로 나누려면 `\n`을 넣습니다.
   - `line1Start`, `line1End`, `line2Start`, `line2End`: 자막이 나오고 사라지는 초.
   - 원곡에서 노래가 시작하는 시점에 맞춰 조정합니다.

## 왜 이렇게 만들었나

- **줌(전진)은 생성 단계가 아니라 합성 단계에서 넣습니다.** Kling에는 고정 카메라로 생성을 요청하세요. 카메라가 움직이면 립싱크 품질이 흔들리기 쉽습니다. 움직임은 여기서 얹습니다.
- **영상 클립은 모두 무음, 소리는 원곡 트랙 하나만 씁니다.** 생성 클립에 섞여 들어온 소리와 원곡이 겹치지 않게 하기 위해서입니다.
- **컷 전환은 하드 컷이 기본값입니다.** 계획서대로 립싱크 싱크를 먼저 확인한 다음, 필요할 때만 크로스페이드를 켭니다.
  - 켜는 법: `index.html`에서 SHOT B를 `data-start="4.5" data-duration="5.5"`로 바꾸고, 스크립트의 `CROSSFADE`를 `true`로 바꿉니다.
- **색감 통일은 CSS 필터로 하지 않습니다.** HyperFrames 규칙상 영상 보정은 `npx hyperframes media-treatment`로 하거나, 최종 단계에서 CapCut으로 합니다.
- **한글 폰트**: Pretendard(무료, OFL 라이선스)를 `assets/fonts/`에 넣어 두어서 어느 컴퓨터에서 렌더해도 똑같이 나옵니다.

## 실행 (Node 22+, FFmpeg 필요)

```bash
cd jj-studio/hyperframes/my-shadow-10s
npx hyperframes check --json      # 규칙 위반 검사
npx hyperframes preview           # 미리보기(편집 화면)
npx hyperframes render            # mp4 출력
```

> 이 템플릿은 HyperFrames 0.9.96 공식 스킬 문서의 규칙에 맞춰 작성했습니다.
> 0.9.96에서 `check` 오류·경고 0건, 10초 mp4 렌더(1920×1080·30fps·음원 포함)까지 확인했습니다.

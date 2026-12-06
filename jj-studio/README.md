# JJ-STUDIO: API 연결 코드

계획서 2·4·5장의 1·2순위 API 연결 뼈대입니다. 모든 유료 호출은 **예산 가드**를 거칩니다.

| 파일 | 하는 일 |
|---|---|
| `api_connectors/fal_kling.py` | fal.ai Kling AI Avatar v2: 이미지와 음원을 넣어 가창 영상을 만듦 (제출 → 상태 확인 → 다운로드) |
| `api_connectors/gemini_video.py` | Gemini: 참고 영상(MP4 또는 YouTube 주소)의 컷 목록과 연출을 분석해 `.md` 로 저장 |
| `api_connectors/sync_lipsync.py` | Sync Labs: 영상에 음원을 맞춰 입 모양 보정 |
| `api_connectors/common.py` | 예산 가드, 제작 장부(`logs/ledger.jsonl`), 키·임시 URL 가리기, 다운로드 |
| `config/studio.toml` | 일·월 한도, 결재 기준, 모델 이름, **요금표** |

## 처음 한 번

```bash
cd jj-studio
pip install -r requirements.txt
cp .env.example .env        # FAL_KEY, GEMINI_API_KEY, SYNC_API_KEY 입력
```

그다음 `config/studio.toml`의 `[pricing]`을 **공식 요금표 값으로** 채웁니다.
값이 0이면 예상액을 계산할 수 없으므로 유료 호출이 전부 거부됩니다(일부러 이렇게 만들었습니다).

## 예산 가드 (코드로 막는 결재)

유료 호출 전에 아래 중 하나라도 걸리면 **호출하지 않고 멈춥니다.** 이유는 장부에 남습니다.
- 요금표 값이 비어 있음
- 건당 예상액이 `approval_over`를 넘는데 `--approve`가 없음(캡틴 결재 필요)
- 오늘 누적액이 `daily_limit`을 넘거나, 이번 달 누적액이 `monthly_limit`을 넘음
- 같은 장면(`--label`)을 `max_retries_per_job`회보다 많이 재생성하려 함

누적액은 실제 청구액(`actual`)이 기록돼 있으면 그 값을, 없으면 예상액을 씁니다.
fal·Sync는 응답에 청구액이 오지 않습니다. 각 대시보드에서 확인한 뒤 장부에 `actual`을 적어 주세요.
Gemini는 응답에 오는 토큰 수로 실제 비용을 자동 계산합니다.

## 쓰는 법: 먼저 `--dry-run`

`--dry-run`을 붙이면 호출 없이 요청 내용과 예상액만 보여줍니다.

```bash
# 1) 참고 영상 분석
python -m api_connectors.gemini_video --project 내그림자_test01 --label ref1 \
    --source "https://www.youtube.com/watch?v=..." --seconds 180 --dry-run

# 2) SHOT A 생성 (보컬 분리본 권장, 카메라 고정 지시)
python -m api_connectors.fal_kling --project 내그림자_test01 --label shotA \
    --image projects/내그림자_test01/02_images/front.png \
    --audio projects/내그림자_test01/01_audio/vocal_0-5s.wav \
    --prompt "static camera, baritone singing lyrically, warm golden stage light" --dry-run

# 3) 립싱크 비교 B안 (Kling 결과 → Sync)
python -m api_connectors.sync_lipsync --project 내그림자_test01 --label shotA_sync \
    --video <영상 공개 URL> --audio <음원 공개 URL> --seconds 5 --dry-run
```

결과 파일은 `projects/<프로젝트>/03_video/`, 분석 결과는 `04_edit/`에 저장됩니다.
생성된 클립은 `hyperframes/my-shadow-10s/assets/video/`로 복사하면 바로 합성할 수 있습니다.

## 검사

```bash
python -m unittest discover -s tests -t .   # 예산 가드 테스트 7개 (API 호출 없음)
```

## 아직 확인하지 않은 것

- **실제 API 호출은 아직 한 번도 하지 않았습니다.** 요청 형식은 각 공식 문서 기준입니다. 첫 실행에서 필드 이름이 바뀌었으면 고쳐야 할 수 있습니다.
  - fal: queue 제출 → `status_url` → `response_url` → `video.url`
  - Sync: `POST /v2/generate` → `outputUrl`
  - Gemini: `google-genai` SDK
- 모델 이름(`config/studio.toml [models]`)은 계정에서 실제로 쓸 수 있는 것으로 확인하세요.
- `.env`, `logs/`, `projects/`, `outputs/`는 `.gitignore`로 Git에서 제외됩니다.

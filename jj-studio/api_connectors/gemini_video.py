"""Gemini: 참고 영상(MP4 또는 공개 YouTube URL) → 장면 전환·시간대별 연출 분석.

결과는 projects/<프로젝트>/04_edit/analysis_<라벨>.md 로 저장된다.

예)
  python -m api_connectors.gemini_video --project 내그림자_test01 --label ref1 \
      --source "https://www.youtube.com/watch?v=..." --seconds 180 --dry-run
"""

from __future__ import annotations

import argparse
import json
import time

from .common import BudgetError, Ledger, get_key, load_config, mask, media_seconds, project_dir

DEFAULT_PROMPT = """이 영상을 뮤직비디오 연출 참고용으로 분석해 줘. 한국어로, 아래 형식만.
1) 컷 목록 표: 시작–끝(초) | 샷 크기(풀/미디엄/클로즈업) | 카메라 움직임 | 인물 동작·표정 | 조명·색감
2) 장면 전환 방식과 음악 구간(전주/절/후렴)과의 관계
3) 가창 장면의 입 모양·표정 연출에서 눈에 띄는 점
4) 〈내 그림자〉(남성 바리톤, 어두운 유럽풍 소극장, 황금빛 조명, 서정적) 10초 시험 제작에 가져올 만한 연출 3가지
"""


def run(args) -> dict:
    cfg = load_config()
    pr = cfg["pricing"]
    model = args.model or cfg["models"]["gemini_video"]
    is_url = args.source.startswith(("http://", "https://"))
    seconds = args.seconds or (None if is_url else media_seconds(args.source))
    if seconds is None:
        raise SystemExit("URL 영상은 --seconds 로 길이를 알려주세요 (비용 추정용).")
    in_tok = seconds * pr["gemini_tokens_per_video_second"]
    estimate = in_tok / 1e6 * pr["gemini_input_per_mtok"] + pr["gemini_max_output_tokens"] / 1e6 * pr["gemini_output_per_mtok"]
    prompt = open(args.prompt_file, encoding="utf-8").read() if args.prompt_file else DEFAULT_PROMPT

    if args.dry_run:
        return {"dry_run": True, "model": model, "source": args.source, "seconds": seconds,
                "est_input_tokens": int(in_tok), "estimate_usd": round(estimate, 4)}

    ledger = Ledger(config=cfg)
    job = ledger.guard(service="gemini", model=model, project=args.project, label=args.label, estimate=estimate, approve=args.approve)
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=get_key("GEMINI_API_KEY"))
        if is_url:  # 공개 YouTube URL (공식 문서상 프리뷰 기능)
            video_part = types.Part(file_data=types.FileData(file_uri=args.source))
        else:
            f = client.files.upload(file=args.source)
            while f.state and f.state.name == "PROCESSING":
                time.sleep(3)
                f = client.files.get(name=f.name)
            if f.state and f.state.name == "FAILED":
                raise RuntimeError("Gemini 파일 처리 실패")
            video_part = f

        resp = client.models.generate_content(
            model=model,
            contents=[video_part, prompt],
            config=types.GenerateContentConfig(max_output_tokens=pr["gemini_max_output_tokens"]),
        )
        u = resp.usage_metadata
        actual = ((u.prompt_token_count or 0) / 1e6 * pr["gemini_input_per_mtok"]
                  + (u.candidates_token_count or 0) / 1e6 * pr["gemini_output_per_mtok"])
        dest = project_dir(args.project, "04_edit") / f"analysis_{args.label}.md"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(f"# 참고 영상 분석: {args.label}\n\n출처: {args.source}\n모델: {model}\n\n{resp.text}\n", encoding="utf-8")
        ledger.update(job, status="completed", output=str(dest), actual=round(actual, 4),
                      tokens={"in": u.prompt_token_count, "out": u.candidates_token_count})
        return {"job_id": job.job_id, "file": str(dest), "actual_usd": round(actual, 4)}
    except Exception as e:
        ledger.update(job, status="failed", error=mask(str(e))[:500])
        raise


def main():
    p = argparse.ArgumentParser(description="Gemini 참고 영상 분석")
    p.add_argument("--project", required=True)
    p.add_argument("--label", required=True)
    p.add_argument("--source", required=True, help="로컬 MP4 경로 또는 공개 YouTube URL")
    p.add_argument("--seconds", type=float, help="URL일 때 영상 길이(초)")
    p.add_argument("--model")
    p.add_argument("--prompt-file", help="분석 지시문을 바꿀 때")
    p.add_argument("--approve", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()
    try:
        print(json.dumps(run(args), ensure_ascii=False, indent=2))
    except BudgetError as e:
        raise SystemExit(str(e))


if __name__ == "__main__":
    main()

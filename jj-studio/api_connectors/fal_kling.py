"""fal.ai · Kling AI Avatar v2 Standard: 이미지 + 음원 → 가창 영상.

흐름: 예산 가드 → 제출(queue) → request_id 로 상태 확인 → 결과 다운로드 → 장부 기록

예)
  python -m api_connectors.fal_kling --project 내그림자_test01 --label shotA \
      --image projects/내그림자_test01/02_images/front.png \
      --audio projects/내그림자_test01/01_audio/vocal_0-5s.wav \
      --prompt "static camera, baritone singing lyrically, warm golden stage light" --dry-run
"""

from __future__ import annotations

import argparse
import json

import requests

from .common import BudgetError, Ledger, download, get_key, load_config, mask, media_seconds, poll, project_dir

QUEUE = "https://queue.fal.run"


def to_url(path_or_url: str) -> str:
    """로컬 파일이면 fal 저장소에 올려 URL을 받는다. URL이면 그대로."""
    if path_or_url.startswith(("http://", "https://")):
        return path_or_url
    import fal_client  # 업로드할 때만 필요

    get_key("FAL_KEY")  # fal_client 는 FAL_KEY 환경변수를 읽는다
    return fal_client.upload_file(path_or_url)


def run(args) -> dict:
    cfg = load_config()
    model = cfg["models"]["fal_kling_avatar"]
    seconds = args.seconds or media_seconds(args.audio)
    estimate = seconds * cfg["pricing"]["fal_kling_avatar_per_second"]

    payload = {"image_url": args.image, "audio_url": args.audio}
    if args.prompt:
        payload["prompt"] = args.prompt

    if args.dry_run:
        return {"dry_run": True, "model": model, "seconds": round(seconds, 2), "estimate_usd": round(estimate, 4), "payload": payload}

    ledger = Ledger(config=cfg)
    job = ledger.guard(service="fal", model=model, project=args.project, label=args.label, estimate=estimate, approve=args.approve)

    headers = {"Authorization": f"Key {get_key('FAL_KEY')}", "Content-Type": "application/json"}
    try:
        payload["image_url"] = to_url(args.image)
        payload["audio_url"] = to_url(args.audio)
        r = requests.post(f"{QUEUE}/{model}", headers=headers, json=payload, timeout=60)
        r.raise_for_status()
        sub = r.json()
        ledger.update(job, status="submitted", request_id=sub["request_id"])
        print(f"[제출] {job.job_id}  request_id={sub['request_id']}")

        def check():
            s = requests.get(sub["status_url"], headers=headers, timeout=30)
            s.raise_for_status()
            st = s.json().get("status")
            print(f"  상태: {st}")
            return st == "COMPLETED", st

        poll(check, interval=args.interval, timeout=args.timeout, label=job.job_id)
        res = requests.get(sub["response_url"], headers=headers, timeout=60)
        res.raise_for_status()
        out = res.json()
        url = out["video"]["url"]
        dest = download(url, project_dir(args.project, "03_video") / f"{args.label}_{job.job_id}.mp4")
        ledger.update(job, status="completed", output=str(dest), actual=None,
                      note="실제 청구액은 fal 대시보드에서 확인 후 actual 기록")
        return {"job_id": job.job_id, "file": str(dest)}
    except Exception as e:
        ledger.update(job, status="failed", error=mask(str(e))[:500])
        raise


def main():
    p = argparse.ArgumentParser(description="fal.ai Kling AI Avatar v2: 이미지+음원 → 가창 영상")
    p.add_argument("--project", required=True)
    p.add_argument("--label", required=True, help="장면 이름 (예: shotA). 재생성 횟수 집계 기준")
    p.add_argument("--image", required=True, help="로컬 경로 또는 URL")
    p.add_argument("--audio", required=True, help="로컬 경로 또는 URL (보컬 분리본 권장)")
    p.add_argument("--prompt", default="")
    p.add_argument("--seconds", type=float, help="음원이 URL일 때 길이(초)")
    p.add_argument("--approve", action="store_true", help="결재 기준 초과 건을 캡틴이 승인함")
    p.add_argument("--dry-run", action="store_true", help="호출 없이 예상액과 요청 내용만 확인")
    p.add_argument("--interval", type=float, default=5)
    p.add_argument("--timeout", type=float, default=1800)
    args = p.parse_args()
    try:
        print(json.dumps(run(args), ensure_ascii=False, indent=2))
    except BudgetError as e:
        raise SystemExit(str(e))


if __name__ == "__main__":
    main()

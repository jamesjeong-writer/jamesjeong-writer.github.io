"""Sync Labs (sync.so): 영상 + 음원 → 입 모양 보정 영상.

파일럿 비교용: A) Kling만  B) Kling → Sync  C) 일반 생성 → Sync

예)
  python -m api_connectors.sync_lipsync --project 내그림자_test01 --label shotA_sync \
      --video https://.../shotA.mp4 --audio https://.../vocal_0-5s.wav --seconds 5 --dry-run

Sync API 는 공개 URL 입력을 받는다. 로컬 파일은 먼저 Drive·fal 저장소 등에 올려 URL을 만든다.
"""

from __future__ import annotations

import argparse
import json

import requests

from .common import BudgetError, Ledger, download, get_key, load_config, mask, media_seconds, poll, project_dir

API = "https://api.sync.so/v2"


def run(args) -> dict:
    cfg = load_config()
    model = args.model or cfg["models"]["sync_lipsync"]
    seconds = args.seconds or media_seconds(args.audio)
    estimate = seconds * cfg["pricing"]["sync_lipsync_per_second"]
    payload = {
        "model": model,
        "input": [{"type": "video", "url": args.video}, {"type": "audio", "url": args.audio}],
        "options": {"sync_mode": args.sync_mode},
    }
    if args.dry_run:
        return {"dry_run": True, "model": model, "seconds": round(seconds, 2), "estimate_usd": round(estimate, 4), "payload": payload}

    ledger = Ledger(config=cfg)
    job = ledger.guard(service="sync", model=model, project=args.project, label=args.label, estimate=estimate, approve=args.approve)
    headers = {"x-api-key": get_key("SYNC_API_KEY"), "Content-Type": "application/json"}
    try:
        r = requests.post(f"{API}/generate", headers=headers, json=payload, timeout=60)
        r.raise_for_status()
        gen_id = r.json()["id"]
        ledger.update(job, status="submitted", request_id=gen_id)
        print(f"[제출] {job.job_id}  generation_id={gen_id}")

        def check():
            s = requests.get(f"{API}/generate/{gen_id}", headers=headers, timeout=30)
            s.raise_for_status()
            body = s.json()
            st = body.get("status")
            print(f"  상태: {st}")
            if st in ("FAILED", "REJECTED", "CANCELED", "TIMED_OUT"):
                raise RuntimeError(f"Sync 생성 실패: {st} {body.get('error', '')}")
            return st == "COMPLETED", body

        body = poll(check, interval=args.interval, timeout=args.timeout, label=job.job_id)
        dest = download(body["outputUrl"], project_dir(args.project, "03_video") / f"{args.label}_{job.job_id}.mp4")
        ledger.update(job, status="completed", output=str(dest), actual=None,
                      note="실제 청구액은 sync.so 대시보드에서 확인 후 actual 기록")
        return {"job_id": job.job_id, "file": str(dest)}
    except Exception as e:
        ledger.update(job, status="failed", error=mask(str(e))[:500])
        raise


def main():
    p = argparse.ArgumentParser(description="Sync Labs 립싱크")
    p.add_argument("--project", required=True)
    p.add_argument("--label", required=True)
    p.add_argument("--video", required=True, help="공개 URL")
    p.add_argument("--audio", required=True, help="공개 URL 또는 길이 측정용 로컬 경로")
    p.add_argument("--seconds", type=float)
    p.add_argument("--model", help="기본값은 config/studio.toml")
    p.add_argument("--sync-mode", default="cut_off", help="영상·음원 길이가 다를 때 처리 (cut_off, loop, bounce 등)")
    p.add_argument("--approve", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--interval", type=float, default=5)
    p.add_argument("--timeout", type=float, default=1800)
    args = p.parse_args()
    try:
        print(json.dumps(run(args), ensure_ascii=False, indent=2))
    except BudgetError as e:
        raise SystemExit(str(e))


if __name__ == "__main__":
    main()

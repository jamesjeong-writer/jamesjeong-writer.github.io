"""공통 도구: 설정·키 읽기, 예산 가드, 제작 장부(JSONL), 로그 가리기, 상태 확인, 다운로드."""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import time
import tomllib
import uuid
from dataclasses import dataclass
from pathlib import Path

import requests

STUDIO_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = STUDIO_ROOT / "config" / "studio.toml"
LEDGER_PATH = STUDIO_ROOT / "logs" / "ledger.jsonl"


class BudgetError(RuntimeError):
    """예산 한도·결재 기준에 걸려 호출을 멈춤."""


def load_config(path: Path = CONFIG_PATH) -> dict:
    with open(path, "rb") as f:
        return tomllib.load(f)


def get_key(name: str) -> str:
    """.env 또는 환경변수에서 키를 읽는다. 값은 절대 출력하지 않는다."""
    try:
        from dotenv import load_dotenv

        load_dotenv(STUDIO_ROOT / ".env")
    except ImportError:
        pass
    value = os.environ.get(name, "").strip()
    if not value:
        raise SystemExit(f"[키 없음] {name} 이(가) .env 에 없습니다. .env.example 을 참고하세요.")
    return value


# ---------- 로그 가리기 ----------
_SECRET_PATTERNS = [
    (re.compile(r"(Key|Bearer)\s+[A-Za-z0-9_\-:.]+"), r"\1 ***"),
    (re.compile(r"(api[_-]?key=)[^&\s]+", re.I), r"\1***"),
    (re.compile(r"(https?://[^\s?\"']+)\?[^\s\"']*"), r"\1?***"),  # 임시 URL 서명값
]


def mask(text: str) -> str:
    for pat, rep in _SECRET_PATTERNS:
        text = pat.sub(rep, text)
    return text


# ---------- 제작 장부 + 예산 가드 ----------
@dataclass
class Job:
    job_id: str
    service: str
    model: str
    project: str
    estimate: float


class Ledger:
    """logs/ledger.jsonl 에 작업 ID, 시각, 모델, 상태, 예상·실제 비용을 한 줄씩 남긴다."""

    def __init__(self, path: Path = LEDGER_PATH, config: dict | None = None):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.cfg = config or load_config()
        self.budget = self.cfg["budget"]

    def _rows(self):
        if not self.path.exists():
            return []
        with open(self.path, encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]

    def _write(self, row: dict):
        row["at"] = dt.datetime.now().isoformat(timespec="seconds")
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(mask(json.dumps(row, ensure_ascii=False)) + "\n")

    def spent(self, since: dt.date) -> float:
        """since 이후 '예약(started)'된 작업의 비용 합. 실제 비용이 있으면 실제, 없으면 예상."""
        latest: dict[str, dict] = {}
        for r in self._rows():
            latest.setdefault(r["job_id"], {}).update(r)
        total = 0.0
        for r in latest.values():
            if dt.date.fromisoformat(r["at"][:10]) < since or r.get("status") == "blocked":
                continue
            total += float(r.get("actual") if r.get("actual") is not None else r.get("estimate", 0))
        return total

    def attempts(self, project: str, label: str) -> int:
        return sum(1 for r in self._rows() if r.get("project") == project and r.get("label") == label and r.get("status") == "started")

    def guard(self, *, service: str, model: str, project: str, label: str, estimate: float, approve: bool) -> Job:
        """호출 전 검사. 통과하면 작업 ID를 발급하고 장부에 'started' 로 예약한다."""
        today = dt.date.today()
        problems = []
        if estimate <= 0:
            problems.append("요금표 값이 비어 있어 예상액을 계산할 수 없습니다 (config/studio.toml [pricing]).")
        if estimate > self.budget["approval_over"] and not approve:
            problems.append(f"건당 예상 ${estimate:.2f} > 결재 기준 ${self.budget['approval_over']:.2f}: 캡틴 결재 후 --approve 로 다시 실행.")
        day = self.spent(today)
        if day + estimate > self.budget["daily_limit"]:
            problems.append(f"오늘 누적 ${day:.2f} + 이번 ${estimate:.2f} > 일 한도 ${self.budget['daily_limit']:.2f}")
        month = self.spent(today.replace(day=1))
        if month + estimate > self.budget["monthly_limit"]:
            problems.append(f"이번 달 누적 ${month:.2f} + 이번 ${estimate:.2f} > 월 한도 ${self.budget['monthly_limit']:.2f}")
        tries = self.attempts(project, label)
        if tries > self.budget["max_retries_per_job"]:
            problems.append(f"'{label}' 재생성 {tries}회: 허용 {self.budget['max_retries_per_job']}회 초과. 실패 원인부터 기록하세요.")

        job = Job(job_id=f"{service}-{uuid.uuid4().hex[:8]}", service=service, model=model, project=project, estimate=round(estimate, 4))
        if problems:
            self._write({"job_id": job.job_id, "service": service, "model": model, "project": project, "label": label,
                         "status": "blocked", "estimate": job.estimate, "reason": problems})
            raise BudgetError("호출을 멈췄습니다:\n  - " + "\n  - ".join(problems))
        self._write({"job_id": job.job_id, "service": service, "model": model, "project": project, "label": label,
                     "status": "started", "estimate": job.estimate})
        return job

    def update(self, job: Job, **fields):
        self._write({"job_id": job.job_id, "service": job.service, "model": job.model, "project": job.project, **fields})


# ---------- 상태 확인·다운로드 ----------
def poll(check, *, interval: float = 5.0, timeout: float = 1800.0, label: str = ""):
    """check() 가 (done: bool, payload) 를 돌려줄 때까지 기다린다."""
    start = time.time()
    while True:
        done, payload = check()
        if done:
            return payload
        if time.time() - start > timeout:
            raise TimeoutError(f"{label} 시간 초과 ({timeout:.0f}초)")
        time.sleep(interval)


def download(url: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(url, stream=True, timeout=120) as r:
        r.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    return dest


def media_seconds(path: str | Path) -> float:
    """ffprobe 로 로컬 음원·영상 길이(초)를 잰다."""
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    )
    return float(out.stdout.strip())


def project_dir(project: str, sub: str) -> Path:
    return STUDIO_ROOT / "projects" / project / sub

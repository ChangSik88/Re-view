"""cron-job.org에서 서버 깨우기 크론의 상태와 실행 이력을 가져와 cron_runs에 옮긴다. 읽기만 한다."""

import asyncio
import logging
import os
from datetime import datetime, timedelta, timezone

import httpx

from app.repositories.opsRepository import OpsRepository

logger = logging.getLogger(__name__)
API = "https://api.cron-job.org"
CRON_TARGET = "dreamdiary-h8zy.onrender.com/item/list"
# 한 번에 두 번 호출하고 하루 한도는 100회다. 이력은 최근 50회(10분 간격이면 약 8시간)만 준다.
MIN_INTERVAL = timedelta(minutes=30)
LOOP_SECONDS = 3600


class CronHistoryService:
    def __init__(self):
        self.repo = OpsRepository()
        self.enabled: bool | None = None  # cron-job.org에서 켜져 있는지. 못 가져왔으면 None
        self.fetched_at: datetime | None = None
        self.error: str | None = "아직 가져오지 않았습니다."
        self._tried_at: datetime | None = None

    # 예외를 밖으로 내지 않는다. 실패해도 해몽과 관리 페이지의 나머지는 그대로 동작한다.
    async def refresh(self) -> None:
        key = os.getenv("CRONJOB_API_KEY")
        if not key:
            self.error = "CRONJOB_API_KEY가 설정되지 않았습니다."
            return
        now = datetime.now(timezone.utc)
        if self._tried_at and now - self._tried_at < MIN_INTERVAL:
            return
        self._tried_at = now
        try:
            async with httpx.AsyncClient(
                base_url=API, headers={"Authorization": f"Bearer {key}"}, timeout=10
            ) as client:
                jobs = (await client.get("/jobs")).raise_for_status().json()["jobs"]
                matched = [j for j in jobs if CRON_TARGET in j["url"]]
                if not matched:
                    self.enabled, self.error = None, "cron-job.org에 이 서버를 부르는 작업이 없습니다."
                    return
                job = max(matched, key=lambda j: j["enabled"])  # 여러 개면 켜진 것을 고른다
                history = (await client.get(f"/jobs/{job['jobId']}/history")).raise_for_status().json()["history"]
            await self.repo.save_cron_runs([
                {
                    "planned_at": datetime.fromtimestamp(h["datePlanned"], timezone.utc),
                    "status": h["status"],
                    "http_status": h["httpStatus"] or None,
                    "duration_ms": h["duration"],
                }
                for h in history
            ])
            self.enabled, self.fetched_at, self.error = job["enabled"], now, None
        except Exception as e:
            # 예외 메시지에는 요청 정보가 섞일 수 있어 종류만 남긴다.
            self.enabled, self.error = None, f"cron-job.org에서 가져오지 못했습니다({type(e).__name__})."
            logger.warning("크론 이력 수집 실패: %s", type(e).__name__)

    async def run_forever(self) -> None:
        while True:
            await self.refresh()
            await asyncio.sleep(LOOP_SECONDS)


cron_history_service = CronHistoryService()

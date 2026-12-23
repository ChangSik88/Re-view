"""해몽 호출의 결과와 소요 시간을 남긴다. 꿈 원문, 태그, IP, 사용자를 구분하는 값, 예외 메시지는 저장하지 않는다."""

import logging
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone

from app.repositories.aiCallLogRepository import AiCallLogRepository

logger = logging.getLogger(__name__)
_PROCESS_STARTED = time.monotonic()


@dataclass
class AiCall:
    """호출 한 번의 기록. 라우터가 만들고 DemoService와 TarotService가 채운다."""

    source: str
    called_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    uptime_s: int = field(default_factory=lambda: int(time.monotonic() - _PROCESS_STARTED))
    outcome: str = "error"
    error_type: str | None = None
    total_ms: int = 0
    extract_ms: int | None = None
    write_ms: int | None = None


def elapsed_ms(started: float) -> int:
    return round((time.monotonic() - started) * 1000)


class AiCallLogService:
    def __init__(self):
        self.repo = AiCallLogRepository()

    # 응답을 보낸 뒤 BackgroundTasks로 돈다. 저장에 실패해도 해몽에는 영향이 없다.
    async def record(self, call: AiCall) -> None:
        try:
            await self.repo.create(asdict(call))
        except Exception as e:
            logger.warning("해몽 호출 기록 실패: %s", type(e).__name__)

import asyncio
import os
from datetime import date, datetime, time, timedelta, timezone
from time import monotonic
from typing import Dict, Optional, Tuple

from google.genai.errors import ClientError

from app.repositories.demoRepository import DemoRepository
from app.core.ai.dreamKeywordHarness import DreamCase, load_dream_tags
from app.services.aiCallLogService import AiCall, elapsed_ms
from app.services.tarotService import TagNotListedError, TarotService
from app.schemas.demoSchema import DemoRankingResponse, DemoRankingItem, DemoTarotResponse

# 한국은 DST가 없어 고정 오프셋으로 충분하다.
# ZoneInfo("Asia/Seoul")은 Windows에 IANA tz DB가 없어 로컬 개발 시 실패한다.
KST = timezone(timedelta(hours=9))
VISITOR_DAILY_LIMIT = 3
# 결과 생성(Gemini 2회와 재시도 포함) 전체의 상한. 평소 약 5초(실측 4.7초)라 12초면 여유가 있고,
# 재시도로 수십 초씩 늘어지는 경우(실측 47초)는 끊고 횟수를 되돌린다.
# 웹이 요청을 끊는 60초보다 충분히 짧아 결과를 못 본 사용자의 횟수가 차감되는 일도 없다.
TAROT_TIMEOUT_SECONDS = 12


class DemoRateLimitError(Exception):
    def __init__(self, reason: str):
        self.reason = reason


class DemoUnavailableError(Exception):
    def __init__(self, reason: Optional[str] = None):
        self.reason = reason


def _gemini_quota_reason(e: Optional[BaseException]) -> Optional[str]:
    """Gemini 한도 초과(429)면 "ai_daily" 또는 "ai_minute"를, 다른 실패면 None을 돌려준다.

    langchain은 google.genai의 ClientError를 ChatGoogleGenerativeAIError로 감싸 raise from 하므로
    원래 예외는 __cause__ 사슬에 있다. 분 단위와 하루 단위는 둘 다 429이고, 응답 본문(details)의
    quotaId(...PerMinute..., ...PerDay...)만 다르다. 본문 형식이 예상과 달라도 다시 시도할 수 있는
    분 단위 쪽으로 보낸다.
    """
    while e is not None:
        if isinstance(e, ClientError) and e.code == 429:
            return "ai_daily" if "PerDay" in str(e.details) else "ai_minute"
        e = e.__cause__
    return None


def _failure_outcome(e: Exception) -> str:
    if isinstance(e, TimeoutError):
        return "timeout"
    if isinstance(e, TagNotListedError):
        return "tag_invalid"
    return _gemini_quota_reason(e) or "error"


def _today_kst() -> date:
    """카운터 키·비교용 KST 날짜(메모리 안에서만 쓴다)."""
    return datetime.now(KST).date()


def _today_kst_for_db() -> datetime:
    """DB의 @db.Date 컬럼에 넘길 값. Prisma Python이 date를 직렬화하지 못해
    naive datetime(자정)으로 변환한다. tz-aware면 UTC 변환으로 날짜가 밀린다."""
    return datetime.combine(_today_kst(), time.min)


class DemoService:
    def __init__(self):
        self.demo_repo = DemoRepository()
        self.tarot_service = TarotService()
        # 프로세스 메모리 카운터. Render 무료는 단일 인스턴스라 Redis 불필요.
        # 재배포·슬립 재시작 시 초기화되는 것은 허용된 한계(스펙 3.4).
        # 키는 IP가 아니라 방문자 ID(클라이언트가 localStorage에 만들어 헤더로 보내는
        # 값)다. IP는 공유 와이파이·CGNAT 뒤에서 여러 방문자가 같은 값을 갖게 되어
        # 정당한 사용자를 오탐 차단하는 문제가 있었다(ADR 0002).
        self._visitor_counts: Dict[str, Tuple[date, int]] = {}
        self._global_count: Tuple[date, int] = (_today_kst(), 0)
        self._global_limit = int(os.getenv("DEMO_DAILY_GLOBAL_LIMIT", "300"))

    def _get_visitor_count(self, visitor_id: str) -> int:
        today = _today_kst()
        last_date, count = self._visitor_counts.get(visitor_id, (today, 0))
        return count if last_date == today else 0

    def _get_global_count(self) -> int:
        today = _today_kst()
        last_date, count = self._global_count
        return count if last_date == today else 0

    def _increment_visitor(self, visitor_id: str) -> int:
        today = _today_kst()
        new_count = self._get_visitor_count(visitor_id) + 1
        self._visitor_counts[visitor_id] = (today, new_count)
        return new_count

    def _increment_global(self) -> None:
        today = _today_kst()
        self._global_count = (today, self._get_global_count() + 1)

    # 되돌리기는 증가 당시의 날짜(counted_date)를 받는다. 증가와 되돌리기 사이에는
    # LLM 호출(수 초)이 있어 그 사이 KST 자정을 넘길 수 있는데, 그러면 카운터는 이미
    # 새 날짜로 리셋됐고 거기 쌓인 값은 다른 요청의 것이다. 그때 빼면 남의 카운트를
    # 지우게 되므로, 날짜가 바뀌었으면 아무것도 하지 않는다(내 증가분은 이미 사라졌다).
    def _decrement_visitor(self, visitor_id: str, counted_date: date) -> None:
        stored_date, count = self._visitor_counts.get(visitor_id, (counted_date, 0))
        if stored_date != counted_date:
            return
        self._visitor_counts[visitor_id] = (stored_date, max(0, count - 1))

    def _decrement_global(self, counted_date: date) -> None:
        stored_date, count = self._global_count
        if stored_date != counted_date:
            return
        self._global_count = (stored_date, max(0, count - 1))

    @staticmethod
    def _clean_dream(dream: str) -> str:
        dream = dream.strip()
        if not (1 <= len(dream) <= 500):
            raise ValueError("꿈 내용은 1~500자로 입력해 주세요.")
        return dream

    def _reserve(self, visitor_id: str, limit_visitor: bool) -> Tuple[date, int]:
        # 확인과 증가 사이에 await를 두지 않는다. asyncio는 단일 스레드라 await가 없는
        # 구간은 원자적이다. 증가를 LLM 호출 뒤로 미루면 그 await에서 다른 요청들이
        # 전부 '증가 이전' 카운터를 보고 통과해 상한이 동시 요청 수만큼 새어나간다.
        if limit_visitor and self._get_visitor_count(visitor_id) >= VISITOR_DAILY_LIMIT:
            raise DemoRateLimitError("visitor")
        if self._get_global_count() >= self._global_limit:
            raise DemoRateLimitError("global")

        counted_date = _today_kst()
        new_visitor_count = self._increment_visitor(visitor_id) if limit_visitor else 0
        self._increment_global()
        return counted_date, new_visitor_count

    def _release(self, visitor_id: str, counted_date: date, limit_visitor: bool) -> None:
        # 실패한 시도가 사용자의 하루 한도를 깎지 않도록 되돌린다.
        if limit_visitor:
            self._decrement_visitor(visitor_id, counted_date)
        self._decrement_global(counted_date)

    async def _count_tag(self, tag: str) -> None:
        try:
            await self.demo_repo.increment_category_count(_today_kst_for_db(), tag)
        except Exception as e:
            # 랭킹 집계는 부가 기능이다. 여기서 실패해도 해몽 결과는 그대로 돌려준다.
            print(f"데모 랭킹 집계 실패: {e}")

    # limit_visitor=False는 검증된 미니앱 토큰 요청이다. 방문자 하루 한도를 건너뛰고 전체 한도만 센다.
    # 결과와 소요 시간은 call에 적고, 저장은 라우터가 응답 뒤에 한다.
    async def tarot(
        self, dream: str, visitor_id: str, call: AiCall, limit_visitor: bool = True
    ) -> Tuple[DemoTarotResponse, list[DreamCase]]:
        dream = self._clean_dream(dream)
        try:
            counted_date, new_visitor_count = self._reserve(visitor_id, limit_visitor)
        except DemoRateLimitError as e:
            call.outcome = f"limit_{e.reason}"
            raise

        started = monotonic()

        try:
            # 시간이 넘으면 진행 중인 Gemini 호출을 취소하고 TimeoutError를 낸다. 아래 except가
            # 다른 실패와 똑같이 횟수를 되돌리고 503으로 바꾼다.
            reading, cases = await asyncio.wait_for(
                self.tarot_service.create_reading(dream, call), timeout=TAROT_TIMEOUT_SECONDS
            )
            call.outcome = "ok"
        except Exception as e:
            call.outcome = _failure_outcome(e)
            call.error_type = type(e).__name__[:100]
            self._release(visitor_id, counted_date, limit_visitor)
            print(f"데모 타로 해몽 처리 실패: {type(e).__name__}")
            raise DemoUnavailableError(_gemini_quota_reason(e))
        finally:
            call.total_ms = elapsed_ms(started)

        await self._count_tag(reading.tag)
        response = DemoTarotResponse(
            **reading.model_dump(),
            remaining=VISITOR_DAILY_LIMIT - new_visitor_count,
        )
        return response, cases

    async def get_ranking(self) -> DemoRankingResponse:
        # 현재 태그 목록에 있는 행만 센다. 태그 전환 전의 옛 카테고리 행(뱀, 이빨 등)과
        # 나중에 목록에서 빠진 태그는 DB에 남아도 랭킹에 나오지 않는다.
        tags = load_dream_tags()
        rows = await self.demo_repo.get_today_ranking(_today_kst_for_db(), list(tags))
        items = [
            DemoRankingItem(
                rank=i + 1,
                tag=row.category,
                definition=tags[row.category]["definition"],
                explanation=tags[row.category]["explanation"],
            )
            for i, row in enumerate(rows)
        ]
        return DemoRankingResponse(date=_today_kst().isoformat(), items=items)

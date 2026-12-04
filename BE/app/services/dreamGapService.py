"""모든 해몽 요청의 장면을 익명 단어와 나이트루틴 연결 신호로만 남긴다.

꿈 원문, 장면 문장, 고유명사, 식별키, 시각은 저장하지도 로그에 남기지도 않는다.
설계: docs/50-specs/2026-12-03-dream-gap-collection-design.md
"""

import logging
import os
import re
import unicodedata
import uuid
from datetime import datetime, time, timedelta, timezone

from app.core.ai.dreamGapJudge import (
    EMOTIONS,
    LIFE_DOMAINS,
    MIND_STATES,
    PERSON_TYPES,
    REASONS,
    SceneJudgement,
    judge_dream_gaps,
)
from app.core.ai.dreamKeywordHarness import DreamCase, load_dream_tags, match_case
from app.repositories.dreamGapRepository import DreamGapRepository

logger = logging.getLogger(__name__)

KST = timezone(timedelta(hours=9))
_WORD = re.compile(r"[가-힣]{1,8}")
_UNKNOWN_WORD = re.compile(r"[가-힣]{1,12}|[가-힣A-Za-z]{2,12}")


def _enabled() -> bool:
    return os.getenv("DREAM_FEATURES_ENABLED", "").strip().lower() == "true"


def _clean_word(value: str | None) -> str | None:
    word = unicodedata.normalize("NFC", value or "").strip()
    return word if _WORD.fullmatch(word) else None


def _clean_unknown_word(value: str | None) -> str | None:
    word = unicodedata.normalize("NFC", value or "").strip()
    if not _UNKNOWN_WORD.fullmatch(word):
        return None
    return word.upper() if word.isascii() else word


def _clean_words(values: list[str], cleaner, limit: int) -> list[str]:
    return list(dict.fromkeys(w for w in map(cleaner, values) if w))[:limit]


def _week_start_for_db() -> datetime:
    """KST 기준 이번 주 월요일. @db.Date 컬럼이라 naive datetime(자정)으로 넘긴다."""
    today = datetime.now(KST).date()
    return datetime.combine(today - timedelta(days=today.weekday()), time.min)


def build_rows(judgements: list[SceneJudgement], matches: list[tuple], tag: str, source: str) -> list[dict]:
    """판정 결과를 서버 필터에 통과시켜 저장할 행으로 바꾼다. matches는 장면 순서대로의 match_case 결과다."""
    dream_id = str(uuid.uuid4())
    week_start = _week_start_for_db()
    rows: dict[int, dict] = {}
    for item in judgements:
        number = item.scene_number
        if item.reason not in REASONS or not 1 <= number <= len(matches) or number in rows:
            continue
        object_words = _clean_words(item.object_words, _clean_word, 3)
        action_words = _clean_words(item.action_words, _clean_word, 3)
        context_words = _clean_words(item.context_words, _clean_word, 5)
        unknown_words = _clean_words(item.unknown_words, _clean_unknown_word, 5)
        place_word = _clean_word(item.place_word)
        object_node, action_node, node, path = matches[number - 1]
        if not (object_words or action_words or place_word or context_words or unknown_words or object_node or action_node):
            continue
        person_types = list(dict.fromkeys(p for p in item.person_types if p in PERSON_TYPES))[:3]
        emotions = list(dict.fromkeys(e for e in item.emotions if e in EMOTIONS))[:3]
        rows[number] = {
            "dream_id": dream_id,
            "week_start": week_start,
            "source": source,
            "reason": item.reason,
            "object_words": object_words,
            "action_words": action_words,
            "context_words": context_words,
            "unknown_words": unknown_words,
            "place_word": place_word,
            "person_types": person_types,
            "emotions": emotions,
            "life_domain": item.life_domain if item.life_domain in LIFE_DOMAINS else None,
            "mind_state": item.mind_state if item.mind_state in MIND_STATES else None,
            "object_node": object_node,
            "action_node": action_node,
            "tag": node["tag"] if node else tag,
            "match_path": path,
        }
    return list(rows.values())


class DreamGapService:
    def __init__(self):
        self.repo = DreamGapRepository()

    # 해몽 응답을 보낸 뒤 BackgroundTasks로 돈다. 어떤 실패든 이 건만 버린다.
    async def collect(self, dream: str, cases: list[DreamCase], tag: str, source: str) -> None:
        if not _enabled() or not cases:
            return
        try:
            matches = [match_case(case.object, case.action) for case in cases]
            judgement = await judge_dream_gaps(
                dream,
                [(case.scene, match[2]) for case, match in zip(cases, matches)],
                f"{tag}: {load_dream_tags()[tag]['definition']}",
            )
            rows = build_rows(judgement.scenes, matches, tag, source)
            if rows:
                await self.repo.create_many(rows)
        except Exception as e:
            # 예외 메시지에는 모델 출력(꿈의 단어)이 섞일 수 있어 종류만 남긴다.
            logger.warning("익명 장면 수집 실패: %s", type(e).__name__)

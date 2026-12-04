"""설명이 부족했던 꿈 장면을 익명 단어로만 남긴다.

꿈 원문, 장면 문장, 식별키는 저장하지도 로그에 남기지도 않는다.
설계: docs/50-specs/2026-12-03-dream-gap-collection-design.md
"""

import logging
import os
import re
import unicodedata
import uuid
from datetime import datetime, time, timedelta, timezone

from app.core.ai.dreamGapJudge import EMOTIONS, PERSON_TYPES, SceneJudgement, judge_dream_gaps
from app.core.ai.dreamKeywordHarness import DreamCase, load_dream_tags, match_case
from app.repositories.dreamGapRepository import DreamGapRepository

logger = logging.getLogger(__name__)

KST = timezone(timedelta(hours=9))
_WORD = re.compile(r"[가-힣]{1,8}")


def _enabled() -> bool:
    return os.getenv("DREAM_FEATURES_ENABLED", "").strip().lower() == "true"


def _clean_word(value: str | None) -> str | None:
    word = unicodedata.normalize("NFC", value or "").strip()
    return word if _WORD.fullmatch(word) else None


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
        if item.reason == "ok" or not 1 <= number <= len(matches) or number in rows:
            continue
        object_word = _clean_word(item.object_word)
        action_word = _clean_word(item.action_word)
        place_word = _clean_word(item.place_word)
        context_words = list(dict.fromkeys(w for w in map(_clean_word, item.context_words) if w))[:3]
        if not (object_word or action_word or place_word or context_words):
            continue
        object_node, action_node, node, path = matches[number - 1]
        rows[number] = {
            "dream_id": dream_id,
            "week_start": week_start,
            "source": source,
            "reason": item.reason,
            "object_word": object_word,
            "action_word": action_word,
            "context_words": context_words,
            "place_word": place_word,
            "person_type": item.person_type if item.person_type in PERSON_TYPES else None,
            "emotion": item.emotion if item.emotion in EMOTIONS else None,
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
            logger.warning("설명 부족 장면 수집 실패: %s", type(e).__name__)

"""demo_dream_gaps 집계와 보관 기간 관리. BE/scripts/의 두 스크립트가 쓴다."""

import json
from collections import Counter, defaultdict
from datetime import datetime, time, timedelta, timezone
from pathlib import Path

from app.repositories.dreamGapRepository import DreamGapRepository

KST = timezone(timedelta(hours=9))
RETENTION_DAYS = 365
NOTICE_DAYS = 30
MIN_WORD_DREAMS = 3  # 이보다 적은 꿈에서 나온 단어는 보고서에 쓰지 않는다.
_NODES_FILE = Path(__file__).resolve().parents[1] / "data" / "dream_nodes.json"
_DEFAULT_REASON_ORDER = [
    ("ok", False),
    ("no_match", True),
    ("context_mismatch", True),
    ("underexplained", True),
    ("new_word", True),
]


def _days_ago(days: int) -> datetime:
    return datetime.combine(datetime.now(KST).date() - timedelta(days=days), time.min)


def _words(row) -> list[str]:
    return list(
        dict.fromkeys(
            w
            for w in (
                *row.object_words,
                *row.action_words,
                row.place_word,
                *row.context_words,
                *row.unknown_words,
            )
            if w
        )
    )


def _listed_words() -> set[str]:
    # 하네스를 거치지 않고 읽는다. 하네스는 불러올 때 Gemini 키가 필요한데 보고에는 필요 없다.
    nodes = json.loads(_NODES_FILE.read_text(encoding="utf-8"))["nodes"]
    return {name for node in nodes for name in (node["keyword"], *node["aliases"])}


def _needs_update(row, update_map: dict[str, bool]) -> bool:
    reason_obj = getattr(row, "DreamGapReason", None)
    if reason_obj is not None:
        return bool(reason_obj.needs_node_update)
    return update_map.get(row.reason, row.reason != "ok")


def build_report(rows, reasons=None) -> str:
    reason_meta = (
        [(r.code, r.needs_node_update) for r in reasons] if reasons else _DEFAULT_REASON_ORDER
    )
    update_map = dict(reason_meta)

    dreams_by_word: dict[str, set[str]] = defaultdict(set)
    dreams_by_unknown: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        for word in _words(row):
            dreams_by_word[word].add(row.dream_id)
        for word in row.unknown_words:
            if word:
                dreams_by_unknown[word].add(row.dream_id)
    frequent = {w for w, dreams in dreams_by_word.items() if len(dreams) >= MIN_WORD_DREAMS}
    frequent_unknown = {w for w, dreams in dreams_by_unknown.items() if len(dreams) >= MIN_WORD_DREAMS}
    listed = _listed_words()

    gap_rows = [r for r in rows if _needs_update(r, update_map)]
    ok_rows = len(rows) - len(gap_rows)

    lines = [
        "# 해몽 전수 익명 수집 보고",
        "",
        f"전체 {len(rows)}행 (노드 보완 대상 {len(gap_rows)}행, 정상 매칭 {ok_rows}행), 꿈 {len({r.dream_id for r in rows})}건",
    ]

    lines += ["", "## reason별 건수", "", "| reason | 구분 | web | miniapp | 합계 |", "|---|---|---|---|---|"]
    by_reason = Counter((r.reason, r.source) for r in rows)
    for code, needs_update in reason_meta:
        kind = "노드 보완" if needs_update else "일반 분석"
        web, mini = by_reason[(code, "web")], by_reason[(code, "miniapp")]
        lines.append(f"| {code} | {kind} | {web} | {mini} | {web + mini} |")

    lines += [
        "",
        f"## 목록에 없는 단어 (꿈 {MIN_WORD_DREAMS}건 이상)",
        "",
        "| 단어 | 꿈 수 | reason(행) | 매칭 노드(행) |",
        "|---|---|---|---|",
    ]
    for word in sorted(frequent - listed, key=lambda w: (-len(dreams_by_word[w]), w)):
        hits = [r for r in rows if word in _words(r)]
        reasons_cnt = Counter(r.reason for r in hits)
        nodes = Counter(n for r in hits for n in (r.object_node, r.action_node) if n)
        lines.append(
            f"| {word} | {len(dreams_by_word[word])} | "
            f"{', '.join(f'{k} {v}' for k, v in reasons_cnt.most_common())} | "
            f"{', '.join(f'{k} {v}' for k, v in nodes.most_common(5))} |"
        )

    lines += [
        "",
        f"## 신조어 및 사전 외 단어 (꿈 {MIN_WORD_DREAMS}건 이상)",
        "",
        "| 단어 | 꿈 수 | reason(행) |",
        "|---|---|---|",
    ]
    for word in sorted(frequent_unknown, key=lambda w: (-len(dreams_by_unknown[w]), w)):
        hits = [r for r in rows if word in r.unknown_words]
        reasons_cnt = Counter(r.reason for r in hits)
        lines.append(
            f"| {word} | {len(dreams_by_unknown[word])} | "
            f"{', '.join(f'{k} {v}' for k, v in reasons_cnt.most_common())} |"
        )

    emotion_cnt = Counter(e for r in rows for e in r.emotions)
    domain_cnt = Counter(r.life_domain for r in rows if r.life_domain)
    mind_cnt = Counter(r.mind_state for r in rows if r.mind_state)
    person_cnt = Counter(p for r in rows for p in r.person_types)
    lines += [
        "",
        "## 나이트루틴 연결 분포",
        "",
        f"- 감정: {', '.join(f'{k} {v}' for k, v in emotion_cnt.most_common()) or '없음'}",
        f"- 일상 영역: {', '.join(f'{k} {v}' for k, v in domain_cnt.most_common()) or '없음'}",
        f"- 마음 상태: {', '.join(f'{k} {v}' for k, v in mind_cnt.most_common()) or '없음'}",
        f"- 인물 유형: {', '.join(f'{k} {v}' for k, v in person_cnt.most_common()) or '없음'}",
    ]

    def scene(row) -> str:
        words = [w for w in _words(row) if w in frequent]
        nodes = [n for n in (row.object_node, row.action_node) if n]
        return f"{row.reason} [{' '.join(words)}] 노드: {' '.join(nodes) or '없음'}, 태그: {row.tag}"

    scenes_by_dream: dict[str, list[str]] = defaultdict(list)
    for row in gap_rows:
        scenes_by_dream[row.dream_id].append(scene(row))
    bundles = Counter(tuple(sorted(s)) for s in scenes_by_dream.values() if len(s) > 1)
    lines += [
        "",
        "## 함께 나온 장면 묶음 (노드 보완 대상)",
        "",
        f"단어는 꿈 {MIN_WORD_DREAMS}건 이상인 것만 적는다.",
    ]
    for bundle, count in bundles.most_common():
        lines += ["", f"- {count}건"] + [f"  - {s}" for s in bundle]

    pending = sum(r.week_start.date() <= _days_ago(RETENTION_DAYS - NOTICE_DAYS).date() for r in rows)
    expired = sum(r.week_start.date() <= _days_ago(RETENTION_DAYS).date() for r in rows)
    lines += ["", "## 보관 기간", "", f"삭제 대기 {pending}건 (만료 {NOTICE_DAYS}일 전부터 셈, 이미 만료 {expired}건)"]
    return "\n".join(lines) + "\n"


class DreamGapReportService:
    def __init__(self):
        self.repo = DreamGapRepository()

    async def report(self) -> str:
        rows = await self.repo.find_all()
        reasons = await self.repo.find_reasons()
        return build_report(rows, reasons)

    async def count_expired(self) -> int:
        return await self.repo.count_until(_days_ago(RETENTION_DAYS))

    async def delete_expired(self) -> int:
        return await self.repo.delete_until(_days_ago(RETENTION_DAYS))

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


def _days_ago(days: int) -> datetime:
    return datetime.combine(datetime.now(KST).date() - timedelta(days=days), time.min)


def _words(row) -> list[str]:
    return [w for w in (row.object_word, row.action_word, row.place_word, *row.context_words) if w]


def _listed_words() -> set[str]:
    # 하네스를 거치지 않고 읽는다. 하네스는 불러올 때 Gemini 키가 필요한데 보고에는 필요 없다.
    nodes = json.loads(_NODES_FILE.read_text(encoding="utf-8"))["nodes"]
    return {name for node in nodes for name in (node["keyword"], *node["aliases"])}


def build_report(rows) -> str:
    dreams_by_word: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        for word in _words(row):
            dreams_by_word[word].add(row.dream_id)
    frequent = {w for w, dreams in dreams_by_word.items() if len(dreams) >= MIN_WORD_DREAMS}
    listed = _listed_words()

    lines = ["# 해몽 설명 부족 장면 보고", "", f"전체 {len(rows)}행, 꿈 {len({r.dream_id for r in rows})}건"]

    lines += ["", "## reason별 건수", "", "| reason | web | miniapp | 합계 |", "|---|---|---|---|"]
    by_reason = Counter((r.reason, r.source) for r in rows)
    for reason in ("no_match", "context_mismatch", "underexplained", "new_word"):
        web, mini = by_reason[(reason, "web")], by_reason[(reason, "miniapp")]
        lines.append(f"| {reason} | {web} | {mini} | {web + mini} |")

    lines += ["", f"## 목록에 없는 단어 (꿈 {MIN_WORD_DREAMS}건 이상)", "",
              "| 단어 | 꿈 수 | reason(행) | 매칭 노드(행) |", "|---|---|---|---|"]
    for word in sorted(frequent - listed, key=lambda w: (-len(dreams_by_word[w]), w)):
        hits = [r for r in rows if word in _words(r)]
        reasons = Counter(r.reason for r in hits)
        nodes = Counter(n for r in hits for n in (r.object_node, r.action_node) if n)
        lines.append(f"| {word} | {len(dreams_by_word[word])} | "
                     f"{', '.join(f'{k} {v}' for k, v in reasons.most_common())} | "
                     f"{', '.join(f'{k} {v}' for k, v in nodes.most_common(5))} |")

    def scene(row) -> str:
        words = [w for w in _words(row) if w in frequent]
        nodes = [n for n in (row.object_node, row.action_node) if n]
        return f"{row.reason} [{' '.join(words)}] 노드: {' '.join(nodes) or '없음'}, 태그: {row.tag}"

    scenes_by_dream: dict[str, list[str]] = defaultdict(list)
    for row in rows:
        scenes_by_dream[row.dream_id].append(scene(row))
    bundles = Counter(tuple(sorted(s)) for s in scenes_by_dream.values() if len(s) > 1)
    lines += ["", "## 함께 나온 장면 묶음", "", f"단어는 꿈 {MIN_WORD_DREAMS}건 이상인 것만 적는다."]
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
        return build_report(await self.repo.find_all())

    async def count_expired(self) -> int:
        return await self.repo.count_until(_days_ago(RETENTION_DAYS))

    async def delete_expired(self) -> int:
        return await self.repo.delete_until(_days_ago(RETENTION_DAYS))

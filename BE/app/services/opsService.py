"""운영 관리 페이지(/ops)의 집계. 읽기 전용이고 꿈 원문이나 방문자 정보는 다루지 않는다."""

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone

from app.repositories.aiCallLogRepository import AiCallLogRepository
from app.repositories.opsRepository import OpsRepository
from app.services.aiCallLogService import AiCall
from app.services.cronHistoryService import cron_history_service
from app.services.demoService import KST, TAROT_TIMEOUT_SECONDS, VISITOR_DAILY_LIMIT

MAX_DAYS = 90
MAX_POINTS = 1500
MAX_FAILURES = 20
SLOT_MINUTES = 10  # 크론 간격
SLOTS_PER_DAY = 24 * 60 // SLOT_MINUTES
# cron-job.org REST API 문서의 JobStatus 번호
CRON_STATUS = {
    0: "알 수 없음", 1: "성공", 2: "주소를 찾지 못함", 3: "연결 실패", 4: "HTTP 오류", 5: "시간 초과",
    6: "응답 크기 초과", 7: "잘못된 URL", 8: "cron-job.org 내부 오류", 9: "알 수 없는 오류", 10: "차단 확인 페이지",
}
CRON_ALERT_FAILURES = 3
CRON_LATE = timedelta(minutes=30)

# (묶음, 묶음 설명, [(결과 코드, 이름, 뜻)])
GROUPS = [
    ("AI 미응답", "구글 AI(Gemini)가 제때 답하지 못한 경우", [
        ("timeout", "시간 초과", f"{TAROT_TIMEOUT_SECONDS}초 안에 해몽이 끝나지 않아 중단했습니다."),
        ("ai_minute", "분당 한도", "1분 동안 부를 수 있는 AI 횟수를 넘었습니다."),
        ("ai_daily", "일일 한도", "하루 AI 한도를 다 써서 초기화될 때까지 모두 실패합니다."),
        ("ai_server", "AI 서버 오류", "Gemini 서버가 과부하(503) 같은 오류로 답했습니다."),
    ]),
    ("그 밖의 실패", "AI는 답했지만 결과를 쓸 수 없거나 오류가 난 경우", [
        ("tag_invalid", "태그 오류", "AI가 목록에 없는 꿈 태그를 골랐습니다."),
        ("error", "기타 오류", "분류되지 않은 오류입니다."),
    ]),
    ("우리 쪽에서 거절", "고장이 아니라 우리가 정한 제한이 작동한 경우", [
        ("limit_visitor", "방문자 하루 한도", f"한 사람이 하루 {VISITOR_DAILY_LIMIT}회를 다 썼습니다. 정상 동작입니다."),
        ("limit_global", "전체 하루 한도", "서비스 전체의 하루 해몽 횟수 제한에 걸렸습니다."),
    ]),
]
REJECTED = {"limit_visitor", "limit_global"}
KIND_NAME = {code: name for _, _, items in GROUPS for code, name, _ in items}
SOURCE_NAME = {"miniapp_token": "미니앱", "miniapp_no_token": "미니앱", "web": "웹"}


# Gemini 5xx는 error로 기록되고, google.genai의 예외 이름(ServerError)으로만 구분된다.
def _kind(row: dict) -> str:
    return "ai_server" if row["outcome"] == "error" and row["error_type"] == "ServerError" else row["outcome"]


def _kst(value: str) -> datetime:
    dt = datetime.fromisoformat(value)
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).astimezone(KST)


# 최근 3일의 하루 평균을 그 앞 날들과 비교한다. 날짜나 횟수가 적으면 판단하지 않는다.
def trend(daily: list[int]) -> str:
    if not sum(daily):
        return "없음"
    before, recent = daily[:-3], daily[-3:]
    if len(before) < 3:
        return "비교할 기록 부족"
    base, now = sum(before) / len(before), sum(recent) / 3
    if sum(recent) >= 2 and now > base * 1.5:
        return "늘어남"
    if sum(before) >= 2 and now < base * 0.5:
        return "줄어듦"
    return "비슷함"


# 종류별 지금 할 일. 기준 횟수는 잠정값이라 기록이 쌓이면 조정한다.
def advice(kind: str, daily: list[int], attempts: int, fresh: int, errors: Counter, trend_text: str) -> tuple[str, str]:
    total, recent, week = sum(daily), sum(daily[-3:]), sum(daily[-7:])
    none, watch, check, act = "조치 필요 없음", "지켜보기", "확인 필요", "바로 조치"
    if kind == "timeout":
        if not total:
            return none, "하루에 여러 번 생기면 AI 응답이 느려진 것입니다."
        if recent >= 3 and total >= attempts * 0.05:
            return act, "해몽의 5% 이상이 시간 초과입니다. Gemini 장애 여부를 확인하세요."
        if total >= 2 and fresh * 2 >= total:
            return check, "절반 이상이 서버가 막 켜졌을 때 생겼습니다. 크론이 끊긴 시간이 있는지 확인하세요."
        return watch, "전체의 5%를 넘으면 Gemini 장애 여부를 확인하세요."
    if kind == "ai_minute":
        if max(daily, default=0) >= 5 and recent:
            return check, "하루 5회를 넘은 날이 있습니다. AI 한도를 올리는 것을 검토하세요."
        return (watch if total else none), "하루 5회를 넘으면 AI 한도를 올리는 것을 검토하세요."
    if kind == "ai_daily":
        if recent:
            return act, "AI 한도와 결제 상태를 확인하세요."
        return (watch if total else none), "1회라도 생기면 바로 AI 한도와 결제 상태를 확인하세요."
    if kind == "ai_server":
        if recent >= 3:
            return check, "최근 3일에 3회 이상입니다. Gemini 장애 여부를 확인하세요."
        return (watch if total else none), "3일에 3회 이상이면 Gemini 장애 여부를 확인하세요."
    if kind == "tag_invalid":
        if week >= 5:
            return check, "최근 7일에 5회를 넘었습니다. 태그 고르는 지시문을 손보세요."
        return (watch if total else none), "일주일에 5회를 넘으면 태그 고르는 지시문을 손보세요."
    if kind == "error":
        if errors and errors.most_common(1)[0][1] >= 3 and recent:
            return check, f"같은 오류({errors.most_common(1)[0][0]})가 반복됩니다. 서버 기록을 확인하세요."
        return (watch if total else none), "같은 이름이 3회 이상 반복되면 서버 기록을 확인하세요."
    if kind == "limit_global":
        if recent:
            return check, "비정상 호출인지 먼저 확인하고, 아니면 하루 한도를 올리세요."
        return none, "1회라도 생기면 비정상 호출인지 먼저 확인하세요."
    if trend_text == "늘어남":
        return watch, "더 쓰고 싶은 사람이 늘고 있습니다."
    return none, "계속 늘면 더 쓰고 싶은 사람이 많다는 신호입니다."


class OpsService:
    def __init__(self):
        self.repo = OpsRepository()
        self.log_repo = AiCallLogRepository()

    async def dashboard(self, start: date, end: date) -> dict:
        days = (end - start).days + 1
        if not 1 <= days <= MAX_DAYS:
            raise ValueError(f"기간은 1일부터 {MAX_DAYS}일까지 고를 수 있습니다.")
        await cron_history_service.refresh()
        now = datetime.now(KST)
        labels = [(start + timedelta(days=i)).isoformat() for i in range(days)]
        s, e = labels[0], labels[-1]
        first_day = await self.log_repo.first_day()
        counts = await self.repo.counts(s, e)
        old = {r["day"]: r["ok"] for r in await self.repo.success_counts(s, e)}
        cron = await self._cron(labels, now)
        failures = self._failures(counts, [d for d in labels if first_day and first_day <= d <= now.date().isoformat()])
        last_24h = await self.repo.last_24h()
        return {
            "generated_at": now.isoformat(),
            "server_started": (now - timedelta(seconds=AiCall(source="").uptime_s)).isoformat(),
            "days": labels,
            "first_day": first_day,
            "timeout_s": TAROT_TIMEOUT_SECONDS,
            "status": self._status(cron, last_24h),
            "summary": self._summary(counts),
            "daily": self._daily(labels, counts, first_day, now.date().isoformat(), old),
            "latency": await self._latency(s, e),
            "failures": failures,
            "recent_failures": [self._point(r) for r in await self.repo.recent_failures(s, e, MAX_FAILURES)],
            "cron": cron,
        }

    @staticmethod
    def _point(r: dict) -> dict:
        return {
            "at": _kst(r["called_at"]).isoformat(),
            "source": SOURCE_NAME.get(r["source"], r["source"]),
            "kind": _kind(r),
            "name": KIND_NAME.get(_kind(r), r["outcome"]),
            "error_type": r["error_type"],
            "stage": "설명 작성" if r["write_ms"] is not None else "키워드 추출",
            "ms": r["total_ms"],
            "fresh": r["uptime_s"] < 60,
        }

    @staticmethod
    def _summary(counts: list[dict]) -> dict:
        kinds = Counter()
        for r in counts:
            kinds[_kind(r)] += r["calls"]
        rejected = sum(kinds[k] for k in REJECTED)
        calls = sum(kinds.values())
        return {
            "calls": calls, "rejected": rejected, "attempts": calls - rejected, "ok": kinds["ok"],
            "ai_failed": {KIND_NAME[k]: kinds[k] for k in ("timeout", "ai_minute", "ai_daily", "ai_server")},
        }

    # 기록이 없는 날은 0이 아니라 null이다. 기록 시작 전 날짜는 랭킹 집계의 성공 횟수만 old_ok로 준다.
    @staticmethod
    def _daily(labels: list[str], counts: list[dict], first_day: str | None, today: str, old: dict) -> list[dict]:
        by_day = defaultdict(Counter)
        for r in counts:
            kind = _kind(r)
            by_day[r["day"]]["ok" if kind == "ok" else "rejected" if kind in REJECTED else "failed"] += r["calls"]
        rows = []
        for d in labels:
            if first_day and first_day <= d <= today:
                rows.append({"day": d, **{k: by_day[d][k] for k in ("ok", "failed", "rejected")}})
            else:
                rows.append({"day": d, "ok": None, "old_ok": old.get(d)})
        return rows

    async def _latency(self, s: str, e: str) -> dict:
        rows = {r["fresh"]: r for r in await self.repo.latency(s, e)}
        points = [self._point(r) for r in await self.repo.points(s, e, MAX_POINTS)]
        return {
            "all": rows.get(None), "warm": rows.get(False), "fresh": rows.get(True),
            "daily": await self.repo.daily_median(s, e),
            "points": points,
        }

    @staticmethod
    def _failures(counts: list[dict], days: list[str]) -> list[dict]:
        rows = defaultdict(list)
        for r in counts:
            rows[_kind(r)].append(r)
        attempts = sum(r["calls"] for k, rs in rows.items() if k not in REJECTED for r in rs)
        groups = []
        for title, desc, items in GROUPS:
            out = []
            for code, name, meaning in items:
                per_day, sources, errors, fresh = Counter(), Counter(), Counter(), 0
                for r in rows[code]:
                    per_day[r["day"]] += r["calls"]
                    sources[SOURCE_NAME.get(r["source"], r["source"])] += r["calls"]
                    fresh += r["calls"] if r["fresh"] else 0
                    if r["error_type"]:
                        errors[r["error_type"]] += r["calls"]
                daily = [per_day[d] for d in days]
                trend_text = trend(daily)
                level, todo = advice(code, daily, attempts, fresh, errors, trend_text)
                if code == "error" and errors:
                    meaning += " 오류 이름: " + ", ".join(f"{n} {c}회" for n, c in errors.most_common(3))
                out.append({
                    "name": name, "meaning": meaning, "total": sum(daily), "daily": daily,
                    "sources": dict(sources), "trend": trend_text, "level": level, "todo": todo,
                })
            groups.append({"title": title, "desc": desc, "total": sum(i["total"] for i in out), "items": out})
        return groups

    async def _cron(self, labels: list[str], now: datetime) -> dict:
        svc = cron_history_service
        latest = await self.repo.latest_cron_runs(SLOTS_PER_DAY)
        first = await self.repo.first_cron_run()
        result = {
            "error": svc.error, "enabled": svc.enabled, "last": None, "fail_streak": 0,
            "days": [], "runs": [], "gaps": [], "gap_count": 0, "calls": 0, "ok": 0,
        }
        if not latest:
            result["days"] = [{"day": d, "slots": "-" * SLOTS_PER_DAY, "failed": 0, "missing": 0} for d in labels]
            return result
        for r in latest:
            if r["status"] == 1:
                break
            result["fail_streak"] += 1
        result["last"] = self._run(latest[0])

        runs = {}
        for r in await self.repo.cron_runs(labels[0], labels[-1]):
            at = _kst(r["planned_at"])
            runs[at.replace(minute=at.minute // SLOT_MINUTES * SLOT_MINUTES, second=0, microsecond=0)] = r
        # 이 구간 안에서 비어 있는 칸은 크론이 끊겼거나 우리가 이력을 못 가져온 것이다. 밖은 수집 전이거나 아직 오지 않은 시간이다.
        first_at = _kst(first)
        until = max(_kst(latest[0]["planned_at"]), svc.fetched_at.astimezone(KST) - timedelta(minutes=SLOT_MINUTES)
                    if svc.fetched_at else first_at)
        gap = None
        for d in labels:
            midnight = datetime.fromisoformat(d).replace(tzinfo=KST)
            slots = ""
            for i in range(SLOTS_PER_DAY):
                at = midnight + timedelta(minutes=i * SLOT_MINUTES)
                r = runs.get(at)
                code = ("0" if r["status"] == 1 else "1") if r else ("2" if first_at < at <= until else "-")
                slots += code
                reason = self._reason(r) if code == "1" else None
                if code in "12":
                    if gap and gap["code"] == code:
                        gap["end"], gap["count"] = at.isoformat(), gap["count"] + 1
                        if reason and reason not in gap["reasons"]:
                            gap["reasons"].append(reason)
                    else:
                        gap = {"code": code, "start": at.isoformat(), "end": at.isoformat(), "count": 1,
                               "reasons": [reason] if reason else []}
                        result["gaps"].append(gap)
                else:
                    gap = None
            reasons = [x for x in dict.fromkeys(self._reason(r) for at, r in runs.items()
                                                if at.date().isoformat() == d and r["status"] != 1)]
            result["days"].append({"day": d, "slots": slots, "failed": slots.count("1"),
                                   "missing": slots.count("2"), "reasons": reasons})
        result["gap_count"] = len(result["gaps"])
        result["gaps"] = result["gaps"][::-1][:10]
        result["calls"] = len(runs)
        result["ok"] = sum(r["status"] == 1 for r in runs.values())
        if len(labels) == 1:
            result["runs"] = [self._run(r) for r in runs.values()]
        return result

    @staticmethod
    def _reason(r: dict) -> str:
        name = CRON_STATUS.get(r["status"], str(r["status"]))
        return f"{name} {r['http_status']}" if r["status"] == 4 and r["http_status"] else name

    def _run(self, r: dict) -> dict:
        return {"at": _kst(r["planned_at"]).isoformat(), "ok": r["status"] == 1,
                "result": self._reason(r), "ms": r["duration_ms"]}

    # 고른 기간과 상관없이 지금 상태를 판정한다. 급한 것부터 본다.
    @staticmethod
    def _status(cron: dict, last_24h: dict) -> dict:
        problems = []
        calls, failed = last_24h["calls"], last_24h["failed"]
        if cron["enabled"] is False:
            problems.append(("크론이 꺼져 있음", "cron-job.org에서 다시 켜야 서버가 잠들지 않습니다."))
        elif cron["error"] or not cron["last"]:
            pass  # 지금 상태를 모른다. 옛 기록으로 판정하지 않는다.
        elif cron["fail_streak"] >= CRON_ALERT_FAILURES:
            problems.append((f"크론 {cron['fail_streak']}회 연속 실패",
                             f"마지막 결과는 {cron['last']['result']}입니다. cron-job.org 실행 이력을 확인하세요."))
        elif cron_history_service.fetched_at - datetime.fromisoformat(cron["last"]["at"]) > CRON_LATE:
            problems.append(("크론 호출이 끊김", "켜져 있는데 30분 넘게 호출 기록이 없습니다."))
        if failed >= 3 and failed >= calls * 0.1:
            problems.append(("해몽 실패 증가", f"최근 24시간 {calls}회 중 {failed}회 실패했습니다."))
        if problems:
            return {"level": "bad", "title": "확인 필요: " + ", ".join(p[0] for p in problems),
                    "text": " ".join(p[1] for p in problems)}
        ai = f"최근 24시간 해몽 {calls}회 중 {failed}회 실패했습니다."
        if cron["error"] or not cron["last"]:
            return {"level": "unknown", "title": "크론 상태를 확인할 수 없음",
                    "text": f"{cron['error'] or '크론은 켜져 있지만 실행 기록이 아직 없습니다.'} {ai}"}
        return {"level": "ok", "title": "정상", "text": f"크론이 {SLOT_MINUTES}분마다 호출 중입니다. {ai}"}

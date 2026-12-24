from app.core.db import db

# 기간은 KST 날짜(YYYY-MM-DD) 두 개로 받고, 끝 날짜를 포함한다.
_KST_DAY = "to_char(called_at AT TIME ZONE 'Asia/Seoul', 'YYYY-MM-DD')"


def _between(column: str) -> str:
    return (
        f"{column} >= ($1::text)::date::timestamp AT TIME ZONE 'Asia/Seoul' "
        f"AND {column} < (($2::text)::date + 1)::timestamp AT TIME ZONE 'Asia/Seoul'"
    )


_CALLED = _between("called_at")
_POINT = "called_at, source, outcome, error_type, total_ms, extract_ms, write_ms, uptime_s"


class OpsRepository:
    async def counts(self, start: str, end: str) -> list[dict]:
        return await db.query_raw(
            f"""SELECT {_KST_DAY} AS day, source, outcome, COALESCE(error_type, '') AS error_type,
                       (uptime_s < 60) AS fresh, count(*)::int AS calls
                FROM ai_call_logs WHERE {_CALLED}
                GROUP BY 1, 2, 3, 4, 5""",
            start, end,
        )

    # fresh가 null인 행이 전체, true/false인 행이 서버가 켜진 지 1분 안/그 뒤다. 성공한 호출만 센다.
    async def latency(self, start: str, end: str) -> list[dict]:
        return await db.query_raw(
            f"""SELECT (uptime_s < 60) AS fresh, count(*)::int AS calls,
                       (percentile_cont(0.5) WITHIN GROUP (ORDER BY total_ms))::int AS p50,
                       (percentile_cont(0.95) WITHIN GROUP (ORDER BY total_ms))::int AS p95,
                       (percentile_cont(0.5) WITHIN GROUP (ORDER BY extract_ms))::int AS extract_p50,
                       (percentile_cont(0.5) WITHIN GROUP (ORDER BY write_ms))::int AS write_p50
                FROM ai_call_logs WHERE outcome = 'ok' AND {_CALLED}
                GROUP BY GROUPING SETS ((), ((uptime_s < 60)))""",
            start, end,
        )

    async def daily_median(self, start: str, end: str) -> list[dict]:
        return await db.query_raw(
            f"""SELECT {_KST_DAY} AS day,
                       (percentile_cont(0.5) WITHIN GROUP (ORDER BY total_ms))::int AS p50
                FROM ai_call_logs WHERE outcome = 'ok' AND {_CALLED}
                GROUP BY 1 ORDER BY 1""",
            start, end,
        )

    # 그래프에 찍을 점. 많으면 무작위로 골라 특정 시간대에 치우치지 않게 한다.
    async def points(self, start: str, end: str, limit: int) -> list[dict]:
        return await db.query_raw(
            f"""SELECT {_POINT} FROM ai_call_logs
                WHERE outcome IN ('ok', 'timeout') AND {_CALLED}
                ORDER BY (outcome = 'timeout') DESC, random() LIMIT $3::int""",
            start, end, limit,
        )

    async def recent_failures(self, start: str, end: str, limit: int) -> list[dict]:
        return await db.query_raw(
            f"""SELECT {_POINT} FROM ai_call_logs
                WHERE outcome <> 'ok' AND outcome NOT LIKE 'limit%' AND error_type IS NOT NULL AND {_CALLED}
                ORDER BY called_at DESC LIMIT $3::int""",
            start, end, limit,
        )

    async def last_24h(self) -> dict:
        rows = await db.query_raw(
            """SELECT count(*)::int AS calls,
                      (count(*) FILTER (WHERE outcome <> 'ok'))::int AS failed
               FROM ai_call_logs
               WHERE called_at >= now() - interval '24 hours'
                 AND outcome NOT LIKE 'limit%' AND (outcome = 'ok' OR error_type IS NOT NULL)"""
        )
        return rows[0]

    # ai_call_logs를 쌓기 전 날짜는 랭킹 집계(demo_dream_counts)에 성공 횟수만 남아 있다.
    async def success_counts(self, start: str, end: str) -> list[dict]:
        return await db.query_raw(
            """SELECT to_char(date, 'YYYY-MM-DD') AS day, sum(count)::int AS ok
               FROM demo_dream_counts
               WHERE date BETWEEN ($1::text)::date AND ($2::text)::date
               GROUP BY 1""",
            start, end,
        )

    async def cron_runs(self, start: str, end: str) -> list[dict]:
        return await db.query_raw(
            f"""SELECT planned_at, status, http_status, duration_ms FROM cron_runs
                WHERE {_between("planned_at")} ORDER BY planned_at""",
            start, end,
        )

    async def latest_cron_runs(self, limit: int) -> list[dict]:
        return await db.query_raw(
            """SELECT planned_at, status, http_status, duration_ms FROM cron_runs
               ORDER BY planned_at DESC LIMIT $1::int""",
            limit,
        )

    async def first_cron_run(self) -> str | None:
        return (await db.query_raw("SELECT min(planned_at) AS first FROM cron_runs"))[0]["first"]

    async def save_cron_runs(self, rows: list[dict]) -> None:
        await db.cronrun.create_many(data=rows, skip_duplicates=True)

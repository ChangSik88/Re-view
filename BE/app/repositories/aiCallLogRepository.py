from app.core.db import db

# 날짜는 모두 KST다. 토스 콘솔 지표와 날짜로 맞춰 본다.
_KST_DAY = "to_char(called_at AT TIME ZONE 'Asia/Seoul', 'YYYY-MM-DD')"
_SINCE = "called_at >= (date_trunc('day', now() AT TIME ZONE 'Asia/Seoul') - ($1::int - 1) * interval '1 day') AT TIME ZONE 'Asia/Seoul'"


class AiCallLogRepository:
    async def create(self, row: dict) -> None:
        await db.aicalllog.create(data=row)

    async def first_day(self) -> str | None:
        rows = await db.query_raw("SELECT to_char(min(called_at) AT TIME ZONE 'Asia/Seoul', 'YYYY-MM-DD') AS day FROM ai_call_logs")
        return rows[0]["day"]

    async def daily_miniapp(self, days: int) -> list[dict]:
        return await db.query_raw(
            f"""SELECT {_KST_DAY} AS day,
                       count(*)::int AS calls,
                       (count(*) FILTER (WHERE outcome = 'ok'))::int AS ok
                FROM ai_call_logs
                WHERE source LIKE 'miniapp%' AND {_SINCE}
                GROUP BY 1 ORDER BY 1""",
            days,
        )

    async def outcomes(self, days: int) -> list[dict]:
        return await db.query_raw(
            f"""SELECT source, outcome, COALESCE(error_type, '') AS error_type, count(*)::int AS calls
                FROM ai_call_logs WHERE {_SINCE}
                GROUP BY 1, 2, 3 ORDER BY 1, 4 DESC""",
            days,
        )

    # 한도로 바로 거절된 요청은 AI를 부르지 않아 뺀다. 켜진 지 60초 안의 요청은 따로 본다.
    async def latency(self, days: int) -> list[dict]:
        return await db.query_raw(
            f"""SELECT CASE WHEN uptime_s < 60 THEN '기동 직후' ELSE '평소' END AS server,
                       CASE WHEN outcome = 'ok' THEN '성공' ELSE '실패' END AS result,
                       count(*)::int AS calls,
                       (percentile_cont(0.5) WITHIN GROUP (ORDER BY total_ms))::int AS total_p50,
                       (percentile_cont(0.95) WITHIN GROUP (ORDER BY total_ms))::int AS total_p95,
                       (percentile_cont(0.5) WITHIN GROUP (ORDER BY extract_ms))::int AS extract_p50,
                       (percentile_cont(0.95) WITHIN GROUP (ORDER BY extract_ms))::int AS extract_p95,
                       (percentile_cont(0.5) WITHIN GROUP (ORDER BY write_ms))::int AS write_p50,
                       (percentile_cont(0.95) WITHIN GROUP (ORDER BY write_ms))::int AS write_p95
                FROM ai_call_logs
                WHERE outcome NOT LIKE 'limit%' AND {_SINCE}
                GROUP BY 1, 2 ORDER BY 1, 2""",
            days,
        )

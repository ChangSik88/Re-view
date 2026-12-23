"""해몽 호출 기록(ai_call_logs) 집계와 토스 콘솔 방문 지표 비교(읽기 전용).

AI_CALL_DATABASE_URL 환경변수의 DB를 읽는다. .env의 DATABASE_URL은 쓰지 않는다.
사용: python BE/scripts/ai_call_report.py [--days 14] [--console <CSV 파일>]

--console은 토스 콘솔 값을 옮긴 CSV다. 첫 줄은 date,dau,enter이고 날짜는 YYYY-MM-DD다.
  dau: 콘솔 MCP dashboard_dau(timeUnit=DAY)의 au. 그날 들어온 고유 사용자 수
  enter: event_log_search(appsintoss_app_visit::impression__enter_appsintoss)의 countList. 그날 진입 횟수
"""

import argparse
import asyncio
import csv
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def print_table(title: str, rows: list[dict]) -> None:
    print(f"\n## {title}\n")
    if not rows:
        print("기록 없음")
        return
    print("| " + " | ".join(rows[0]) + " |")
    print("|" + "---|" * len(rows[0]))
    for row in rows:
        print("| " + " | ".join("" if v is None else str(v) for v in row.values()) + " |")


# 기록을 시작하기 전 날짜는 0이 아니라 빈칸으로 둔다.
def compare(daily: list[dict], console: dict[str, dict], first_day: str | None) -> list[dict]:
    by_day = {row["day"]: row for row in daily}
    rows = []
    for day in sorted(by_day.keys() | console.keys()):
        value = 0 if first_day and day >= first_day else None
        server = by_day.get(day, {"calls": value, "ok": value})
        dau = int(console[day]["dau"]) if day in console else None
        rows.append({
            "날짜(KST)": day,
            "호출": server["calls"],
            "성공": server["ok"],
            "콘솔 DAU": dau,
            "콘솔 진입": console[day]["enter"] if day in console else None,
            "DAU당 호출": f"{server['calls'] / dau:.1f}" if dau and server["calls"] is not None else None,
        })
    return rows


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--days", type=int, default=14, help="오늘을 포함한 최근 일수(KST)")
    parser.add_argument("--console", type=Path, help="토스 콘솔 값 CSV(date,dau,enter)")
    args = parser.parse_args()

    url = os.getenv("AI_CALL_DATABASE_URL")
    if not url:
        sys.exit("AI_CALL_DATABASE_URL 환경변수가 필요합니다.")
    os.environ["DATABASE_URL"] = url
    sys.stdout.reconfigure(encoding="utf-8")

    from app.core.db import db
    from app.repositories.aiCallLogRepository import AiCallLogRepository

    console = {}
    if args.console:
        with args.console.open(encoding="utf-8-sig", newline="") as f:
            console = {row["date"]: row for row in csv.DictReader(f)}

    await db.connect()
    try:
        repo = AiCallLogRepository()
        print_table("미니앱 일별 실행과 방문", compare(await repo.daily_miniapp(args.days), console, await repo.first_day()))
        print_table("출처별 결과", await repo.outcomes(args.days))
        print_table("소요 시간(ms)", await repo.latency(args.days))
    finally:
        await db.disconnect()


if __name__ == "__main__":
    asyncio.run(main())

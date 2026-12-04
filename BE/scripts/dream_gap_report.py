"""demo_dream_gaps 집계 보고(읽기 전용).

DREAM_GAP_DATABASE_URL 환경변수의 DB를 읽는다. .env의 DATABASE_URL은 쓰지 않는다.
사용: python BE/scripts/dream_gap_report.py [--out <저장소 밖 파일>]
"""

import argparse
import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="보고서를 저장할 파일. 없으면 화면에 출력한다")
    args = parser.parse_args()

    url = os.getenv("DREAM_GAP_DATABASE_URL")
    if not url:
        sys.exit("DREAM_GAP_DATABASE_URL 환경변수가 필요합니다.")
    os.environ["DATABASE_URL"] = url

    from app.core.db import db
    from app.services.dreamGapReportService import DreamGapReportService

    await db.connect()
    try:
        report = await DreamGapReportService().report()
    finally:
        await db.disconnect()

    if args.out:
        args.out.write_text(report, encoding="utf-8")
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        print(report, end="")


if __name__ == "__main__":
    asyncio.run(main())

"""보관 기간(1년)이 지난 demo_dream_gaps 행 삭제. 자동으로 실행하지 않는다.

DREAM_GAP_DATABASE_URL 환경변수의 DB를 쓴다.
사용: python BE/scripts/dream_gap_delete.py            # 대상 건수만 확인
      python BE/scripts/dream_gap_delete.py --approve  # 실제 삭제
"""

import argparse
import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approve", action="store_true", help="사용자가 승인했을 때만 붙인다. 되돌릴 수 없다")
    args = parser.parse_args()

    url = os.getenv("DREAM_GAP_DATABASE_URL")
    if not url:
        sys.exit("DREAM_GAP_DATABASE_URL 환경변수가 필요합니다.")
    os.environ["DATABASE_URL"] = url

    from app.core.db import db
    from app.services.dreamGapReportService import DreamGapReportService

    service = DreamGapReportService()
    await db.connect()
    try:
        if args.approve:
            print(f"deleted: {await service.delete_expired()}")
        else:
            print(f"expired: {await service.count_expired()} (--approve 없이는 삭제하지 않습니다)")
    finally:
        await db.disconnect()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(main())

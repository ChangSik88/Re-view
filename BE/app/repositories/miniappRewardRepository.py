from datetime import datetime, timezone
from prisma.errors import UniqueViolationError
from app.core.db import db


class MiniappRewardRepository:
    async def find(self, claim_key: str):
        return await db.miniappreward.find_unique(where={"claim_key": claim_key})

    # 이 claim_key의 첫 행을 만든다. 이미 있으면 False.
    async def create(self, miniapp_user_id: int, claim_key: str, kind: str, amount: int) -> bool:
        try:
            await db.miniappreward.create(
                data={"miniapp_user_id": miniapp_user_id, "claim_key": claim_key, "kind": kind, "amount": amount}
            )
            return True
        except UniqueViolationError:
            return False

    # 실패했거나 오래 멈춘 PENDING 행만 PENDING으로 되돌려 점유한다. 동시에 들어온 요청 중 하나만 True가 된다.
    async def acquire(self, claim_key: str, stale_before: datetime) -> bool:
        count = await db.miniappreward.update_many(
            where={
                "claim_key": claim_key,
                "OR": [{"status": "FAILED"}, {"status": "PENDING", "updated_at": {"lt": stale_before}}],
            },
            data={"status": "PENDING", "updated_at": datetime.now(timezone.utc)},
        )
        return count == 1

    async def set_grant_key(self, claim_key: str, grant_key: str):
        now = datetime.now(timezone.utc)
        await db.miniappreward.update(
            where={"claim_key": claim_key}, data={"grant_key": grant_key, "grant_key_at": now, "updated_at": now}
        )

    async def mark(self, claim_key: str, status: str, error_code: str | None = None):
        return await db.miniappreward.update(
            where={"claim_key": claim_key},
            data={"status": status, "error_code": error_code, "updated_at": datetime.now(timezone.utc)},
        )

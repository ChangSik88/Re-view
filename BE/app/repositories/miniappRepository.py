from datetime import datetime, timezone
from prisma.errors import UniqueViolationError
from app.core.db import db


class MiniappRepository:
    # 같은 식별키가 다시 오면 last_seen만 갱신한다.
    async def upsert_user(self, anon_key: str):
        now = datetime.now(timezone.utc)
        return await db.miniappuser.upsert(
            where={"anon_key": anon_key},
            data={
                "create": {"anon_key": anon_key, "first_seen": now, "last_seen": now},
                "update": {"last_seen": now},
            },
        )

    # 처음 모은 카드만 행을 만든다. 이미 있으면 False를 돌려주고 획득일을 건드리지 않는다.
    async def add_card(self, miniapp_user_id: int, tag: str) -> bool:
        try:
            await db.miniappcard.create(data={"miniapp_user_id": miniapp_user_id, "tag": tag})
            return True
        except UniqueViolationError:
            return False

    async def list_cards(self, miniapp_user_id: int):
        return await db.miniappcard.find_many(
            where={"miniapp_user_id": miniapp_user_id},
            order=[{"acquired_at": "asc"}, {"miniapp_card_id": "asc"}],
        )

    async def touch(self, miniapp_user_id: int):
        return await db.miniappuser.update(
            where={"miniapp_user_id": miniapp_user_id},
            data={"last_seen": datetime.now(timezone.utc)},
        )

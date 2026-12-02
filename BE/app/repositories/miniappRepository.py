from datetime import datetime, timezone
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

    async def touch(self, miniapp_user_id: int):
        return await db.miniappuser.update(
            where={"miniapp_user_id": miniapp_user_id},
            data={"last_seen": datetime.now(timezone.utc)},
        )

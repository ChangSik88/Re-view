from datetime import datetime

from app.core.db import db


class DreamGapRepository:
    async def create_many(self, rows: list[dict]) -> None:
        await db.demodreamgap.create_many(data=rows)

    async def find_all(self):
        return await db.demodreamgap.find_many()

    async def count_until(self, week_start: datetime) -> int:
        return await db.demodreamgap.count(where={"week_start": {"lte": week_start}})

    async def delete_until(self, week_start: datetime) -> int:
        return await db.demodreamgap.delete_many(where={"week_start": {"lte": week_start}})

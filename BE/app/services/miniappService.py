from app.core.ai.dreamKeywordHarness import load_dream_tags
from app.repositories.miniappRepository import MiniappRepository
from app.schemas.miniappSchema import CollectionCard, CollectionResponse


class MiniappService:
    def __init__(self):
        self.repo = MiniappRepository()

    # 해몽으로 나온 카드를 사용자의 도감에 넣는다. 도감은 부가 기능이라 실패해도 해몽 결과를 막지 않는다.
    # 처음 모은 카드면 True, 이미 있거나 실패하면 False.
    async def record_card(self, miniapp_user_id: int, tag: str) -> bool:
        try:
            return await self.repo.add_card(miniapp_user_id, tag)
        except Exception as e:
            print(f"도감 기록 실패: {e!r}")
            return False

    async def get_collection(self, miniapp_user_id: int) -> CollectionResponse:
        tags = load_dream_tags()
        rows = await self.repo.list_cards(miniapp_user_id)
        # 태그 목록에서 빠진 옛 태그는 보여 줄 원문이 없어 건너뛴다.
        items = [
            CollectionCard(
                tag=row.tag,
                definition=tags[row.tag]["definition"],
                explanation=tags[row.tag]["explanation"],
                image_url=f"/static/tagImages/normal/{tags[row.tag]['image_key']}.webp",
                acquired_at=row.acquired_at,
            )
            for row in rows
            if row.tag in tags
        ]
        return CollectionResponse(total=len(tags), items=items)

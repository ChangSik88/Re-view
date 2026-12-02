from datetime import datetime
from typing import List

from pydantic import BaseModel


class CollectionCard(BaseModel):
    tag: str
    definition: str  # dream_tags.json 원문 그대로
    explanation: str  # dream_tags.json 원문 그대로
    image_url: str  # 상대 경로(/static/...). 클라이언트가 API 주소를 앞에 붙인다.
    acquired_at: datetime


class CollectionResponse(BaseModel):
    total: int  # 모을 수 있는 카드 전체 수. "N / total" 표시용
    items: List[CollectionCard]  # 획득 순서(오래된 것부터)

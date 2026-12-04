"""해몽 응답이 끝난 뒤, 노드와 태그로 설명이 부족했던 장면을 판정하는 별도 호출."""

import json
from typing import Literal

from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

from app.core.ai.langchainManager import tag_llm

PERSON_TYPES = ("본인", "가족", "연인", "친구", "직장 사람", "학교 사람", "아는 사람", "낯선 사람", "유명인", "사람이 아닌 존재")
EMOTIONS = ("행복", "기대", "설렘", "편안", "불안", "분노", "슬픔", "피로", "놀람")


class SceneJudgement(BaseModel):
    scene_number: int = Field(description="[장면] 목록의 번호")
    reason: Literal["ok", "no_match", "context_mismatch", "underexplained", "new_word"]
    object_word: str | None = Field(default=None, description="장면의 중심 대상. 일반 명사 한 단어")
    action_word: str | None = Field(default=None, description="장면에서 일어난 일. 일반 동사 한 단어(기본형)")
    context_words: list[str] = Field(default_factory=list, description="뜻을 가르는 상황 단어. 일반 단어 최대 3개")
    place_word: str | None = Field(default=None, description="장소를 가리키는 일반 명사. 없으면 null")
    person_type: str | None = Field(default=None, description="장면의 중심 인물 유형. [인물 유형] 중 하나. 없으면 null")
    emotion: str | None = Field(default=None, description="장면의 감정. [감정] 중 하나. 드러나지 않으면 null")


class DreamGapJudgement(BaseModel):
    scenes: list[SceneJudgement] = Field(description="[장면] 목록의 장면마다 하나씩")


_SYSTEM_PROMPT = """당신은 꿈 해몽 사전의 빈틈을 찾는 검수자입니다. 장면마다 지금 매칭된 해석으로 이 꿈을 설명할 수 있는지 판정하세요.

[reason]
- ok: 매칭된 노드의 뜻이 이 꿈에서의 장면을 충분히 설명한다.
- no_match: 매칭된 노드가 없어 태그로 대체했다.
- context_mismatch: 비슷한 노드는 매칭됐지만 이 꿈에서는 뜻이 다르다.
- underexplained: 노드의 뜻은 맞지만 해석을 바꿀 만한 중요한 상황이 빠졌다.
- new_word: 장면의 중심이 신조어나 새로운 문화의 대상이라 사전에 올릴 말이 필요하다.

[단어 작성 규칙] reason이 ok가 아닌 장면만 단어를 채우세요.
- 모든 단어는 띄어쓰기 없는 한글 한 단어(8자 이하)로 쓰세요.
- 일반 명사와 일반 동사만 쓰세요. 사람 이름, 별명, 상호, 상품명, 작품명, 지명, 학교나 회사 이름 같은 고유명사는 넣지 마세요.
  고유명사가 중심이면 일반 말로 바꾸세요(예: 특정 가수 이름은 "가수", 특정 동네 이름은 "동네").
- 꿈의 문장을 그대로 옮기지 마세요.

[인물 유형]
{person_types}

[감정]
{emotions}"""

_USER_PROMPT = """[꿈]
{dream}

[대표 태그]
{tag}

[장면]
{scenes}"""


async def judge_dream_gaps(dream: str, scenes: list[tuple[str, dict | None]], tag: str) -> DreamGapJudgement:
    """scenes는 (꿈 속 표현, 매칭 노드 또는 None)이고 tag는 "이름: 정의"다."""
    scene_list = "\n".join(
        json.dumps(
            {"scene_number": i, "scene": scene, "node": node["keyword"] if node else None}
            | ({"node_meaning": node["modern_interpretation"]} if node else {}),
            ensure_ascii=False,
        )
        for i, (scene, node) in enumerate(scenes, 1)
    )
    prompt = ChatPromptTemplate.from_messages([("system", _SYSTEM_PROMPT), ("user", _USER_PROMPT)])
    chain = prompt | tag_llm.with_structured_output(DreamGapJudgement, method="json_schema")
    return await chain.ainvoke(
        {
            "dream": dream,
            "tag": tag,
            "scenes": scene_list,
            "person_types": ", ".join(PERSON_TYPES),
            "emotions": ", ".join(EMOTIONS),
        }
    )

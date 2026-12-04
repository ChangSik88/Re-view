"""해몽 응답이 끝난 뒤, 모든 꿈 장면의 익명 단어와 나이트루틴 연결 신호를 추출하고 판정하는 별도 호출."""

import json
from typing import Literal

from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

from app.core.ai.langchainManager import tag_llm

REASONS = ("ok", "no_match", "context_mismatch", "underexplained", "new_word")
PERSON_TYPES = ("본인", "가족", "연인", "친구", "직장 사람", "학교 사람", "아는 사람", "낯선 사람", "유명인", "사람이 아닌 존재")
EMOTIONS = ("행복", "기대", "설렘", "편안", "불안", "분노", "슬픔", "피로", "놀람")
LIFE_DOMAINS = ("업무", "학업", "인간관계", "연애", "가족", "금전", "건강", "진로", "일상")
MIND_STATES = ("압박감", "통제상실", "갈등", "상실감", "회피", "고립감", "죄책감", "기대감", "해방감", "무기력")


class SceneJudgement(BaseModel):
    scene_number: int = Field(description="[장면] 목록의 번호")
    reason: Literal["ok", "no_match", "context_mismatch", "underexplained", "new_word"]
    object_words: list[str] = Field(default_factory=list, description="장면의 중심 대상. 일반 명사 최대 3개")
    action_words: list[str] = Field(default_factory=list, description="장면에서 일어난 일. 일반 동사 기본형 최대 3개")
    context_words: list[str] = Field(default_factory=list, description="뜻을 가르는 상황 단어. 일반 단어 최대 5개")
    unknown_words: list[str] = Field(
        default_factory=list,
        description="사전에 없을 법한 일반 줄임말, 신조어, 세대어, 영문 약어 최대 5개",
    )
    place_word: str | None = Field(default=None, description="장소를 가리키는 일반 명사. 없으면 null")
    person_types: list[str] = Field(default_factory=list, description="장면에 나온 인물 유형. [인물 유형] 중 최대 3개")
    emotions: list[str] = Field(default_factory=list, description="장면의 감정. [감정] 중 최대 3개. 드러나지 않으면 빈 목록")
    life_domain: str | None = Field(default=None, description="꿈 장면과 맞닿은 [일상 영역] 중 하나. 신호가 없으면 null")
    mind_state: str | None = Field(default=None, description="장면에 담긴 [마음 상태] 중 하나. 신호가 없으면 null")


class DreamGapJudgement(BaseModel):
    scenes: list[SceneJudgement] = Field(description="[장면] 목록의 장면마다 하나씩")


_SYSTEM_PROMPT = """당신은 꿈 해몽 사전의 빈틈을 찾고 나이트루틴(하루 일기)과의 연결 분석에 쓸 익명 요소를 추출하는 검수자입니다.
장면마다 지금 매칭된 해석으로 이 꿈을 설명할 수 있는지 판정하고, 익명 단어와 분류 정보를 추출하세요.

[reason]
- ok: 매칭된 노드의 뜻이 이 꿈에서의 장면을 충분히 설명한다.
- no_match: 매칭된 노드가 없어 태그로 대체했다.
- context_mismatch: 비슷한 노드는 매칭됐지만 이 꿈에서는 뜻이 다르다.
- underexplained: 노드의 뜻은 맞지만 해석을 바꿀 만한 중요한 상황이 빠졌다.
- new_word: 장면의 중심이 신조어나 새로운 문화의 대상이라 사전에 올릴 말이 필요하다.

[단어 작성 규칙] reason이 ok인 장면을 포함해 모든 장면의 단어와 분류 정보를 채우세요.
- object_words, action_words, context_words, place_word는 띄어쓰기 없는 한글 한 단어(8자 이하)로 쓰세요.
- unknown_words에는 사전에 없을 법한 일반 줄임말, 신조어, 세대어, 영문 약어(예: 학정, 엠지, MZ, 현타, 갓생, 번아웃)를 공백 없이 12자 이하로 넣으세요.
  영문 한 글자 이니셜이나 숫자, 고유명사는 unknown_words에 절대 넣지 마세요.
- 일반 명사와 일반 동사만 쓰세요. 사람 이름, 별명, 이니셜, 아이디, 상호, 브랜드명, 상품명, 작품명, 지명, 학교나 회사 이름 같은 고유명사는 어떤 칸(unknown_words 포함)에도 절대 넣지 마세요.
  고유명사가 중심이면 일반 말로 바꾸세요(예: 특정 가수 이름 -> "가수", 특정 카페 -> "카페", 특정 직장 동료 이름 -> "동료").
- 꿈의 원문 문장을 그대로 옮기지 마세요.

[분류 규칙]
- person_types: [인물 유형]에서 장면에 해당하는 것을 최대 3개 고르세요. 없으면 빈 목록으로 두세요.
- emotions: [감정]에서 장면에 드러난 감정을 최대 3개 고르세요. 긴장, 걱정, 초조는 반드시 "불안"으로 분류하고, 감정이 드러나지 않으면 빈 목록으로 두세요.
- life_domain, mind_state: 나이트루틴(하루 일기)과 이어지는 뚜렷한 신호가 있을 때만 [일상 영역], [마음 상태]에서 하나씩 고르세요. 억지로 채우지 말고 없으면 null로 두세요.

[인물 유형]
{person_types}

[감정]
{emotions}

[일상 영역]
{life_domains}

[마음 상태]
{mind_states}"""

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
            "life_domains": ", ".join(LIFE_DOMAINS),
            "mind_states": ", ".join(MIND_STATES),
        }
    )

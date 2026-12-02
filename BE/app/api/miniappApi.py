from datetime import datetime, timedelta
import logging
import jwt
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from app.api.dependencies import get_miniapp_user
from app.core.security import SECRET_KEY, ALGORITHM
from app.core.tossPartner import exchange_anon_key, TossPartnerError, TossPartnerUnavailable
from app.repositories.miniappRepository import MiniappRepository
from app.schemas.miniappSchema import CollectionResponse
from app.services.miniappService import MiniappService

router = APIRouter()
logger = logging.getLogger(__name__)

# 일반 사용자 토큰의 sub는 숫자라서 get_current_user_id가 int()로 읽는다.
# 접두사를 붙여 미니앱 토큰이 그쪽 인증을 통과하지 못하게 한다.
SUB_PREFIX = "m:"


class MiniappSessionRequest(BaseModel):
    code: str = Field(min_length=1, max_length=200)


class MiniappSessionResponse(BaseModel):
    token: str


# 인가 코드를 토스 서버에서 교환해 식별키를 검증하고, 이후 요청에 쓸 토큰을 준다.
# 클라이언트가 보낸 식별키 문자열은 믿지 않는다.
@router.post("/session", response_model=MiniappSessionResponse)
async def create_session(body: MiniappSessionRequest):
    try:
        anon_key = await exchange_anon_key(body.code)
    except TossPartnerError as e:
        # 코드 원문과 식별키는 남기지 않는다. 토스 errorCode나 HTTP 상태만 기록한다.
        logger.warning("미니앱 세션 교환 거절: toss_code=%s", e.code)
        raise HTTPException(status_code=401, detail="식별 코드가 유효하지 않아요. 다시 시도해 주세요.")
    except TossPartnerUnavailable as e:
        logger.error("미니앱 세션 교환 불가: %s", e)
        raise HTTPException(status_code=503, detail="지금은 사용자 확인을 할 수 없어요.")
    user = await MiniappRepository().upsert_user(anon_key)
    payload = {"sub": f"{SUB_PREFIX}{user.miniapp_user_id}", "exp": datetime.now() + timedelta(days=7)}
    return {"token": jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)}


# 내가 모은 카드 목록. 토큰이 필수다.
@router.get("/collection", response_model=CollectionResponse)
async def get_collection(user=Depends(get_miniapp_user)):
    return await MiniappService().get_collection(user.miniapp_user_id)

from app.repositories.userRepositories import UserRepository
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import jwt
from app.core.security import SECRET_KEY, ALGORITHM

# 1. FastAPI의 내장 Bearer 토큰 처리기를 소환합니다.
security = HTTPBearer()
optional_security = HTTPBearer(auto_error=False)

# 2. Header(None) 대신 Depends(security)를 사용합니다.
async def get_current_user_id(credentials: HTTPAuthorizationCredentials = Depends(security)) -> int:
    # HTTPBearer가 알아서 "Bearer "가 있는지 검사하고, 순수 토큰만 credentials.credentials에 담아줍니다!
    token = credentials.credentials
    
    try:
        # 토큰 해독 로직은 동일합니다.
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload["sub"])
        if not await UserRepository().is_active(user_id):
            raise HTTPException(status_code=401, detail="사용할 수 없는 계정입니다.")
        return user_id
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="토큰이 만료되었습니다.")
    except (jwt.InvalidTokenError, KeyError, ValueError, TypeError):
        raise HTTPException(status_code=401, detail="유효하지 않은 토큰입니다.")


# 미니앱 사용자(식별키 검증을 마친 사용자)용 인증. 호출될 때마다 last_seen을 갱신한다.
async def get_miniapp_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    return await _miniapp_user_from_token(credentials)


# 토큰이 없어도 통과하는 변형. 해몽처럼 로그인 없이도 되는 엔드포인트가 "토큰이 있으면 기록"할 때 쓴다.
# 토큰이 있는데 틀리거나 만료됐으면 401이 아니라 None이다. 해몽 자체를 막지 않는다.
async def get_optional_miniapp_user(credentials: HTTPAuthorizationCredentials = Depends(optional_security)):
    if credentials is None:
        return None
    try:
        return await _miniapp_user_from_token(credentials)
    except HTTPException:
        return None


async def _miniapp_user_from_token(credentials: HTTPAuthorizationCredentials):
    from app.api.miniappApi import SUB_PREFIX
    from app.repositories.miniappRepository import MiniappRepository
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        sub = payload["sub"]
        if not sub.startswith(SUB_PREFIX):
            raise ValueError
        miniapp_user_id = int(sub[len(SUB_PREFIX):])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="토큰이 만료되었습니다.")
    except (jwt.InvalidTokenError, KeyError, ValueError, TypeError, AttributeError):
        raise HTTPException(status_code=401, detail="유효하지 않은 토큰입니다.")
    user = await MiniappRepository().touch(miniapp_user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="유효하지 않은 토큰입니다.")
    return user

import atexit
import os
import tempfile

import httpx

BASE_URL = "https://apps-in-toss-api.toss.im"
EXCHANGE_PATH = "/api-partner/v1/apps-in-toss/users/anon-key/exchange"
GET_KEY_PATH = "/api-partner/v1/apps-in-toss/promotion/execute-promotion/get-key"
EXECUTE_PATH = "/api-partner/v1/apps-in-toss/promotion/execute-promotion"

_client: httpx.AsyncClient | None = None


class TossPartnerError(Exception):
    # 인가 코드가 틀렸거나(4011) 호출 한도 초과(4095) 같은 토스 쪽 거절. 클라이언트가 새 코드로 재시도할 수 있다.
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class TossPartnerUnavailable(Exception):
    # 인증서 설정 누락, 네트워크 오류, 5xx 같은 서버 쪽 사정.
    pass


def _pem_to_file(pem: str) -> str:
    # Render 환경변수에는 파일 대신 PEM 내용을 넣는다. httpx는 파일 경로만 받으므로 임시 파일로 쓴다.
    # 환경변수에 줄바꿈이 \n 두 글자로 들어오는 경우도 복원한다.
    f = tempfile.NamedTemporaryFile("w", suffix=".pem", delete=False)
    f.write(pem.replace("\\n", "\n"))
    f.close()
    atexit.register(os.unlink, f.name)
    return f.name


def _cert_files() -> tuple[str, str]:
    cert, key = os.getenv("TOSS_MTLS_CERT_PATH"), os.getenv("TOSS_MTLS_KEY_PATH")
    if cert and key:
        return cert, key
    cert_pem, key_pem = os.getenv("TOSS_MTLS_CERT_PEM"), os.getenv("TOSS_MTLS_KEY_PEM")
    if cert_pem and key_pem:
        return _pem_to_file(cert_pem), _pem_to_file(key_pem)
    raise TossPartnerUnavailable("mTLS 인증서 환경변수가 없습니다")


def _get_client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(base_url=BASE_URL, cert=_cert_files(), timeout=10)
    return _client


async def _post(path: str, body: dict, anon_key: str | None = None) -> dict:
    # 비즈니스 오류도 HTTP 200으로 오므로 상태코드가 아니라 resultType을 본다.
    # x-anon-key는 사용자 식별 헤더로, 토스 로그인 키(x-toss-user-key)와 함께 보내면 안 된다.
    headers = {"x-anon-key": anon_key} if anon_key else None
    try:
        res = await _get_client().post(path, json=body, headers=headers)
    except httpx.HTTPError as e:
        raise TossPartnerUnavailable(str(e)) from e
    if res.status_code >= 500:
        raise TossPartnerUnavailable(f"HTTP {res.status_code}")
    if res.status_code != 200:
        raise TossPartnerError(f"HTTP {res.status_code}")
    data = res.json()
    if data.get("resultType") != "SUCCESS":
        raise TossPartnerError(str((data.get("error") or {}).get("errorCode", "unknown")))
    return data["success"]


async def exchange_anon_key(code: str) -> str:
    # SDK의 User.createAnonymousKeyAuthCode()가 준 일회용 코드를 익명 식별키로 바꾼다.
    return (await _post(EXCHANGE_PATH, {"code": code}))["anonKey"]


async def get_promotion_key(anon_key: str) -> str:
    # 지급 1건에 쓰는 일회용 key. 유효시간 1시간이고, 같은 key로 두 번 지급하면 4113이 난다.
    return (await _post(GET_KEY_PATH, {}, anon_key))["key"]


async def execute_promotion(anon_key: str, promotion_code: str, key: str, amount: int) -> None:
    # 성공 응답은 key를 되돌려줄 뿐 지급 상태를 알려주지 않는다. 실제 지급은 약간 늦을 수 있다.
    await _post(EXECUTE_PATH, {"promotionCode": promotion_code, "key": key, "amount": amount}, anon_key)

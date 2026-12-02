import atexit
import os
import tempfile

import httpx

BASE_URL = "https://apps-in-toss-api.toss.im"
EXCHANGE_PATH = "/api-partner/v1/apps-in-toss/users/anon-key/exchange"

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


async def exchange_anon_key(code: str) -> str:
    # SDK의 User.createAnonymousKeyAuthCode()가 준 일회용 코드를 익명 식별키로 바꾼다.
    # 비즈니스 오류도 HTTP 200으로 오므로 상태코드가 아니라 resultType을 본다.
    try:
        res = await _get_client().post(EXCHANGE_PATH, json={"code": code})
    except httpx.HTTPError as e:
        raise TossPartnerUnavailable(str(e)) from e
    if res.status_code >= 500:
        raise TossPartnerUnavailable(f"HTTP {res.status_code}")
    if res.status_code != 200:
        raise TossPartnerError(f"HTTP {res.status_code}")
    body = res.json()
    if body.get("resultType") != "SUCCESS":
        raise TossPartnerError(str((body.get("error") or {}).get("errorCode", "unknown")))
    return body["success"]["anonKey"]

import os
from datetime import datetime, timedelta, timezone

from app.core.tossPartner import TossPartnerError, TossPartnerUnavailable, execute_promotion, get_promotion_key
from app.repositories.miniappRewardRepository import MiniappRewardRepository

# 한국은 DST가 없어 고정 오프셋을 쓴다(Windows에는 IANA tz DB가 없다).
KST = timezone(timedelta(hours=9))
FIRST_AMOUNT = 100
DAILY_AMOUNT = 5
# 토스 지급 key는 1시간 유효하다. 여유를 두고 50분 안에서만 재사용한다.
KEY_REUSE = timedelta(minutes=50)
# 이 시간이 지나도록 PENDING이면 지급 도중 서버가 멈춘 것으로 보고 다시 시도한다.
PENDING_STALE = timedelta(minutes=5)


class MiniappRewardService:
    def __init__(self):
        self.repo = MiniappRewardRepository()

    # 해몽이 끝난 사용자에게 포인트를 지급한다. 지급은 부가 기능이라 어떤 실패도 해몽을 막지 않는다.
    # 이번 호출에서 지급이 끝났으면 그 행을, 아니면 None(이미 받았거나 실패 또는 미설정)을 돌려준다.
    async def grant_for_dream(self, user):
        try:
            return await self._grant(user)
        except Exception as e:
            print(f"포인트 지급 처리 실패: {e!r}")
            return None

    async def _grant(self, user):
        first_code = os.getenv("TOSS_PROMO_FIRST_CODE")
        daily_code = os.getenv("TOSS_PROMO_DAILY_CODE")
        if not first_code or not daily_code:
            return None  # 프로모션 코드가 없는 환경(로컬 등)에서는 기록도 남기지 않는다.

        uid = user.miniapp_user_id
        first_key = f"{uid}:first"
        first = await self.repo.find(first_key)
        if first is None or first.status != "DONE":
            # 최초 지급이 끝나기 전에는 일일 지급으로 넘어가지 않는다. 실패했다면 이번에 재시도한다.
            return await self._claim(user, first_key, "first", FIRST_AMOUNT, first_code)
        today = datetime.now(KST).date().isoformat()
        return await self._claim(user, f"{uid}:daily:{today}", "daily", DAILY_AMOUNT, daily_code)

    async def _claim(self, user, claim_key: str, kind: str, amount: int, promotion_code: str):
        uid = user.miniapp_user_id
        if not await self.repo.create(uid, claim_key, kind, amount):
            if not await self.repo.acquire(claim_key, datetime.now(timezone.utc) - PENDING_STALE):
                return None  # 이미 지급됐거나 다른 요청이 지급 중이다.

        row = await self.repo.find(claim_key)
        # 지급 요청이 응답 없이 끊겼다면 실제로는 지급됐을 수 있다. 저장해 둔 key를 다시 쓰면
        # 이미 쓴 key라는 4113이 돌아오므로, 이중 지급 없이 지급 완료로 확정할 수 있다.
        key = None
        if row.grant_key and row.grant_key_at and datetime.now(timezone.utc) - row.grant_key_at < KEY_REUSE:
            key = row.grant_key
        try:
            if key is None:
                key = await get_promotion_key(user.anon_key)
                await self.repo.set_grant_key(claim_key, key)
            await execute_promotion(user.anon_key, promotion_code, key, amount)
        except TossPartnerError as e:
            if e.code != "4113":
                await self.repo.mark(claim_key, "FAILED", e.code)
                print(f"포인트 지급 거절: {claim_key} {e.code}")
                return None
        except TossPartnerUnavailable as e:
            await self.repo.mark(claim_key, "FAILED", "unavailable")
            print(f"포인트 지급 불가: {claim_key} {e}")
            return None
        return await self.repo.mark(claim_key, "DONE")

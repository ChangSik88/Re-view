from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from app.api.dependencies import get_optional_miniapp_user
from app.services.miniappService import MiniappService
from app.services.miniappRewardService import MiniappRewardService
from app.schemas.demoSchema import DemoInterpretRequest, DemoRankingResponse, DemoTarotResponse
from app.services.aiCallLogService import AiCall, AiCallLogService
from app.services.demoService import DemoService, DemoRateLimitError, DemoUnavailableError
from app.services.dreamGapService import DreamGapService

router = APIRouter()
demo_service = DemoService()
miniapp_service = MiniappService()
reward_service = MiniappRewardService()
gap_service = DreamGapService()
call_log_service = AiCallLogService()


def _get_visitor_id(request: Request) -> str:
    # 정상 경로: 클라이언트(app.js)가 localStorage에 만든 익명 ID를 헤더로 보낸다(ADR 0002).
    # IP가 아니라 이 값으로 방문자를 구분해야 공유 와이파이·CGNAT 뒤 오탐 차단이 없다.
    header_id = request.headers.get("x-demo-visitor-id")
    if header_id:
        return header_id.strip()[:100]  # 방어적 길이 제한. 카운터 dict 키로만 쓰이는 값이다.

    # 폴백 경로: JS 비활성·localStorage 차단·API 직접 호출처럼 헤더가 없는 드문 경우.
    # Render는 프록시 뒤에 있어 request.client.host는 방문자가 아니라 내부 프록시 IP다.
    forwarded_for = request.headers.get("x-forwarded-for")
    fallback_ip = forwarded_for.split(",")[0].strip() if forwarded_for else (
        request.client.host if request.client else "unknown"
    )
    # 정상 브라우저 트래픽은 이 분기를 안 타므로, 매 요청 IP를 로그에 남기던 이전 방식보다
    # "방문자 IP를 저장하지 않는다"(스펙 3.7)는 원칙과의 긴장이 훨씬 적다.
    print(f"[demo] 방문자 ID 헤더 없음, IP로 폴백: {fallback_ip!r}")
    return fallback_ip


# 타로 카드 형식 해몽. 옛 /interpret를 대체했다.
@router.post("/tarot", response_model=DemoTarotResponse)
async def tarot_dream(
    body: DemoInterpretRequest,
    request: Request,
    background: BackgroundTasks,
    miniapp_user=Depends(get_optional_miniapp_user),
):
    visitor_id = _get_visitor_id(request)
    has_ads_bundle = request.headers.get("x-miniapp-ads") == "1"
    # 미니앱은 토큰 발급에 실패해도 호출 출처(*.tossmini.com)로 구분한다. 출처 값은 저장하지 않는다.
    from_miniapp = miniapp_user is not None or request.headers.get("origin", "").endswith(".tossmini.com")
    call = AiCall(source="miniapp_token" if miniapp_user else "miniapp_no_token" if from_miniapp else "web")
    # 성공, 429, 503 모두 응답을 보낸 뒤에 저장한다. 내용은 demo_service.tarot이 채운다.
    background.add_task(call_log_service.record, call)
    try:
        # 검증된 미니앱 토큰과 광고 포함 번들 헤더(X-Miniapp-Ads: 1)가 모두 있을 때만 방문자 하루 한도를 건너뛴다.
        # 광고가 없는 기존 출시 번들(-8)은 이 헤더가 없어 하루 3회 한도를 유지한다.
        limit_visitor = miniapp_user is None or not has_ads_bundle
        reading, cases = await demo_service.tarot(body.dream, visitor_id, call, limit_visitor=limit_visitor)
        # 미니앱 토큰이 있을 때만 도감에 넣는다. 웹 데모는 토큰이 없어 그대로 동작한다.
        if miniapp_user is not None:
            await miniapp_service.record_card(miniapp_user.miniapp_user_id, reading.tag)
            # 토스 지급 호출은 느릴 수 있어 응답을 보낸 뒤에 한다. grant_for_dream은 실패를 로그만 남긴다.
            background.add_task(reward_service.grant_for_dream, miniapp_user)
        # 전수 익명 장면 수집도 응답 뒤에 한다. 스위치 확인과 실패 처리는 서비스가 한다.
        background.add_task(
            gap_service.collect, body.dream.strip(), cases, reading.tag, "miniapp" if from_miniapp else "web"
        )
        return reading
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except DemoRateLimitError as e:
        # 스펙 3.3의 429 바디는 {"detail", "reason"}이 평평한 구조라 HTTPException(dict detail)로는
        # {"detail": {"detail":..., "reason":...}}처럼 중첩되어 버린다. JSONResponse로 직접 반환한다.
        return JSONResponse(
            status_code=429,
            content={"detail": "지금은 더 해몽할 수 없어요.", "reason": e.reason},
        )
    except DemoUnavailableError as e:
        # Gemini 한도 초과일 때만 reason(ai_minute, ai_daily)을 붙인다. 시간 초과와 그 밖의 실패는
        # 예전과 같은 {"detail"}이라 reason을 모르는 웹과 미니앱도 그대로 동작한다.
        content = {"detail": "지금은 해몽을 불러올 수 없어요."}
        if e.reason:
            content["reason"] = e.reason
        return JSONResponse(status_code=503, content=content)


@router.get("/ranking", response_model=DemoRankingResponse)
async def get_ranking():
    return await demo_service.get_ranking()

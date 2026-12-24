import os
import secrets
from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import HTMLResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from app.services.opsService import OpsService

basic = HTTPBasic(auto_error=False)
ops_service = OpsService()
# static/은 누구나 받을 수 있는 폴더라 templates/에 둔다.
_PAGE = (Path(__file__).resolve().parents[1] / "templates" / "ops.html").read_text(encoding="utf-8")


# 비밀번호만 본다. 사용자 이름 칸에는 아무 값이나 넣어도 된다.
def require_ops(response: Response, credentials: HTTPBasicCredentials | None = Depends(basic)) -> None:
    password = os.getenv("OPS_PASSWORD")
    if not password:
        raise HTTPException(status_code=403, detail="OPS_PASSWORD가 설정되지 않아 열 수 없습니다.")
    if credentials is None or not secrets.compare_digest(credentials.password.encode(), password.encode()):
        raise HTTPException(status_code=401, detail="비밀번호가 필요합니다.", headers={"WWW-Authenticate": "Basic"})
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Frame-Options"] = "DENY"


router = APIRouter(dependencies=[Depends(require_ops)], include_in_schema=False)


@router.get("", response_class=HTMLResponse)
async def ops_page():
    return _PAGE


@router.get("/data")
async def ops_data(start: date, end: date):
    try:
        return await ops_service.dashboard(start, end)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

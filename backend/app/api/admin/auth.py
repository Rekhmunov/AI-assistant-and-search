from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import redis.asyncio as redis

from app.api.deps import clear_admin_cookie, get_current_admin, get_db, get_redis, set_admin_cookie
from app.core.auth_limits import client_ip
from app.core.config import get_settings
from app.core.request_security import verify_allowed_origin
from app.core.security import create_admin_token, verify_password
from app.models.admin_user import AdminUser
from app.schemas.admin import AdminLoginRequest, AdminUserOut
from app.services.admin_audit import log_admin_action

router = APIRouter(prefix="/auth", tags=["admin-auth"])


@router.post("/login")
async def admin_login(
    body: AdminLoginRequest,
    request: Request,
    response: Response,
    db: Annotated[AsyncSession, Depends(get_db)],
    redis_client: Annotated[redis.Redis, Depends(get_redis)],
):
    settings = get_settings()
    verify_allowed_origin(request)

    ip = client_ip(request)
    email = body.email.lower()
    ip_key = f"admin_login_attempts:ip:{ip}"
    pair_key = f"admin_login_attempts:pair:{ip}:{email}"
    ip_attempts = int(await redis_client.get(ip_key) or 0)
    pair_attempts = int(await redis_client.get(pair_key) or 0)
    if ip_attempts >= 20 or pair_attempts >= 10:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Слишком много попыток входа — попробуйте через 15 минут")

    result = await db.execute(select(AdminUser).where(AdminUser.email == body.email.lower()))
    admin = result.scalar_one_or_none()
    if not admin or not admin.is_active or not verify_password(body.password, admin.password_hash):
        ip_attempts = await redis_client.incr(ip_key)
        if ip_attempts == 1:
            await redis_client.expire(ip_key, 900)
        pair_attempts = await redis_client.incr(pair_key)
        if pair_attempts == 1:
            await redis_client.expire(pair_key, 900)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Неверный email или пароль")

    admin.last_login_at = datetime.now(timezone.utc)
    token = create_admin_token(str(admin.id), settings)
    await log_admin_action(
        db,
        admin=admin,
        action="admin.login",
        ip_address=ip,
    )
    await db.commit()
    await redis_client.delete(pair_key)

    set_admin_cookie(response, token)
    return {"ok": True, "admin": AdminUserOut.model_validate(admin)}


@router.post("/logout")
async def admin_logout(
    response: Response,
    admin: Annotated[AdminUser, Depends(get_current_admin)],
    db: Annotated[AsyncSession, Depends(get_db)],
    request: Request,
):
    await log_admin_action(
        db,
        admin=admin,
        action="admin.logout",
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    clear_admin_cookie(response)
    return {"ok": True}


@router.get("/me", response_model=AdminUserOut)
async def admin_me(admin: Annotated[AdminUser, Depends(get_current_admin)]):
    return admin

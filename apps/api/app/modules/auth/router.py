from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import AppError
from app.core.rate_limit import SlidingWindowLimiter
from app.modules.audit.service import record_audit
from app.modules.auth import service
from app.modules.auth.deps import get_current_session
from app.modules.auth.models import UserSession
from app.modules.auth.schemas import LoginIn, SessionOut, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])


def _client_ip(request: Request) -> str | None:
    # Atrás do Caddy o uvicorn roda com --proxy-headers, então client.host já é o IP real.
    return request.client.host if request.client else None


def _limiter(request: Request) -> SlidingWindowLimiter:
    limiter: SlidingWindowLimiter = request.app.state.login_limiter
    return limiter


@router.post("/login", response_model=SessionOut, summary="Entrar com e-mail e senha")
async def login(
    data: LoginIn, request: Request, response: Response, db: AsyncSession = Depends(get_db)
) -> SessionOut:
    settings = get_settings()
    ip = _client_ip(request)
    key = f"login:{ip}:{service.normalize_email(data.email)}"
    limiter = _limiter(request)
    if limiter.is_blocked(key):
        retry = limiter.retry_after(key)
        raise AppError(
            429,
            "rate_limited",
            "Muitas tentativas de login. Aguarde alguns minutos e tente novamente.",
            headers={"Retry-After": str(retry)},
        )

    user = await service.authenticate(db, data.email, data.password)
    if user is None:
        limiter.hit(key)
        await record_audit(db, action="auth.login_failed", ip=ip, changes={"email": data.email})
        await db.commit()
        raise AppError(401, "invalid_credentials", "E-mail ou senha incorretos.")

    limiter.reset(key)
    session, token = await service.create_session(
        db, user, ip=ip, user_agent=request.headers.get("user-agent")
    )
    await record_audit(db, action="auth.login", actor=user, ip=ip)
    await db.commit()

    response.set_cookie(
        settings.session_cookie_name,
        token,
        max_age=settings.session_ttl_hours * 3600,
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
        path="/",
    )
    return SessionOut(user=UserOut.model_validate(user), csrf_token=session.csrf_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, summary="Sair")
async def logout(
    request: Request,
    session: UserSession = Depends(get_current_session),
    db: AsyncSession = Depends(get_db),
) -> Response:
    await service.revoke_session(db, session)
    await record_audit(db, action="auth.logout", actor=session.user, ip=_client_ip(request))
    await db.commit()
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(get_settings().session_cookie_name, path="/")
    return response


@router.get("/me", response_model=SessionOut, summary="Usuário logado")
async def me(session: UserSession = Depends(get_current_session)) -> SessionOut:
    return SessionOut(user=UserOut.model_validate(session.user), csrf_token=session.csrf_token)

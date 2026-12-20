"""Authentication endpoints for login, registration, profiles and API keys."""
import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.database import get_db
from app.core.unit_of_work import CommitBeforeResponseRoute
from app.core.auth import (
    decode_access_token,
    hash_password,
    verify_password,
    create_access_token,
    hash_api_key,
)
from app.core.security import (
    AUTH_COOKIE_NAME,
    get_bearer_token_optional,
    get_current_user,
    get_current_user_optional,
    require_roles,
)
from app.core.token_revocation import (
    TokenRevocationUnavailable,
    revoke_access_token,
    revoke_user_tokens,
)
from app.core.audit import record_audit_event
from app.core.email_util import send_plain_email
from app.core.rate_limit import (
    assert_under_rate_limit,
    change_password_user_rule,
    check_rate_limit,
    client_ip,
    forgot_password_account_rule,
    forgot_password_ip_rule,
    login_account_rule,
    login_ip_rule,
    record_rate_limit_hit,
    reset_password_ip_rule,
)
from app.models import User, ApiKey, PasswordResetToken, Role, generate_api_key_prefix
from app.schemas.auth_schema import (
    Token,
    UserCreate,
    UserRead,
    PasswordChangeRequest,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    ApiKeyCreate,
    ApiKeyCreated,
    ApiKeyRead,
)
from app.core.config import settings
from app.core.startup_checks import deployment_looks_like_production

router = APIRouter(
    prefix="/auth", tags=["auth"],
    route_class=CommitBeforeResponseRoute,
)
log = logging.getLogger(__name__)

# Cookie max-age (seconds) to match access token expiry
COOKIE_MAX_AGE = settings.access_token_expire_minutes * 60


def _auth_cookie_secure() -> bool:
    """Mark the cookie Secure unless this is a plain-http local deployment.

    Browsers drop a Secure cookie set over http (except on localhost itself), so
    reaching a loopback-configured stack by LAN IP or from a phone made sign-in
    return 200 yet leave the user on /login. Production-shaped deployments, and
    any with an https frontend URL, keep Secure.
    """
    if settings.debug:
        return False
    if (settings.frontend_base_url or "").strip().lower().startswith("https://"):
        return True
    return deployment_looks_like_production(settings)


def _set_auth_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=AUTH_COOKIE_NAME,
        value=token,
        max_age=COOKIE_MAX_AGE,
        path="/",
        httponly=True,
        samesite="lax",
        secure=_auth_cookie_secure(),
    )


async def _revoke_all_user_tokens(user_id: str) -> int:
    """Revoke every access token issued to the user so far, or fail the request.

    Failing closed (503) rolls back the password write: a password that changed
    while old sessions stayed valid would defeat the point of changing it.
    """
    try:
        return await revoke_user_tokens(user_id)
    except TokenRevocationUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Token revocation is unavailable; the password was not changed",
        ) from exc


@router.post("/login", response_model=Token)
async def login(
    request: Request,
    response: Response,
    form: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db),
):
    """Login with email + password. Returns JWT and sets auth_token cookie for UI."""
    try:
        ip = client_ip(request)
        account = form.username.strip().lower()
        acct_rule = login_account_rule(account)
        ip_rule = login_ip_rule(ip)
        try:
            # Failed attempts only count toward the window (SEC-107). Successful
            # sign-ins must not lock a legitimate operator out of the UI/e2e suite.
            await assert_under_rate_limit(acct_rule)
        except HTTPException as rate_error:
            if rate_error.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
                try:
                    await record_audit_event(
                        db,
                        action="rate_limit_lockout",
                        resource_type="auth",
                        details={"account": account, "ip": ip},
                    )
                    await db.commit()
                except Exception as audit_err:
                    await db.rollback()
                    log.warning("Audit log on login rate-limit lockout failed: %s", audit_err)
            raise
        await assert_under_rate_limit(ip_rule)

        result = await db.execute(
            select(User).where(User.email == form.username, User.is_active == True)
        )
        user = result.scalar_one_or_none()
        if not user or not verify_password(form.password, user.hashed_password):
            await record_rate_limit_hit(acct_rule)
            await record_rate_limit_hit(ip_rule)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Incorrect email or password",
                headers={"WWW-Authenticate": "Bearer"},
            )
        # Ensure JWT sub and role are strings (DB may return UUID or enum)
        sub = str(user.id)
        role = user.role.value if hasattr(user.role, "value") else str(user.role)
        token = create_access_token(sub=sub, role=role)
        _set_auth_cookie(response, token)
        try:
            await record_audit_event(
                db,
                action="login",
                resource_type="user",
                resource_id=str(user.id),
                actor_user_id=str(user.id),
                details={"method": "password", "ip": ip},
            )
        except Exception as audit_err:
            log.warning("Audit log on login failed (non-fatal): %s", audit_err)
        return Token(access_token=token)
    except HTTPException:
        raise
    except Exception as e:
        log.exception("Login failed: %s", e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Sign in failed. Check backend logs for details.",
        ) from e


@router.post("/logout")
async def logout(
    response: Response,
    db: AsyncSession = Depends(get_db),
    current_user: User | None = Depends(get_current_user_optional),
    bearer_token: str | None = Depends(get_bearer_token_optional),
):
    """Revoke the presented access token and clear the browser cookie."""
    response.delete_cookie(key=AUTH_COOKIE_NAME, path="/")
    revoked_jti: str | None = None
    if current_user is not None and bearer_token:
        payload = decode_access_token(bearer_token)
        if payload is not None:
            revoked_jti = await revoke_access_token(payload)
    if current_user is not None:
        await record_audit_event(
            db,
            action="logout",
            resource_type="user",
            resource_id=str(current_user.id),
            actor_user_id=str(current_user.id),
            details={
                "token_revoked": revoked_jti is not None,
                "jti": revoked_jti,
            },
        )
    return {"status": "ok"}


@router.post("/forgot-password")
async def forgot_password(
    body: ForgotPasswordRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Request a password reset email (always returns 200 to avoid email enumeration)."""
    email_norm = body.email.strip().lower()
    await check_rate_limit(forgot_password_account_rule(email_norm))
    await check_rate_limit(forgot_password_ip_rule(client_ip(request)))
    result = await db.execute(select(User).where(func.lower(User.email) == email_norm))
    user = result.scalar_one_or_none()
    out: dict = {"status": "ok"}
    if not user or not user.is_active:
        return out
    await db.execute(delete(PasswordResetToken).where(PasswordResetToken.user_id == user.id))
    raw = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.password_reset_token_ttl_minutes)
    db.add(PasswordResetToken(user_id=user.id, token_hash=token_hash, expires_at=expires_at))
    await db.flush()
    await record_audit_event(
        db,
        action="password_reset_request",
        resource_type="user",
        resource_id=str(user.id),
        actor_user_id=None,
        details={"ip": client_ip(request)},
    )
    reset_url = f"{settings.frontend_base_url.rstrip('/')}/login/reset-password?token={raw}"
    subject = "Reset your AI Asset Hub password"
    text = (
        f"You requested a password reset.\n\n"
        f"Open this link (it expires in {settings.password_reset_token_ttl_minutes} minutes):\n{reset_url}\n"
    )
    try:
        outcome = await run_in_threadpool(send_plain_email, user.email, subject, text)
        if outcome == "sent":
            log.info("Password reset email sent for user_id=%s", user.id)
        elif outcome == "skipped_no_smtp":
            log.warning(
                "Password reset requested but SMTP is not configured; user_id=%s will not receive mail",
                user.id,
            )
        else:
            log.warning("Password reset email failed to send for user_id=%s", user.id)
    except Exception as e:
        log.warning("Password reset email delivery raised: %s", e)
    if settings.password_reset_return_link_debug:
        out["reset_url"] = reset_url
    return out


@router.post("/reset-password")
async def reset_password(
    body: ResetPasswordRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Complete password reset using token from email link."""
    await check_rate_limit(reset_password_ip_rule(client_ip(request)))
    token_hash = hashlib.sha256(body.token.encode("utf-8")).hexdigest()
    r = await db.execute(select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash))
    row = r.scalar_one_or_none()
    now = datetime.now(timezone.utc)
    if not row:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset link")
    exp = row.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset link")
    ur = await db.execute(select(User).where(User.id == row.user_id))
    user = ur.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid reset link")
    user.hashed_password = hash_password(body.new_password)
    await db.execute(delete(PasswordResetToken).where(PasswordResetToken.user_id == user.id))
    await db.flush()
    # A reset usually means the old password is not trusted: end every session.
    await _revoke_all_user_tokens(str(user.id))
    await record_audit_event(
        db,
        action="password_reset_complete",
        resource_type="user",
        resource_id=str(user.id),
        actor_user_id=str(user.id),
        details={"tokens_revoked": True},
    )
    return {"status": "ok"}


@router.post("/change-password")
async def change_password(
    body: PasswordChangeRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Rotate password for the signed-in account (browser cookie or bearer).

    Every access token issued to the account before the change stops working,
    including the one used for this request. The response carries a fresh
    ``access_token`` (and re-sets the browser cookie when the request used it)
    so the session performing the change continues.
    """
    await check_rate_limit(change_password_user_rule(str(current_user.id)))
    if not verify_password(body.current_password, current_user.hashed_password):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")
    current_user.hashed_password = hash_password(body.new_password)
    await db.flush()
    cutoff_ms = await _revoke_all_user_tokens(str(current_user.id))
    role = current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)
    token = create_access_token(sub=str(current_user.id), role=role, issued_after_ms=cutoff_ms)
    if request.cookies.get(AUTH_COOKIE_NAME):
        _set_auth_cookie(response, token)
    await record_audit_event(
        db,
        action="password_change",
        resource_type="user",
        resource_id=str(current_user.id),
        actor_user_id=str(current_user.id),
        details={"tokens_revoked": True},
    )
    return {"status": "ok", "access_token": token, "token_type": "bearer"}


@router.post("/register", response_model=UserRead, status_code=201)
async def register(
    body: UserCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_roles(Role.ADMIN),
):
    """Create a new user (admin only)."""
    result = await db.execute(select(User).where(User.email == body.email))
    if result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )
    if body.organization_id:
        from app.models.organization import Organization

        org = (
            await db.execute(select(Organization).where(Organization.id == body.organization_id))
        ).scalar_one_or_none()
        if not org:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid organization_id")
    user = User(
        email=body.email,
        hashed_password=hash_password(body.password),
        role=body.role,
        full_name=body.full_name,
        organization_id=body.organization_id,
    )
    db.add(user)
    await db.flush()
    await record_audit_event(
        db,
        action="user_register",
        resource_type="user",
        resource_id=str(user.id),
        actor_user_id=str(current_user.id),
        details={"email": body.email, "role": body.role.value if hasattr(body.role, "value") else str(body.role)},
    )
    await db.refresh(user)
    return UserRead.model_validate(user)


@router.get("/users", response_model=list[UserRead])
async def list_users(
    db: AsyncSession = Depends(get_db),
    current_user: User = require_roles(Role.ADMIN),
):
    """List all users (admin only). Used for tenant directory and org assignment UI."""
    result = await db.execute(select(User).order_by(User.email))
    return [UserRead.model_validate(u) for u in result.scalars().all()]


@router.get("/me", response_model=UserRead)
async def me(current_user: User = Depends(get_current_user)):
    """Return current authenticated user."""
    return UserRead.model_validate(current_user)


@router.get("/api-keys", response_model=list[ApiKeyRead])
async def list_api_keys(
    db: AsyncSession = Depends(get_db),
    current_user: User = require_roles(Role.ADMIN),
):
    """List your API keys (name and non-secret prefix only; revoked keys are marked)."""
    result = await db.execute(
        select(ApiKey)
        .where(ApiKey.user_id == current_user.id)
        .order_by(ApiKey.created_at.desc())
    )
    rows = list(result.scalars().all())
    return [
        ApiKeyRead(
            id=k.id,
            name=k.name,
            key_prefix=k.key_prefix,
            created_at=k.created_at,
            revoked=k.revoked_at is not None,
        )
        for k in rows
    ]


@router.post("/api-keys", response_model=ApiKeyCreated, status_code=201)
async def create_api_key(
    body: ApiKeyCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_roles(Role.ADMIN),
):
    """Create an API key for the current user. Plain key returned once."""
    plain_key = generate_api_key_prefix(settings.api_key_prefix)
    key_prefix = (plain_key[:20] + "…") if len(plain_key) > 20 else plain_key
    key_hash = hash_api_key(plain_key)
    api_key = ApiKey(
        user_id=current_user.id,
        key_hash=key_hash,
        name=body.name,
        key_prefix=key_prefix,
    )
    db.add(api_key)
    await db.flush()
    await record_audit_event(
        db,
        action="api_key_create",
        resource_type="api_key",
        resource_id=str(api_key.id),
        actor_user_id=str(current_user.id),
        details={"name": body.name},
    )
    await db.refresh(api_key)
    return ApiKeyCreated(
        id=api_key.id,
        name=api_key.name,
        key=plain_key,
        key_prefix=key_prefix,
    )


@router.delete("/api-keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_api_key(
    key_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_roles(Role.ADMIN),
) -> Response:
    """Revoke an API key you own. Idempotent if already revoked."""
    from datetime import datetime, timezone

    result = await db.execute(
        select(ApiKey).where(ApiKey.id == key_id, ApiKey.user_id == current_user.id)
    )
    k = result.scalar_one_or_none()
    if not k:
        raise HTTPException(status_code=404, detail="API key not found")
    if k.revoked_at is None:
        k.revoked_at = datetime.now(timezone.utc)
        await record_audit_event(
            db,
            action="api_key_revoke",
            resource_type="api_key",
            resource_id=str(k.id),
            actor_user_id=str(current_user.id),
            details={},
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)

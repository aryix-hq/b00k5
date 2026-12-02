import uuid
from datetime import timedelta
from typing import List, Any, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Request, Response, Response, Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.api.deps import get_db, get_current_user, oauth2_scheme
from app.core.config import settings
from app.core.config import settings
from app.core.config import settings
from app.core.security import verify_password, get_password_hash, create_access_token, revoke_token, get_redis_client
from app.models.tenant import User, TenantUser, Tenant
from app.schemas.auth import LoginRequest, GoogleLoginRequest, Token, UserResponse

router = APIRouter()

def check_login_rate_limit(client_ip: str, email: str, max_attempts: int = 5, window_seconds: int = 60) -> None:
    """
    Redis-backed token-bucket rate limiter enforcing max attempts per IP and email.
    Raises HTTPException(429) if threshold exceeded (DEF-34).
    """
    r = get_redis_client()
    if not r:
        return
    try:
        clean_email = email.strip().lower()
        key_ip = f"rate_limit:login:ip:{client_ip}"
        key_user = f"rate_limit:login:user:{clean_email}"

        ip_count = r.incr(key_ip)
        if ip_count == 1:
            r.expire(key_ip, window_seconds)

        user_count = r.incr(key_user)
        if user_count == 1:
            r.expire(key_user, window_seconds)

        if ip_count > max_attempts or user_count > max_attempts:
            ttl = max(r.ttl(key_ip), r.ttl(key_user), 1)
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Too many failed login attempts. Please wait {ttl} seconds before trying again.",
                headers={"Retry-After": str(ttl)}
            )
    except HTTPException:
        raise
    except Exception:
        pass

def clear_login_rate_limit(client_ip: str, email: str) -> None:
    r = get_redis_client()
    if r:
        try:
            clean_email = email.strip().lower()
            r.delete(f"rate_limit:login:ip:{client_ip}")
            r.delete(f"rate_limit:login:user:{clean_email}")
        except Exception:
            pass

@router.post("/google/login", response_model=Token)
async def google_login(payload: GoogleLoginRequest, response: Response, db: AsyncSession = Depends(get_db)):
    """
    Seamless 1-click Google OAuth / Gmail sign-in.
    Verifies Google OIDC id_token before provisioning or signing in.
    """
    if not payload.id_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Google OIDC id_token"
        )

    import httpx
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            verify_res = await client.get(
                "https://oauth2.googleapis.com/tokeninfo",
                params={"id_token": payload.id_token}
            )
        if verify_res.status_code != 200:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired Google id_token"
            )
        claims = verify_res.json()
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unable to verify Google id_token"
        )

    if str(claims.get("email_verified", "")).lower() != "true":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google account email is not verified"
        )
    if settings.APP_ENV.lower() == "production" and not settings.GOOGLE_CLIENT_ID:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google OAuth is not configured for this production environment (GOOGLE_CLIENT_ID missing)."
        )
    if settings.GOOGLE_CLIENT_ID and claims.get("aud") != settings.GOOGLE_CLIENT_ID:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google token audience mismatch"
        )

    email_clean = (claims.get("email") or "").strip().lower()
    if not email_clean or "@" not in email_clean:
        raise HTTPException(status_code=400, detail="Invalid Google account email address")
    if payload.email and payload.email.strip().lower() != email_clean:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google token email mismatch"
        )

    # 1. Lookup user by email
    result = await db.execute(select(User).where(User.email == email_clean))
    user = result.scalar_one_or_none()

    if not user:
        name_parts = (payload.name or email_clean.split("@")[0].replace(".", " ")).split(maxsplit=1)
        first_name = name_parts[0].capitalize()
        last_name = name_parts[1].capitalize() if len(name_parts) > 1 else "User"

        user = User(
            email=email_clean,
            password_hash=get_password_hash(str(uuid.uuid4())),
            first_name=first_name,
            last_name=last_name,
            is_active=True
        )
        db.add(user)
        await db.flush()

    # 2. Check existing active tenant associations for this user
    all_memberships_res = await db.execute(
        select(TenantUser).where(
            TenantUser.user_id == user.id,
            TenantUser.is_active == True
        ).order_by(TenantUser.is_primary.desc(), TenantUser.created_at.asc())
    )
    all_memberships = all_memberships_res.scalars().all()

    membership = None
    if payload.tenant_id:
        for m in all_memberships:
            if m.tenant_id == payload.tenant_id:
                membership = m
                break
        if not membership and all_memberships:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: User is not a member of the requested organization."
            )
    elif all_memberships:
        membership = all_memberships[0]

    if not membership:
        # Brand-new user with no organization: provision an isolated tenant (never attach to an existing tenant)
        from sqlalchemy import text
        rand_suffix = uuid.uuid4().hex[:4].upper()
        unique_pan = f"AABC{rand_suffix[:1]}{uuid.uuid4().int % 9000 + 1000}F"
        new_tenant = Tenant(
            legal_name=f"{user.first_name} {user.last_name} Enterprise Pvt Ltd",
            trade_name=f"{user.first_name} Enterprise",
            pan=unique_pan,
            state_code="29",
            registered_office="",
            currency="INR"
        )
        db.add(new_tenant)
        await db.flush()

        membership = TenantUser(
            tenant_id=new_tenant.id,
            user_id=user.id,
            role="owner",
            is_primary=True
        )
        db.add(membership)
        await db.flush()

        # Provision clean Schedule III Chart of Accounts (zero transactions)
        try:
            await db.execute(text("SELECT seed_tenant_chart_of_accounts(:tid)"), {"tid": str(new_tenant.id)})
        except Exception:
            pass

    await db.commit()

    tenant_id_str = str(membership.tenant_id) if membership else None
    role_str = membership.role.value if hasattr(membership.role, "value") else str(membership.role)

    is_super = bool(getattr(user, "is_super_admin", False))
    token_data = {
        "sub": str(user.id),
        "email": user.email,
        "tenant_id": tenant_id_str,
        "role": role_str,
        "is_super_admin": is_super
    }
    access_token = create_access_token(data=token_data)
    response.set_cookie(
        key="b00k5_token",
        value=access_token,
        httponly=True,
        samesite="lax",
        secure=(settings.APP_ENV.lower() == "production"),
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        path="/",
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user_id": str(user.id),
        "email": user.email,
        "tenant_id": tenant_id_str,
        "role": role_str,
        "is_super_admin": is_super
    }

@router.post("/login", response_model=Token)
async def login(credentials: LoginRequest, request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    client_ip = request.client.host if request.client else "127.0.0.1"
    check_login_rate_limit(client_ip, credentials.email)

    result = await db.execute(select(User).where(User.email == credentials.email))
    user = result.scalar_one_or_none()
    if not user or not verify_password(credentials.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Clear failed rate limit counter on successful authentication
    clear_login_rate_limit(client_ip, credentials.email)

    # Fetch user's active primary tenant membership
    tu_stmt = select(TenantUser).where(
        TenantUser.user_id == user.id,
        TenantUser.is_active == True
    )
    if credentials.tenant_id:
        tu_stmt = tu_stmt.where(TenantUser.tenant_id == credentials.tenant_id)
    tu_res = await db.execute(tu_stmt)
    membership = tu_res.scalars().first()

    if credentials.tenant_id and not membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: User is not a member of the requested organization."
        )

    tenant_id_str = str(membership.tenant_id) if membership else None
    role_str = (membership.role.value if hasattr(membership.role, "value") else str(membership.role)) if membership else None

    is_super = bool(getattr(user, "is_super_admin", False))
    token_data = {
        "sub": str(user.id),
        "email": user.email,
        "tenant_id": tenant_id_str,
        "role": role_str,
        "is_super_admin": is_super
    }
    access_token = create_access_token(data=token_data)
    response.set_cookie(
        key="b00k5_token",
        value=access_token,
        httponly=True,
        samesite="lax",
        secure=(settings.APP_ENV.lower() == "production"),
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        path="/",
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user_id": str(user.id),
        "email": user.email,
        "tenant_id": tenant_id_str,
        "role": role_str,
        "is_super_admin": is_super
    }

@router.get("/me")
async def get_me(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    # Fetch all tenants the user belongs to
    stmt = select(Tenant, TenantUser.role, TenantUser.din).join(
        TenantUser, Tenant.id == TenantUser.tenant_id
    ).where(TenantUser.user_id == current_user.id, TenantUser.is_active == True)
    res = await db.execute(stmt)
    tenants = []
    for tenant, role, din in res.all():
        tenants.append({
            "id": str(tenant.id),
            "legal_name": tenant.legal_name,
            "trade_name": tenant.trade_name,
            "cin": tenant.cin,
            "pan": tenant.pan,
            "gstin": tenant.gstin,
            "state_code": tenant.state_code,
            "role": role,
            "din": din
        })

    return {
        "id": str(current_user.id),
        "email": current_user.email,
        "first_name": current_user.first_name,
        "last_name": current_user.last_name,
        "is_active": current_user.is_active,
        "is_super_admin": bool(getattr(current_user, "is_super_admin", False)),
        "tenants": tenants
    }

@router.post("/logout")
async def logout(
    response: Response,
    token: Optional[str] = Depends(oauth2_scheme),
    current_user: User = Depends(get_current_user)
):
    """
    DEF-03: Revokes the active JWT access token server-side in Redis.
    Future API requests presenting this token are immediately rejected with 401 Unauthorized.
    """
    if token:
        revoke_token(token)
    response.delete_cookie("b00k5_token", path="/")

    return {
        "status": "logged_out",
        "message": "Successfully logged out and session revoked server-side."
    }

from app.api.v1.tenant_iam import switch_tenant_context, SwitchTenantRequest, SwitchTenantResponse

@router.post("/switch-tenant", response_model=SwitchTenantResponse)
async def auth_switch_tenant(
    payload: SwitchTenantRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Switches active company context and returns an updated JWT with the target company's claims.
    """
    return await switch_tenant_context(payload, current_user, db)


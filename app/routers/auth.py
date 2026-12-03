"""Accounts: register, sign in (rate limit + lockout), refresh, sign out, password change / reset, profile,
delete account, demo accounts."""
import secrets
from datetime import timedelta

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..accounts import erase_user
from ..agent import orchestrator as orch
from ..config import get_settings
from ..db import get_session
from ..mailer import get_mailer
from ..models import PasswordReset, PatientSetting, RefreshToken, Role, User
from ..schemas import (
    ChangePasswordIn, DeleteAccountIn, DemoLoginIn, ForgotIn, LoginIn, ProfileIn, RegisterIn, ResetIn, TokenOut,
)
from ..security import (
    REFRESH_COOKIE, REFRESH_PATH, _aware, burn_password_check, client_ip, current_user, hash_password, issue_refresh,
    limiter, make_token, real_now, revoke_all, revoke_family, rotate_refresh, token_hash, verify_password,
)
from ..seed import DEMO_ACCOUNTS, is_demo_email

router = APIRouter(prefix="/auth", tags=["auth"])


# ------------------------------------------------------------------ helpers
def _set_cookie(resp: Response, raw: str) -> None:
    s = get_settings()
    resp.set_cookie(REFRESH_COOKIE, raw, max_age=s.refresh_days * 86400, httponly=True, secure=s.cookie_secure,
                    samesite="strict", path=REFRESH_PATH)


def _clear_cookie(resp: Response) -> None:
    s = get_settings()
    resp.delete_cookie(REFRESH_COOKIE, path=REFRESH_PATH, httponly=True, secure=s.cookie_secure, samesite="strict")


def _token_out(u: User) -> TokenOut:
    return TokenOut(access_token=make_token(u), role=u.role.value, user_id=u.user_id, name=u.name, language=u.language,
                    onboarded=u.role != Role.patient or u.onboarded_at is not None)


async def _signed_in(session: AsyncSession, resp: Response, u: User) -> TokenOut:
    """A new sign-in: new refresh-token family in the cookie + an access token in the body."""
    raw = await issue_refresh(session, u)
    await session.commit()
    _set_cookie(resp, raw)
    return _token_out(u)


async def _by_email(session: AsyncSession, email: str) -> User | None:
    return (await session.execute(select(User).where(User.email == email, User.deleted_at.is_(None)))).scalar_one_or_none()


def _demo_allowed(u: User) -> bool:
    # demo accounts have a published password: they only work while demo mode is on (never in production)
    return not is_demo_email(u.email) or get_settings().demo_enabled


def _me(u: User) -> dict:
    return {"user_id": u.user_id, "name": u.name, "role": u.role.value, "phone": u.phone, "email": u.email,
            "language": u.language, "onboarded": u.role != Role.patient or u.onboarded_at is not None,
            "quiet_start": u.quiet_start, "quiet_end": u.quiet_end}


# ------------------------------------------------------------------ register / sign in
@router.post("/register", response_model=TokenOut, status_code=201)
async def register(body: RegisterIn, request: Request, resp: Response, session: AsyncSession = Depends(get_session)):
    """Anyone can create a patient, caregiver or doctor account (terms + privacy + prototype notice accepted)."""
    s = get_settings()
    limiter.hit("register:" + client_ip(request), s.rate_register_per_ip, 3600)
    if is_demo_email(body.email):  # reserved for demo accounts: answered like a taken email
        raise HTTPException(409, "Email already registered")
    role = Role(body.role)
    invite = None
    if body.invite_code:  # registering from an invite link = accepting it (one flow); only caregivers
        if role != Role.caregiver:
            raise HTTPException(422, "An invitation can only be accepted by a caregiver account")
        from .invites import find_invite
        invite = await find_invite(session, body.invite_code, lock=True)
    u = await _by_email(session, body.email)
    if u is not None:
        # a caregiver added by a patient before they had an account (no password yet) can claim it once
        if not (u.password_hash is None and u.role == Role.caregiver and role == Role.caregiver):
            raise HTTPException(409, "Email already registered")
        u.name, u.phone, u.language = body.name, body.phone, body.language
    else:
        u = User(name=body.name, email=body.email, phone=body.phone, role=role, language=body.language)
        session.add(u)
    u.password_hash = hash_password(body.password)
    u.terms_accepted_at = real_now()
    if role != Role.patient:
        u.onboarded_at = real_now()  # only patients have the safety wizard
    await session.flush()
    if role == Role.patient:
        session.add(PatientSetting(patient_id=u.user_id, language=body.language))
    if invite is not None:
        from .invites import bind_invite
        await bind_invite(session, invite, u)
    return await _signed_in(session, resp, u)


@router.post("/login", response_model=TokenOut)
async def login(body: LoginIn, request: Request, resp: Response, session: AsyncSession = Depends(get_session)):
    s = get_settings()
    limiter.hit("login:" + client_ip(request), s.rate_login_per_ip, 300)
    u = await _by_email(session, body.email)
    now = real_now()
    if u is not None and u.locked_until is not None and _aware(u.locked_until) > now:
        minutes = int((_aware(u.locked_until) - now).total_seconds() // 60) + 1
        raise HTTPException(423, f"Too many wrong passwords. Try again in {minutes} min.",
                            headers={"Retry-After": str(minutes * 60)})
    if u is None or u.password_hash is None:
        burn_password_check(body.password)
        raise HTTPException(401, "Wrong email or password")
    if not verify_password(body.password, u.password_hash):
        u.failed_logins += 1
        if u.failed_logins >= s.login_max_failures:
            u.failed_logins, u.locked_until = 0, now + timedelta(minutes=s.lockout_minutes)
        await session.commit()
        raise HTTPException(401, "Wrong email or password")
    if not _demo_allowed(u):
        raise HTTPException(403, "Demo accounts are switched off")
    u.failed_logins, u.locked_until = 0, None
    return await _signed_in(session, resp, u)


@router.post("/refresh", response_model=TokenOut)
async def refresh(resp: Response, session: AsyncSession = Depends(get_session),
                  token: str | None = Cookie(default=None, alias=REFRESH_COOKIE)):
    """New access token from the refresh cookie (rotated on every use)."""
    try:
        u, raw = await rotate_refresh(session, token)
    except HTTPException:
        _clear_cookie(resp)
        raise
    if not _demo_allowed(u):
        await revoke_all(session, u.user_id)
        await session.commit()
        raise HTTPException(401, "Session ended")
    await session.commit()
    _set_cookie(resp, raw)
    return _token_out(u)


@router.post("/logout", status_code=204)
async def logout(resp: Response, session: AsyncSession = Depends(get_session),
                 token: str | None = Cookie(default=None, alias=REFRESH_COOKIE)):
    """Sign out on this device: the refresh token's whole family is revoked. Works without an access token."""
    if token:
        row = (await session.execute(select(RefreshToken).where(RefreshToken.token_hash == token_hash(token)))).scalar_one_or_none()
        if row is not None:
            await revoke_family(session, row.family)
            await session.commit()
    _clear_cookie(resp)


@router.post("/logout-all", status_code=204)
async def logout_all(resp: Response, u: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    """Sign out everywhere: every refresh token and every access token stop working now."""
    u.token_version += 1
    await revoke_all(session, u.user_id)
    await session.commit()
    _clear_cookie(resp)


# ------------------------------------------------------------------ profile / password / delete
@router.get("/me")
async def me(u: User = Depends(current_user)):
    return _me(u)


@router.put("/me")
async def update_me(body: ProfileIn, u: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(u, k, v or None if k.startswith("quiet_") else v)
    if body.language and u.role == Role.patient:
        st = await session.get(PatientSetting, u.user_id)
        if st:
            st.language = body.language
    await session.commit()
    return _me(u)


@router.put("/password", response_model=TokenOut)
async def change_password(body: ChangePasswordIn, resp: Response, u: User = Depends(current_user),
                          session: AsyncSession = Depends(get_session)):
    """Every other session is signed out; this device gets new tokens."""
    if not verify_password(body.current_password, u.password_hash):
        s = get_settings()
        u.failed_logins += 1
        if u.failed_logins >= s.login_max_failures:  # a stolen access token must not allow guessing the password
            u.failed_logins, u.locked_until = 0, real_now() + timedelta(minutes=s.lockout_minutes)
            u.token_version += 1
            await revoke_all(session, u.user_id)
        await session.commit()
        raise HTTPException(400, "Current password is wrong")
    if body.new_password == body.current_password:
        raise HTTPException(422, "The new password must be different")
    u.password_hash = hash_password(body.new_password)
    u.token_version += 1
    u.failed_logins = 0
    await revoke_all(session, u.user_id)
    return await _signed_in(session, resp, u)


@router.delete("/me", status_code=204)
async def delete_me(body: DeleteAccountIn, resp: Response, u: User = Depends(current_user),
                    session: AsyncSession = Depends(get_session)):
    """Delete my account and my data (password required). Not possible during an active check-in or emergency."""
    if not verify_password(body.password, u.password_hash):
        raise HTTPException(400, "Password is wrong")
    if u.role == Role.patient:
        await orch.lock_patient(session, u.user_id)
        if await orch.active_alert_for(session, u.user_id) is not None:
            raise HTTPException(409, "A check-in or emergency is in progress. Try again when it is finished.")
    await erase_user(session, u)
    await session.commit()
    _clear_cookie(resp)


# ------------------------------------------------------------------ forgot / reset password
@router.post("/forgot")
async def forgot(body: ForgotIn, request: Request, session: AsyncSession = Depends(get_session)):
    """Always the same answer, whether or not the email exists (no account enumeration in production)."""
    s = get_settings()
    limiter.hit("forgot:" + client_ip(request), s.rate_forgot_per_ip, 3600)
    out = {"message": "If an account exists for this email, a reset link has been sent.", "dev_reset_link": None}
    u = await _by_email(session, body.email)
    if u is None or u.password_hash is None or is_demo_email(u.email):
        return out
    raw = secrets.token_urlsafe(32)
    now = real_now()
    await session.execute(update(PasswordReset).where(PasswordReset.user_id == u.user_id, PasswordReset.used_at.is_(None))
                          .values(used_at=now))  # only the newest link works
    session.add(PasswordReset(user_id=u.user_id, token_hash=token_hash(raw), created_at=now,
                              expires_at=now + timedelta(minutes=s.reset_token_minutes)))
    await session.commit()
    out["dev_reset_link"] = await get_mailer().send_password_reset(u, f"{s.public_base_url}/reset-password?token={raw}")
    return out


@router.post("/reset")
async def reset_password(body: ResetIn, request: Request, session: AsyncSession = Depends(get_session)):
    limiter.hit("reset:" + client_ip(request), get_settings().rate_login_per_ip, 300)
    row = (await session.execute(select(PasswordReset).where(PasswordReset.token_hash == token_hash(body.token))
                                 .with_for_update())).scalar_one_or_none()
    if row is None or row.used_at is not None or _aware(row.expires_at) <= real_now():
        raise HTTPException(400, "This reset link is invalid or has expired")
    u = await session.get(User, row.user_id)
    if u is None or u.deleted_at is not None:
        raise HTTPException(400, "This reset link is invalid or has expired")
    row.used_at = real_now()
    u.password_hash = hash_password(body.new_password)
    u.token_version += 1
    u.failed_logins, u.locked_until = 0, None
    await revoke_all(session, u.user_id)
    await session.commit()
    return {"ok": True}


# ------------------------------------------------------------------ demo accounts
def _demo_on():
    if not get_settings().demo_enabled:
        raise HTTPException(404, "Not found")


@router.get("/demo-accounts", dependencies=[Depends(_demo_on)])
async def demo_accounts(session: AsyncSession = Depends(get_session)):
    """One-tap demo accounts for the login page (demo mode only, never production)."""
    found = {u.email: u for u in (await session.execute(select(User).where(
        User.email.in_([a[0] for a in DEMO_ACCOUNTS]), User.deleted_at.is_(None)))).scalars()}
    return [{"email": e, "name": found[e].name, "role": found[e].role.value, "about": about}
            for e, _, _, _, _, about in DEMO_ACCOUNTS if e in found]


@router.post("/demo-login", response_model=TokenOut, dependencies=[Depends(_demo_on)])
async def demo_login(body: DemoLoginIn, request: Request, resp: Response, session: AsyncSession = Depends(get_session)):
    limiter.hit("login:" + client_ip(request), get_settings().rate_login_per_ip, 300)
    if body.email not in {a[0] for a in DEMO_ACCOUNTS}:
        raise HTTPException(404, "Not a demo account")
    u = await _by_email(session, body.email)
    if u is None:
        raise HTTPException(404, "Not a demo account")
    return await _signed_in(session, resp, u)

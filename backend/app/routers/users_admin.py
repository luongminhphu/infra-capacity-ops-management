"""Cài đặt → Người dùng & quyền (admin): every account with its sign-in source, passkeys and module roles,
local accounts without a password (passkey invite link); Cài đặt → Đăng nhập & bảo mật: the sign-in /
App Proxy configuration as the server sees it."""
import datetime as dt
import json
import os
import re
from typing import Any, Dict

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import access, passkeys
from ..config import get_settings
from ..database import get_db
from ..models import ApiToken, AuditLog, PasskeyInvite, User, UserPasskey
from ..security import is_admin, require_admin, client_ip
from ..features import get_features, is_on
from ..spend import service
from ..spend.roles import LABELS as SPEND_ROLE_LABELS, ROLES as SPEND_ROLES
from ..timeutil import to_iso_utc

router = APIRouter(prefix="/api/admin", tags=["admin-users"])
USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._@-]{2,63}$")


def _invite_url(request: Request, token: str) -> str:
    """The token is in the fragment (#…): browsers never send it, so it stays out of proxy / App Proxy logs."""
    passkeys.require_public_url(request)
    base = get_settings().public_base() or str(request.base_url).rstrip("/")
    return f"{base}/#passkey_invite={token}"


def _user_out(u: User, n_keys: int, invite) -> Dict[str, Any]:
    return {"id": u.id, "username": u.username, "displayName": u.display_name, "source": u.auth_source or "local",
            "hasPassword": (u.password_hash or "").startswith("$2"), "passkeys": n_keys, "isAdmin": is_admin(u),
            "lastLoginAt": to_iso_utc(u.last_login_at) if u.last_login_at else None,
            "inviteExpiresAt": to_iso_utc(invite.expires_at) if invite else None,
            # Module roles on the same page (changed through /api/spend/admin/users/{id}/role, audited there).
            "spendRole": u.spend_role or "none", "spendRoleSource": u.spend_role_source,
            "ownerAdmin": bool(u.owner_admin), "role": access.role_of(u), "roleSource": u.app_role_source, "disabledAt": to_iso_utc(u.disabled_at) if u.disabled_at else None}


@router.get("/users", summary="Danh sách tài khoản kèm số passkey")
def list_users(user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    counts = dict(db.query(UserPasskey.user_id, func.count(UserPasskey.id)).group_by(UserPasskey.user_id).all())
    now = dt.datetime.utcnow()
    invites = {i.user_id: i for i in db.query(PasskeyInvite).filter(PasskeyInvite.used_at.is_(None), PasskeyInvite.expires_at > now)}
    rows = db.query(User).order_by(User.auth_source, User.username).limit(2000).all()
    return {"items": [_user_out(u, counts.get(u.id, 0), invites.get(u.id)) for u in rows],
            "spend": {"on": is_on(get_features(db), "spend"), "roles": [{"value": r, "label": SPEND_ROLE_LABELS[r]} for r in SPEND_ROLES]},
            "roles": [{"value": r, "label": lbl} for r, lbl in access.ROLES.items()]}


@router.post("/users", summary="Tạo tài khoản cục bộ đăng nhập bằng passkey")
def create_local_user(request: Request, data: Dict[str, Any] = Body(...), user: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    """Local account WITHOUT a password: it signs in with the passkey created through the invite link."""
    name = str(data.get("username") or "").strip().lower()
    if not USERNAME_RE.match(name):
        raise HTTPException(400, "Tên đăng nhập 3–64 ký tự: chữ thường, số, . _ @ -")
    if db.query(User.id).filter(func.lower(User.username) == name).first():
        raise HTTPException(409, "Tên đăng nhập đã tồn tại.")
    u = User(username=name, display_name=str(data.get("displayName") or "").strip()[:128] or None,
             password_hash="!passkey", auth_source="local")
    db.add(u)
    db.flush()
    token, exp = passkeys.create_invite(db, u, user.username)
    service.audit(db, user, request, "auth.user.create", target=name, method="passkey")
    db.commit()
    return {"user": _user_out(u, 0, None), "inviteUrl": _invite_url(request, token), "expiresAt": to_iso_utc(exp)}


def _local(db: Session, user_id: int) -> User:
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "Không tìm thấy tài khoản.")
    if (u.auth_source or "local") != "local":
        raise HTTPException(400, "Tài khoản Microsoft không dùng passkey của ứng dụng.")
    return u


@router.post("/users/{user_id}/passkey-invite", summary="Tạo liên kết mời đăng ký passkey")
def new_invite(user_id: int, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    u = _local(db, user_id)
    if u.disabled_at is not None:
        raise HTTPException(409, "Tài khoản đang khoá: mở khoá trước khi tạo link mời.")
    token, exp = passkeys.create_invite(db, u, admin.username)
    service.audit(db, admin, request, "auth.passkey.invite", target=u.username)
    db.commit()
    return {"inviteUrl": _invite_url(request, token), "expiresAt": to_iso_utc(exp)}


@router.delete("/users/{user_id}/passkey-invite", summary="Huỷ liên kết mời đăng ký passkey")
def cancel_invite(user_id: int, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    u = _local(db, user_id)
    if not passkeys.drop_invites(db, u):
        raise HTTPException(404, "Tài khoản này không có link mời đang chờ.")
    service.audit(db, admin, request, "auth.passkey.invite_cancel", target=u.username)
    db.commit()
    return {"ok": True}


@router.put("/users/{user_id}/lock", summary="Khoá hoặc mở khoá tài khoản cục bộ")
def set_lock(user_id: int, request: Request, data: Dict[str, Any] = Body(...), admin: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    """Locked: every sign-in is refused, open sessions, pending invites and MCP tokens end. Passkeys and roles stay for unlocking."""
    on = data.get("locked")
    if not isinstance(on, bool):
        raise HTTPException(422, "locked phải là true / false.")
    u = _local(db, user_id)
    if on and u.id == admin.id:
        raise HTTPException(409, "Không tự khoá tài khoản đang đăng nhập.")
    if on and u.username.lower() in get_settings().breakglass():
        raise HTTPException(409, "Đây là tài khoản dự phòng khẩn cấp (AUTH_BREAKGLASS_USERS), không khoá được ở đây.")
    if on != (u.disabled_at is not None):
        u.disabled_at = dt.datetime.utcnow() if on else None
        if on:
            u.session_version = (u.session_version or 0) + 1
            passkeys.drop_invites(db, u)
            db.query(ApiToken).filter(ApiToken.user_id == u.id, ApiToken.revoked_at.is_(None)).update(
                {ApiToken.revoked_at: u.disabled_at}, synchronize_session=False)      # unlocking must not bring an old token back
        service.audit(db, admin, request, "auth.user.lock" if on else "auth.user.unlock", target=u.username)
        db.commit()
    return {"ok": True, "disabledAt": to_iso_utc(u.disabled_at) if u.disabled_at else None}


@router.get("/users/{user_id}/passkeys", summary="Passkey của một tài khoản")
def user_passkeys(user_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    u = _local(db, user_id)
    return {"items": [passkeys.passkey_out(p) for p in db.query(UserPasskey).filter(UserPasskey.user_id == u.id).order_by(UserPasskey.created_at)]}


@router.delete("/users/{user_id}/passkeys/{passkey_id}", summary="Thu hồi passkey và kết thúc phiên của tài khoản")
def revoke_passkey(user_id: int, passkey_id: int, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    """Lost / replaced phone: the passkey stops working and every session of the account ends."""
    u = _local(db, user_id)
    pk = db.query(UserPasskey).filter(UserPasskey.id == passkey_id, UserPasskey.user_id == u.id).first()
    if not pk:
        raise HTTPException(404, "Không tìm thấy passkey.")
    service.audit(db, admin, request, "auth.passkey.revoke", target=u.username, name=pk.name)
    db.delete(pk)
    u.session_version = (u.session_version or 0) + 1        # lost phone: its open sessions end now too
    db.commit()
    return {"ok": True}


@router.get("/auth-status", summary="Cấu hình đăng nhập và App Proxy cùng phần còn thiếu")
def auth_status(request: Request, admin: User = Depends(require_admin)):
    """Sign-in / App Proxy settings as the server sees them, with what is missing (no secrets)."""
    s = get_settings()
    try:
        rp_id, origin = passkeys.relying_party(request, s)
    except HTTPException:
        rp_id, origin = "", ""
    seen = {"host": request.headers.get("host"), "scheme": request.url.scheme, "clientIp": client_ip(request),
            "forwardedHost": request.headers.get("x-forwarded-host"), "forwardedProto": request.headers.get("x-forwarded-proto")}
    checks = []

    def check(ok: bool, text: str, fix: str, na: bool = False, env: str = "") -> None:      # na: cannot be judged before PUBLIC_URL is set
        checks.append({"ok": ok or na, "na": na, "text": text, "fix": "" if ok or na else fix, "env": env})      # env = variable name, shown as a hint
    no_url = not s.public_base()
    check(bool(s.public_base()), f"Địa chỉ ngoài của ICO = {s.public_base() or '(trống)'}",
          "Đặt biến PUBLIC_URL = URL ngoài (vd https://ico-contoso.msappproxy.net hoặc tên miền riêng). App Proxy đổi Host header thành tên nội bộ.", env="PUBLIC_URL")
    check(s.public_base().startswith("https://"), "URL ngoài dùng HTTPS", "App Proxy luôn phục vụ HTTPS: PUBLIC_URL phải bắt đầu bằng https://", na=no_url)
    check(s.secure_cookies(), "Cookie phiên có cờ Secure", "Đặt COOKIE_SECURE=true hoặc PUBLIC_URL https://…", na=no_url and not s.secure_cookies())
    if s.auth_mode in ("entra", "both"):
        check(bool(s.entra_tenant_id and s.entra_client_id), "Đã khai báo ENTRA_TENANT_ID / ENTRA_CLIENT_ID", "Khai báo app registration trong Entra ID.")
        check(bool(s.oidc_redirect_uri()), f"Redirect URI = {s.oidc_redirect_uri() or '(trống)'}",
              "Đặt PUBLIC_URL (Redirect URI tự suy ra) hoặc ENTRA_REDIRECT_URI, và thêm đúng URI đó vào app registration (Web).")
    if s.passkey_enabled():
        check(bool(rp_id) and rp_id not in ("localhost",) or not s.public_base(), f"Passkey gắn với tên miền {rp_id or '(chưa có)'}",
              "Passkey chỉ dùng được trên đúng tên miền này — đặt PUBLIC_URL trước khi người dùng tạo passkey.")
    fwd = (os.environ.get("FORWARDED_ALLOW_IPS") or "").strip()
    # Behind App Proxy / an ingress every user arrives from the proxy's IP unless it is trusted: the login guard then
    # counts everyone as one IP, so 30 wrong passwords from anyone lock out every password sign-in for 15 minutes.
    check(bool(fwd) and (fwd not in ("127.0.0.1", "localhost") or not s.public_base()),
          f"IP của proxy được tin = {fwd or '(mặc định 127.0.0.1)'}",
          "Đặt biến FORWARDED_ALLOW_IPS = IP / dải IP của connector App Proxy hoặc ingress. Khi chưa đặt, mọi người dùng mang cùng IP của "
          "proxy: log sai IP và giới hạn đăng nhập sai theo IP chặn tất cả mọi người khi có 30 lần sai.", env="FORWARDED_ALLOW_IPS")
    return {"authMode": s.auth_mode, "localMethod": s.auth_local_method, "entraEnabled": s.entra_enabled(), "entraAutoRedirect": s.entra_auto_redirect,
            "publicUrl": s.public_base(), "redirectUri": s.oidc_redirect_uri(), "rpId": rp_id, "origin": origin,
            "secureCookies": s.secure_cookies(), "breakglass": s.breakglass(), "request": seen, "checks": checks}


@router.put("/users/{user_id}/owner-admin", summary="Bật hoặc tắt quyền quản lý Hệ thống & Owner")
def set_owner_admin(user_id: int, request: Request, data: Dict[str, Any] = Body(...), admin: User = Depends(require_admin),
                    db: Session = Depends(get_db, scope="function")):
    """Quyền quản trị Hệ thống & Owner (tạo / sửa hệ thống, gán VM, nhập Excel). Admins always have it."""
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(404, "Không tìm thấy người dùng.")
    on = data.get("ownerAdmin")
    if not isinstance(on, bool):
        raise HTTPException(422, "ownerAdmin phải là true / false.")
    before, target.owner_admin = bool(target.owner_admin), on
    db.add(AuditLog(username=admin.username, action="owners.user.admin", client_ip=client_ip(request),
                    detail=json.dumps({"target": target.username, "ownerAdmin": [before, on]})))
    db.commit()
    return {"ok": True, "ownerAdmin": on}


def _matrix_out(db: Session) -> Dict[str, Any]:
    return {"roles": [{"value": r, "label": lbl} for r, lbl in access.ROLES.items()],
            "levels": [{"value": x, "label": access.LEVEL_LABELS[x]} for x in access.LEVELS],
            "areas": [{"value": a, "label": lbl, "allowed": list(access.allowed_levels(a))} for a, (lbl, _) in access.AREAS.items()],
            "cells": access.matrix(db), "defaults": access.DEFAULTS}


@router.get("/roles", summary="Ma trận vai trò × nhóm tính năng")
def role_matrix(admin: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    return _matrix_out(db)


@router.put("/roles", summary="Lưu ma trận vai trò × nhóm tính năng")
def save_role_matrix(request: Request, data: Dict[str, Any] = Body(...), admin: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    """`cells` = {role: {area: level}}; a cell left out goes back to its default ({} = restore every default).
    `expect` = the cells the page was showing: 409 when someone changed the matrix meanwhile."""
    if data.get("expect") is not None and data["expect"] != access.matrix(db):
        raise HTTPException(409, "Ma trận vừa được người khác sửa. Tải lại trang rồi chỉnh tiếp.")
    try:
        changed = access.save_matrix(db, data.get("cells"), admin.username)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if changed:
        service.audit(db, admin, request, "auth.roles.matrix", changed=changed)
    service.commit_or_409(db, "Ma trận vừa được người khác sửa. Tải lại trang rồi chỉnh tiếp.")
    return _matrix_out(db)


@router.put("/users/{user_id}/app-role", summary="Đặt vai trò của tài khoản")
def set_app_role(user_id: int, request: Request, data: Dict[str, Any] = Body(...), admin: User = Depends(require_admin), db: Session = Depends(get_db, scope="function")):
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(404, "Không tìm thấy người dùng.")
    role = data.get("role")
    if role not in access.ROLES:
        raise HTTPException(422, "Vai trò không hợp lệ.")
    if is_admin(target):
        raise HTTPException(409, "Quản trị viên luôn có toàn quyền, không gán vai trò khác.")
    if target.app_role_source == "entra":
        raise HTTPException(409, "Vai trò của tài khoản này lấy từ app role Entra ID. Đổi trong Entra.")
    before, target.app_role, target.app_role_source = target.app_role, role, "ui"
    service.audit(db, admin, request, "auth.user.role", target=target.username, role=[before, role])
    db.commit()
    return {"ok": True, "role": role}

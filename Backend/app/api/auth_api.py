import hashlib
import secrets
from datetime import datetime, timedelta
from typing import Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from pydantic import BaseModel, EmailStr

from ..services.database import (
    get_db, single_p, placeholders, as_dict, first_value,
    USE_POSTGRES, DEMO_LOGIN_EMAIL, DEMO_LOGIN_PASSWORD, demo_password_hash
)

router = APIRouter(tags=["Authentication & Profiles"])

class LoginRequest(BaseModel):
    email: str
    password: str

class SignUpRequest(BaseModel):
    name: str
    email: str
    password: str
    phone: Optional[str] = ""
    place: Optional[str] = ""
    profile_image_url: Optional[str] = ""

class ProfileUpdateRequest(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    place: Optional[str] = None
    profile_image_url: Optional[str] = None

def hash_password(password: str, salt_email: str) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode(), salt_email.lower().encode(), 210_000
    ).hex()

def get_session_token(
    authorization: Optional[str] = Header(default=None),
    x_session_token: Optional[str] = Header(default=None),
    token: Optional[str] = Query(default=None)
) -> str:
    sess_token = x_session_token or token
    if not sess_token and authorization and authorization.startswith("Bearer "):
        sess_token = authorization[7:].strip()
    if not sess_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session token required"
        )
    return sess_token

def get_current_user_profile(token: str = Depends(get_session_token)) -> dict:
    p = single_p()
    with get_db() as (conn, cur):
        cur.execute(
            f"SELECT user_id, email FROM user_sessions WHERE token = {p}",
            [token]
        )
        session = cur.fetchone()
        if not session:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired session session"
            )
        sess_dict = as_dict(session)
        user_id = sess_dict["user_id"]
        email = sess_dict["email"]

        cur.execute(
            f"SELECT * FROM user_profiles WHERE user_id = {p} OR email = {p}",
            [user_id, email]
        )
        profile = cur.fetchone()
        if not profile:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User profile not found"
            )
        return as_dict(profile)

@router.post("/api/auth/login")
def login(req: LoginRequest):
    email = req.email.strip().lower()
    password = req.password
    p = single_p()

    with get_db() as (conn, cur):
        cur.execute(f"SELECT * FROM demo_users WHERE email = {p}", [email])
        user = cur.fetchone()

        if not user:
            # Fallback check for demo account if database was not seeded
            if email == DEMO_LOGIN_EMAIL and password == DEMO_LOGIN_PASSWORD:
                pw_hash = demo_password_hash()
                insert_user = "INSERT" if USE_POSTGRES else "INSERT OR REPLACE"
                cur.execute(
                    f"{insert_user} INTO demo_users (email, password_hash, display_name, role, is_active) "
                    f"VALUES ({placeholders(5)})",
                    (email, pw_hash, "BeHive Demo Beekeeper", "operator", 1)
                )
                conn.commit()
                cur.execute(f"SELECT * FROM demo_users WHERE email = {p}", [email])
                user = cur.fetchone()
            else:
                raise HTTPException(status_code=400, detail="Invalid email or password")

        user_dict = as_dict(user)
        expected_hash = user_dict.get("password_hash")
        computed_hash = hash_password(password, email)

        if not expected_hash or not secrets.compare_digest(computed_hash, expected_hash):
            raise HTTPException(status_code=400, detail="Invalid email or password")

        user_id = f"usr_{hashlib.md5(email.encode()).hexdigest()[:10]}"
        token = f"behive_sess_{secrets.token_hex(16)}"
        now = datetime.utcnow()
        expires = now + timedelta(days=30)

        now_str = now.isoformat() if USE_POSTGRES else now.strftime("%Y-%m-%d %H:%M:%S")
        exp_str = expires.isoformat() if USE_POSTGRES else expires.strftime("%Y-%m-%d %H:%M:%S")

        insert_sess = "INSERT" if USE_POSTGRES else "INSERT OR REPLACE"
        cur.execute(
            f"{insert_sess} INTO user_sessions (token, user_id, email, created_at, expires_at) "
            f"VALUES ({placeholders(5)})",
            (token, user_id, email, now_str, exp_str)
        )

        cur.execute(f"SELECT * FROM user_profiles WHERE email = {p} OR user_id = {p}", [email, user_id])
        prof = cur.fetchone()
        if not prof:
            insert_prof = "INSERT" if USE_POSTGRES else "INSERT OR REPLACE"
            cur.execute(
                f"{insert_prof} INTO user_profiles (user_id, name, email, phone, place, profile_image_url, created_at, updated_at) "
                f"VALUES ({placeholders(8)})",
                (user_id, user_dict.get("display_name", "BeKeeper"), email, "", "", "", now_str, now_str)
            )
            cur.execute(f"SELECT * FROM user_profiles WHERE user_id = {p}", [user_id])
            prof = cur.fetchone()

        conn.commit()
        prof_dict = as_dict(prof)

    return {
        "status": "success",
        "message": "Authenticated successfully",
        "token": token,
        "user": {
            "user_id": user_id,
            "email": email,
            "name": prof_dict.get("name", user_dict.get("display_name"))
        },
        "profile": prof_dict
    }

@router.post("/api/auth/signup")
def signup(req: SignUpRequest):
    email = req.email.strip().lower()
    p = single_p()
    pw_hash = hash_password(req.password, email)
    user_id = f"usr_{hashlib.md5(email.encode()).hexdigest()[:10]}"

    with get_db() as (conn, cur):
        cur.execute(f"SELECT email FROM demo_users WHERE email = {p}", [email])
        if cur.fetchone():
            raise HTTPException(status_code=400, detail="Account with this email already exists")

        insert_user = "INSERT" if USE_POSTGRES else "INSERT OR REPLACE"
        cur.execute(
            f"{insert_user} INTO demo_users (email, password_hash, display_name, role, is_active) "
            f"VALUES ({placeholders(5)})",
            (email, pw_hash, req.name, "operator", 1)
        )

        now = datetime.utcnow()
        now_str = now.isoformat() if USE_POSTGRES else now.strftime("%Y-%m-%d %H:%M:%S")

        insert_prof = "INSERT" if USE_POSTGRES else "INSERT OR REPLACE"
        cur.execute(
            f"{insert_prof} INTO user_profiles (user_id, name, email, phone, place, profile_image_url, created_at, updated_at) "
            f"VALUES ({placeholders(8)})",
            (user_id, req.name, email, req.phone or "", req.place or "", req.profile_image_url or "", now_str, now_str)
        )

        token = f"behive_sess_{secrets.token_hex(16)}"
        expires = now + timedelta(days=30)
        exp_str = expires.isoformat() if USE_POSTGRES else expires.strftime("%Y-%m-%d %H:%M:%S")

        insert_sess = "INSERT" if USE_POSTGRES else "INSERT OR REPLACE"
        cur.execute(
            f"{insert_sess} INTO user_sessions (token, user_id, email, created_at, expires_at) "
            f"VALUES ({placeholders(5)})",
            (token, user_id, email, now_str, exp_str)
        )

        conn.commit()

        cur.execute(f"SELECT * FROM user_profiles WHERE user_id = {p}", [user_id])
        prof_dict = as_dict(cur.fetchone())

    return {
        "status": "success",
        "message": "Account created successfully",
        "token": token,
        "user": {
            "user_id": user_id,
            "email": email,
            "name": req.name
        },
        "profile": prof_dict
    }

@router.get("/api/auth/me")
def get_session_info(profile: dict = Depends(get_current_user_profile)):
    return {
        "valid": True,
        "user_id": profile.get("user_id"),
        "email": profile.get("email"),
        "profile": profile
    }

@router.get("/api/auth/profile")
def get_profile(profile: dict = Depends(get_current_user_profile)):
    return {"profile": profile}

@router.put("/api/auth/profile")
def update_profile(req: ProfileUpdateRequest, profile: dict = Depends(get_current_user_profile)):
    user_id = profile["user_id"]
    p = single_p()
    now = datetime.utcnow()
    now_str = now.isoformat() if USE_POSTGRES else now.strftime("%Y-%m-%d %H:%M:%S")

    new_name = req.name if req.name is not None else profile.get("name")
    new_phone = req.phone if req.phone is not None else profile.get("phone")
    new_place = req.place if req.place is not None else profile.get("place")
    new_img = req.profile_image_url if req.profile_image_url is not None else profile.get("profile_image_url")

    with get_db() as (conn, cur):
        cur.execute(
            f"UPDATE user_profiles SET name = {p}, phone = {p}, place = {p}, profile_image_url = {p}, updated_at = {p} "
            f"WHERE user_id = {p}",
            (new_name, new_phone, new_place, new_img, now_str, user_id)
        )
        conn.commit()

        cur.execute(f"SELECT * FROM user_profiles WHERE user_id = {p}", [user_id])
        updated_dict = as_dict(cur.fetchone())

    return {
        "status": "success",
        "message": "Profile updated successfully",
        "profile": updated_dict
    }

@router.post("/api/auth/logout")
def logout(token: str = Depends(get_session_token)):
    p = single_p()
    with get_db() as (conn, cur):
        cur.execute(f"DELETE FROM user_sessions WHERE token = {p}", [token])
        conn.commit()
    return {"status": "success", "message": "Signed out successfully"}

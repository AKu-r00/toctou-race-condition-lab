import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, InvalidHashError
from fastapi import HTTPException, Request
from sqlalchemy import select
from app.db import SessionLocal
from app.config import SESSION_COOKIE
from app.models import AuthSession, User

password_hasher = PasswordHasher()
DUMMY_HASH = password_hasher.hash('dummy-session-password-never-used')


def hash_password(password):
    return password_hasher.hash(password)


def verify_password(password, encoded):
    try:
        return password_hasher.verify(encoded, password)
    except (VerificationError, InvalidHashError):
        return False


def session_digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def new_session(db, user_id):
    token = secrets.token_urlsafe(32)
    db.add(AuthSession(token_hash=session_digest(token), user_id=user_id,
                       expires_at=datetime.now(timezone.utc) + timedelta(hours=8)))
    return token


def current_user(request: Request):
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(401, 'Connectez-vous pour continuer.')
    with SessionLocal() as db:
        row = db.execute(select(User).join(AuthSession, AuthSession.user_id == User.id).where(
            AuthSession.token_hash == session_digest(token), AuthSession.expires_at > datetime.now(timezone.utc))).scalar_one_or_none()
        if row is None:
            raise HTTPException(401, 'Votre session a expiré. Veuillez vous reconnecter.')
        return {'id': row.id, 'email': row.email, 'name': row.name, 'is_admin': row.is_admin}




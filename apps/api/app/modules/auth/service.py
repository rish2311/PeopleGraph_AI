from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import User
from app.modules.auth.schemas import LoginRequest, RegisterRequest, UserOut
from app.modules.auth.security import hash_password, verify_password


class AuthError(Exception):
    def __init__(self, message: str, *, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def register_user(db: Session, payload: RegisterRequest) -> UserOut:
    existing = db.scalar(select(User).where(User.email == payload.email))
    if existing is not None:
        raise AuthError("An account with this email already exists.", status_code=409)

    user = User(
        email=payload.email,
        phone=payload.phone,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name,
        role="user",
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AuthError("An account with this email already exists.", status_code=409) from exc
    db.refresh(user)
    return UserOut.model_validate(user)


def authenticate_user(db: Session, payload: LoginRequest) -> UserOut:
    user = db.scalar(select(User).where(User.email == payload.email))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise AuthError("Invalid email or password.", status_code=401)
    return UserOut.model_validate(user)

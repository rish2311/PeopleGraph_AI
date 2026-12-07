from typing import Annotated

from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.db.models import User
from app.db.session import get_db


def get_current_user(
    db: Session = Depends(get_db),
    x_user_id: Annotated[int | None, Header(alias="X-User-Id")] = None,
) -> User:
    """Resolve the signed-in user from the client session header."""
    if x_user_id is None:
        raise HTTPException(status_code=401, detail="Authentication required.")
    user = db.get(User, x_user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid session.")
    return user

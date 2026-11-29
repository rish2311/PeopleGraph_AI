from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.modules.chat.providers import ProviderConfigError, ProviderUnavailableError
from app.modules.chat.schemas import ChatRequest, ChatResponse
from app.modules.chat.service import run_chat
from app.modules.chat.tools import InvalidToolCallError

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("", response_model=ChatResponse)
def chat(payload: ChatRequest, db: Session = Depends(get_db)) -> ChatResponse:
    try:
        return run_chat(db=db, message=payload.message, cfg=settings, history=payload.history)
    except ProviderConfigError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except ProviderUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except InvalidToolCallError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

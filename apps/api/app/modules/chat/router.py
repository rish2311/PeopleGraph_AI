from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.modules.chat.providers import ProviderConfigError, ProviderUnavailableError
from app.modules.chat.schemas import (
    ChatRequest,
    ChatResponse,
    EnrichContactOut,
    EnrichContactRequest,
)
from app.modules.chat.service import enrich_external_contact, run_chat
from app.modules.chat.tools import InvalidToolCallError
from app.modules.crustdata.client import (
    CrustdataCreditsError,
    CrustdataPermissionError,
    CrustdataRequestError,
    CrustdataUnavailableError,
)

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


@router.post("/enrich-contact", response_model=EnrichContactOut)
def enrich_contact(payload: EnrichContactRequest) -> EnrichContactOut:
    try:
        return enrich_external_contact(
            crustdata_person_id=payload.crustdata_person_id,
            profile_url=payload.profile_url,
            cfg=settings,
        )
    except ProviderConfigError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except InvalidToolCallError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except CrustdataCreditsError as exc:
        raise HTTPException(status_code=402, detail=str(exc)) from exc
    except CrustdataPermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except CrustdataRequestError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except CrustdataUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

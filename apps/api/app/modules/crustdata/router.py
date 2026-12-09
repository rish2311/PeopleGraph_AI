from fastapi import APIRouter, HTTPException

from app.core.config import settings
from app.modules.chat.providers import ProviderConfigError
from app.modules.crustdata.client import (
    CrustdataCreditsError,
    CrustdataPermissionError,
    CrustdataRequestError,
    CrustdataUnavailableError,
)
from app.modules.crustdata.schemas import CrustdataSearchOut, CrustdataSearchRequest
from app.modules.crustdata.service import search_external_people

router = APIRouter(prefix="/crustdata", tags=["crustdata"])


@router.post("/search", response_model=CrustdataSearchOut)
def search_people(payload: CrustdataSearchRequest) -> CrustdataSearchOut:
    try:
        return search_external_people(payload, settings)
    except ProviderConfigError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except CrustdataCreditsError as exc:
        raise HTTPException(status_code=402, detail=str(exc)) from exc
    except CrustdataPermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except CrustdataRequestError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except CrustdataUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

import random
import time
from typing import Any

import httpx

SEARCH_FIELDS = [
    "basic_profile",
    "social_handles",
]

# Interactive chat should not block on a long rate-limit window.
_MAX_RETRY_WAIT_SECONDS = 5.0
_MAX_ATTEMPTS = 3


class CrustdataError(Exception):
    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code


class CrustdataCreditsError(CrustdataError):
    """402. Retrying will not succeed until credits are added."""


class CrustdataPermissionError(CrustdataError):
    """401 or 403. The key is missing access, or it was rejected."""


class CrustdataRequestError(CrustdataError):
    """400. The filter or field list was rejected."""


class CrustdataUnavailableError(CrustdataError):
    """429 or 5xx after the retry budget, or the host could not be reached."""


class CrustdataClient:
    def __init__(self, api_key: str, base_url: str, api_version: str, timeout: float) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.api_version = api_version
        self.timeout = timeout

    def search_people(self, filters: dict[str, Any], limit: int = 10) -> dict[str, Any]:
        """POST /person/search. One page only. Does not enrich or fetch contact data."""
        payload = {
            "filters": filters,
            "limit": limit,
            "sorts": [{"field": "basic_profile.name", "order": "asc"}],
            "fields": SEARCH_FIELDS,
        }
        data = self._post("/person/search", payload)
        if not isinstance(data, dict):
            raise CrustdataUnavailableError(0, "Crustdata search returned an unexpected payload.")
        return data

    def enrich_contact(
        self,
        *,
        person_ids: list[int] | None = None,
        profile_urls: list[str] | None = None,
        fields: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        """POST /person/contact/enrich for one or a few already-selected people.

        Costs credits per requested field. Prefer business emails only unless the
        user asked for a phone number.
        """
        payload: dict[str, Any] = {
            "fields": fields or ["contact.business_emails"],
        }
        if person_ids:
            payload["crustdata_person_ids"] = person_ids
        elif profile_urls:
            payload["professional_network_profile_urls"] = profile_urls
        else:
            raise CrustdataRequestError(400, "Contact enrich needs a person id or profile URL.")

        data = self._post("/person/contact/enrich", payload)
        if not isinstance(data, list):
            raise CrustdataUnavailableError(0, "Crustdata contact enrich returned an unexpected payload.")
        return [item for item in data if isinstance(item, dict)]

    def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any] | list[Any]:
        url = f"{self.base_url}{path}"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "x-api-version": self.api_version,
        }
        last_status = 0
        last_message = "Crustdata request failed."
        for attempt in range(_MAX_ATTEMPTS):
            try:
                response = httpx.post(url, headers=headers, json=payload, timeout=self.timeout)
            except httpx.HTTPError as exc:
                last_status = 0
                last_message = f"Crustdata request failed: {type(exc).__name__}"
                if attempt == _MAX_ATTEMPTS - 1:
                    break
                time.sleep(min(1.0 + attempt, _MAX_RETRY_WAIT_SECONDS))
                continue

            if response.status_code == 402:
                raise CrustdataCreditsError(402, self._error_message(response))
            if response.status_code in (401, 403):
                raise CrustdataPermissionError(response.status_code, self._error_message(response))
            if response.status_code == 400:
                raise CrustdataRequestError(400, self._error_message(response))
            if response.status_code == 429 or response.status_code >= 500:
                last_status = response.status_code
                last_message = self._error_message(response)
                if attempt == _MAX_ATTEMPTS - 1:
                    break
                time.sleep(self._retry_wait(response))
                continue
            if response.status_code >= 400:
                raise CrustdataRequestError(response.status_code, self._error_message(response))

            try:
                data = response.json()
            except ValueError as exc:
                raise CrustdataUnavailableError(response.status_code, "Crustdata returned invalid JSON.") from exc
            if not isinstance(data, (dict, list)):
                raise CrustdataUnavailableError(response.status_code, "Crustdata returned an unexpected payload.")
            return data

        raise CrustdataUnavailableError(last_status, last_message)

    def _error_message(self, response: httpx.Response) -> str:
        try:
            message = (response.json().get("error") or {}).get("message")
        except ValueError:
            message = None
        text = message if isinstance(message, str) and message else f"Crustdata request failed (HTTP {response.status_code})."
        if self.api_key:
            text = text.replace(self.api_key, "[redacted]")
        return text[:300]

    def _retry_wait(self, response: httpx.Response) -> float:
        raw = response.headers.get("retry-after") or response.headers.get("x-ratelimit-reset") or "1"
        try:
            seconds = float(raw)
        except ValueError:
            seconds = 1.0
        return min(max(seconds, 0.0), _MAX_RETRY_WAIT_SECONDS) + random.uniform(0, 0.25)


def people_from_search(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Keep the fields the reply is allowed to use. Drop everything else."""
    profiles = payload.get("profiles")
    if not isinstance(profiles, list):
        return []
    people: list[dict[str, Any]] = []
    for profile in profiles:
        if not isinstance(profile, dict):
            continue
        person = _person_from_profile(profile)
        if person is not None:
            people.append(person)
    return people


def contact_from_enrich(payload: list[dict[str, Any]]) -> dict[str, Any]:
    """Pull the first matched business email and phone from a contact enrich response."""
    result: dict[str, Any] = {
        "email": None,
        "email_status": None,
        "phone": None,
        "crustdata_person_id": None,
    }
    for row in payload:
        matches = row.get("matches")
        if not isinstance(matches, list) or not matches:
            continue
        first = matches[0]
        if not isinstance(first, dict):
            continue
        person_data = first.get("person_data") or {}
        if not isinstance(person_data, dict):
            continue
        person_id = person_data.get("crustdata_person_id")
        if isinstance(person_id, int):
            result["crustdata_person_id"] = person_id
        contact = person_data.get("contact") or {}
        if not isinstance(contact, dict):
            continue
        emails = contact.get("business_emails")
        if isinstance(emails, list):
            for item in emails:
                if not isinstance(item, dict):
                    continue
                email = item.get("email")
                if isinstance(email, str) and email.strip():
                    result["email"] = email.strip()
                    status = item.get("status")
                    result["email_status"] = status if isinstance(status, str) else None
                    break
        phones = contact.get("phone_numbers")
        if isinstance(phones, list):
            for phone in phones:
                if isinstance(phone, str) and phone.strip():
                    result["phone"] = phone.strip()
                    break
                if isinstance(phone, dict):
                    number = phone.get("phone_number") or phone.get("number")
                    if isinstance(number, str) and number.strip():
                        result["phone"] = number.strip()
                        break
        if result["email"] or result["phone"]:
            return result
    return result


def _person_from_profile(profile: dict[str, Any]) -> dict[str, Any] | None:
    basic = profile.get("basic_profile") or {}
    if not isinstance(basic, dict):
        return None
    name = basic.get("name")
    if not isinstance(name, str) or not name.strip():
        return None
    headline = basic.get("headline") if isinstance(basic.get("headline"), str) else None
    current_title = basic.get("current_title") if isinstance(basic.get("current_title"), str) else None
    person_id = profile.get("crustdata_person_id")
    return {
        "crustdata_person_id": person_id if isinstance(person_id, int) else None,
        "full_name": name.strip(),
        "headline": headline.strip() if isinstance(headline, str) and headline.strip() else None,
        "current_title": current_title.strip() if isinstance(current_title, str) and current_title.strip() else None,
        "location": _location_text(basic.get("location")),
        "profile_url": _profile_url(profile.get("social_handles")),
    }


def _location_text(value: Any) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    if isinstance(value, dict):
        for key in ("full_location", "city", "country"):
            item = value.get(key)
            if isinstance(item, str) and item.strip():
                return item.strip()
    return None


def _profile_url(handles: Any) -> str | None:
    if not isinstance(handles, dict):
        return None
    ident = handles.get("professional_network_identifier")
    if not isinstance(ident, dict):
        return None
    url = ident.get("profile_url")
    if isinstance(url, str) and url.startswith("http"):
        return url
    return None

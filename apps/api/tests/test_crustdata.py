from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import app
from app.modules.crustdata.client import (
    CrustdataClient,
    CrustdataCreditsError,
    CrustdataUnavailableError,
    contact_from_enrich,
    people_from_search,
)
from app.modules.crustdata.filters import PersonLookup, filters_for_miss


def test_filters_use_documented_operators():
    filters = filters_for_miss(
        PersonLookup(name="Priya Shah", company="Synapse", title="Chief Executive Officer", country="India", city="Bengaluru"),
        tool_q="",
        tool_company="",
    )
    assert filters is not None
    by_field = {item["field"]: item for item in filters["conditions"] if "field" in item}
    assert by_field["basic_profile.name"]["type"] == "(.)"
    assert by_field["experience.employment_details.current.company_name"]["type"] == "(.)"
    assert by_field["basic_profile.location.country"] == {
        "field": "basic_profile.location.country",
        "type": "=",
        "value": "India",
    }
    assert by_field["basic_profile.location.city"]["value"] == "Bengaluru"
    title_group = next(item for item in filters["conditions"] if item.get("op") == "or")
    values = {(leaf["field"], leaf["value"]) for leaf in title_group["conditions"]}
    assert ("experience.employment_details.current.title", "Founder") in values
    assert ("basic_profile.headline", "CEO") in values
    assert not any(field.endswith("seniority_level") for field, _ in values)


def test_ceo_abbreviation_matches_founder_and_headline():
    filters = filters_for_miss(PersonLookup(), tool_q="CEO", tool_company="Synapse")
    assert filters["conditions"][0] == {
        "field": "experience.employment_details.current.company_name",
        "type": "(.)",
        "value": "Synapse",
    }
    title_group = filters["conditions"][1]
    assert title_group["op"] == "or"
    values = {(leaf["field"], leaf["type"], leaf["value"]) for leaf in title_group["conditions"]}
    assert ("experience.employment_details.current.title", "[.]", "CEO") in values
    assert ("experience.employment_details.current.title", "[.]", "Founder") in values
    assert ("basic_profile.headline", "[.]", "CEO") in values
    assert not any(field.endswith("seniority_level") for field, _, _ in values)


def test_empty_lookup_does_not_search():
    assert filters_for_miss(PersonLookup(), tool_q="", tool_company="") is None


def test_contact_from_enrich_reads_business_email_and_phone():
    contact = contact_from_enrich(
        [
            {
                "matched_on": 42,
                "matches": [
                    {
                        "person_data": {
                            "crustdata_person_id": 42,
                            "contact": {
                                "business_emails": [{"email": "arpit@creware.asia", "status": "deliverable"}],
                                "phone_numbers": ["+91 99999 00000"],
                            },
                        }
                    }
                ],
            }
        ]
    )
    assert contact == {
        "email": "arpit@creware.asia",
        "email_status": "deliverable",
        "phone": "+91 99999 00000",
        "crustdata_person_id": 42,
    }


def test_people_from_search_keeps_only_reply_fields():
    people = people_from_search(
        {
            "profiles": [
                {
                    "crustdata_person_id": 42,
                    "basic_profile": {
                        "name": "Priya Shah",
                        "headline": "Chief Executive Officer at Synapse",
                        "current_title": "Chief Executive Officer",
                        "summary": "Builds B2B products.",
                        "languages": ["English", "Hindi"],
                        "location": {
                            "full_location": "Bengaluru, Karnataka, India",
                            "city": "Bengaluru",
                            "state": "Karnataka",
                            "country": "India",
                        },
                    },
                    "social_handles": {
                        "professional_network_identifier": {"profile_url": "https://www.linkedin.com/in/priya-shah"}
                    },
                    "experience": {
                        "employment_details": {
                            "current": [{"name": "Synapse", "title": "Chief Executive Officer"}],
                            "past": [{"name": "Acme", "title": "VP Product"}],
                        }
                    },
                    "education": {
                        "schools": [{"school": "IIT Bombay", "degree": "B.Tech"}]
                    },
                },
                {"basic_profile": {"name": "  "}},
            ]
        }
    )
    assert people == [
        {
            "crustdata_person_id": 42,
            "full_name": "Priya Shah",
            "headline": "Chief Executive Officer at Synapse",
            "current_title": "Chief Executive Officer",
            "current_company": "Synapse",
            "summary": "Builds B2B products.",
            "location": "Bengaluru, Karnataka, India",
            "city": "Bengaluru",
            "state": "Karnataka",
            "country": "India",
            "languages": ["English", "Hindi"],
            "current_roles": [{"company": "Synapse", "title": "Chief Executive Officer"}],
            "past_roles": [{"company": "Acme", "title": "VP Product"}],
            "education": [{"school": "IIT Bombay", "degree": "B.Tech"}],
            "profile_url": "https://www.linkedin.com/in/priya-shah",
        }
    ]


def test_search_retries_429_then_returns(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("app.modules.crustdata.client.time.sleep", lambda _seconds: None)
    calls = {"n": 0}

    def fake_post(url: str, **kwargs):
        calls["n"] += 1
        assert kwargs["headers"]["Authorization"] == "Bearer test-key"
        assert kwargs["headers"]["x-api-version"] == "2025-11-01"
        assert url == "https://api.crustdata.com/person/search"
        if calls["n"] == 1:
            return httpx.Response(429, headers={"retry-after": "1"}, request=httpx.Request("POST", url))
        return httpx.Response(
            200,
            json={"profiles": [], "total_count": 0, "next_cursor": None},
            request=httpx.Request("POST", url),
        )

    with patch("app.modules.crustdata.client.httpx.post", side_effect=fake_post):
        payload = CrustdataClient("test-key", "https://api.crustdata.com", "2025-11-01", 5).search_people(
            {"field": "basic_profile.name", "type": "(.)", "value": "Ada"}
        )

    assert calls["n"] == 2
    assert payload["profiles"] == []


def test_402_is_not_retried(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("app.modules.crustdata.client.time.sleep", lambda _seconds: None)
    calls = {"n": 0}

    def fake_post(url: str, **kwargs):
        calls["n"] += 1
        return httpx.Response(
            402,
            json={"error": {"type": "insufficient_credits", "message": "Insufficient credits."}},
            request=httpx.Request("POST", url),
        )

    with patch("app.modules.crustdata.client.httpx.post", side_effect=fake_post):
        with pytest.raises(CrustdataCreditsError, match="Insufficient credits"):
            CrustdataClient("test-key", "https://api.crustdata.com", "2025-11-01", 5).search_people(
                {"field": "basic_profile.name", "type": "(.)", "value": "Ada"}
            )

    assert calls["n"] == 1


def test_500_gives_up_after_three_attempts(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("app.modules.crustdata.client.time.sleep", lambda _seconds: None)
    calls = {"n": 0}

    def fake_post(url: str, **kwargs):
        calls["n"] += 1
        return httpx.Response(500, json={"error": {"message": "boom"}}, request=httpx.Request("POST", url))

    with patch("app.modules.crustdata.client.httpx.post", side_effect=fake_post):
        with pytest.raises(CrustdataUnavailableError):
            CrustdataClient("test-key", "https://api.crustdata.com", "2025-11-01", 5).search_people(
                {"field": "basic_profile.name", "type": "(.)", "value": "Ada"}
            )

    assert calls["n"] == 3


def test_crustdata_search_endpoint_returns_people(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(
        "app.modules.crustdata.router.settings",
        Settings(crustdata_api_key="test-crustdata-key"),
    )

    def fake_post(url: str, **kwargs):
        assert url.endswith("/person/search")
        assert kwargs["json"]["filters"]["field"] == "basic_profile.name"
        assert kwargs["json"]["filters"]["value"] == "Ada"
        assert kwargs["json"]["fields"] == [
            "basic_profile",
            "social_handles",
            "experience",
            "education",
        ]
        return httpx.Response(
            200,
            json={
                "profiles": [
                    {
                        "crustdata_person_id": 9,
                        "basic_profile": {
                            "name": "Ada Lovelace",
                            "headline": "Mathematician",
                            "current_title": "Analyst",
                            "location": "London",
                        },
                        "social_handles": {
                            "professional_network_identifier": {
                                "profile_url": "https://www.linkedin.com/in/ada"
                            }
                        },
                        "experience": {
                            "employment_details": {
                                "current": [{"name": "Analytical Engines", "title": "Analyst"}]
                            }
                        },
                        "education": {"schools": [{"school": "University of London", "degree": "B.A."}]},
                    }
                ],
                "total_count": 1,
            },
            request=httpx.Request("POST", url),
        )

    with patch("app.modules.crustdata.client.httpx.post", side_effect=fake_post):
        res = TestClient(app).post("/api/v1/crustdata/search", json={"name": "Ada", "limit": 10})

    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 1
    assert data["items"][0]["full_name"] == "Ada Lovelace"
    assert data["items"][0]["crustdata_person_id"] == 9
    assert data["items"][0]["source"] == "crustdata"


def test_crustdata_search_endpoint_requires_a_filter():
    res = TestClient(app).post("/api/v1/crustdata/search", json={})
    assert res.status_code == 422


def test_crustdata_search_endpoint_requires_api_key(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(
        "app.modules.crustdata.router.settings",
        Settings(crustdata_api_key=""),
    )
    res = TestClient(app).post("/api/v1/crustdata/search", json={"company": "Creware"})
    assert res.status_code == 500
    assert "not configured" in res.json()["detail"].lower()

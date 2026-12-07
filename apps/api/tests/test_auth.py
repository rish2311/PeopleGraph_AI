from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.models import User
from app.db.session import get_db
from app.main import app
from app.modules.auth.security import verify_password


@pytest.fixture()
def db_session() -> Iterator[Session]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    with TestingSessionLocal() as session:
        yield session

    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client(db_session: Session) -> Iterator[TestClient]:
    def override_get_db() -> Iterator[Session]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_register_hashes_password_and_returns_user(client: TestClient, db_session: Session):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": "Jordan@Example.com",
            "phone": "+1 (415) 555-0138",
            "password": "securepass1",
            "full_name": "Jordan Morgan",
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["message"] == "Account created successfully."
    assert body["user"]["email"] == "jordan@example.com"
    assert body["user"]["phone"] == "+1 (415) 555-0138"
    assert body["user"]["full_name"] == "Jordan Morgan"
    assert "password" not in body["user"]
    assert "password_hash" not in body["user"]

    user = db_session.scalar(select(User).where(User.email == "jordan@example.com"))
    assert user is not None
    assert user.password_hash != "securepass1"
    assert verify_password("securepass1", user.password_hash)


def test_register_rejects_duplicate_email(client: TestClient):
    payload = {
        "email": "dup@example.com",
        "phone": "+14155550100",
        "password": "securepass1",
    }
    assert client.post("/api/v1/auth/register", json=payload).status_code == 201
    duplicate = client.post("/api/v1/auth/register", json={**payload, "phone": "+14155550101"})
    assert duplicate.status_code == 409
    assert "already exists" in duplicate.json()["detail"].lower()


def test_register_validates_inputs(client: TestClient):
    bad_email = client.post(
        "/api/v1/auth/register",
        json={"email": "not-an-email", "phone": "+14155550111", "password": "securepass1"},
    )
    assert bad_email.status_code == 422

    short_password = client.post(
        "/api/v1/auth/register",
        json={"email": "ok@example.com", "phone": "+14155550111", "password": "short"},
    )
    assert short_password.status_code == 422

    bad_phone = client.post(
        "/api/v1/auth/register",
        json={"email": "ok@example.com", "phone": "abc", "password": "securepass1"},
    )
    assert bad_phone.status_code == 422


def test_login_success_and_failure(client: TestClient):
    client.post(
        "/api/v1/auth/register",
        json={
            "email": "login@example.com",
            "phone": "+14155550222",
            "password": "correcthorse",
            "full_name": "Login User",
        },
    )

    ok = client.post(
        "/api/v1/auth/login",
        json={"email": "Login@Example.com", "password": "correcthorse"},
    )
    assert ok.status_code == 200
    assert ok.json()["user"]["email"] == "login@example.com"
    assert ok.json()["message"] == "Signed in successfully."

    bad = client.post(
        "/api/v1/auth/login",
        json={"email": "login@example.com", "password": "wrong-password"},
    )
    assert bad.status_code == 401
    assert bad.json()["detail"] == "Invalid email or password."

    missing = client.post(
        "/api/v1/auth/login",
        json={"email": "missing@example.com", "password": "correcthorse"},
    )
    assert missing.status_code == 401
    assert missing.json()["detail"] == "Invalid email or password."


def test_openapi_includes_auth_routes():
    paths = TestClient(app).get("/openapi.json").json()["paths"]
    assert "/api/v1/auth/register" in paths
    assert "/api/v1/auth/login" in paths

import io
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.config import Settings
from app.database import hash_token
from app.main import create_app

ADMIN = "test-admin-token"


class MemoryStore:
    """Same interface as MongoStore, kept in memory so tests need no database."""

    def __init__(self):
        self.tokens: dict[str, dict] = {}
        self.records: list[dict] = []
        self.online = True

    async def start(self): ...

    def close(self): ...

    async def ping(self):
        if not self.online:
            raise ConnectionError

    def _add(self, token, name, is_admin):
        info = {
            "id": str(len(self.tokens) + 1),
            "name": name,
            "is_admin": is_admin,
            "created_at": datetime.now(UTC),
            "last_used_at": None,
        }
        self.tokens[hash_token(token)] = info
        return info

    async def ensure_admin(self, token):
        self._add(token, "initial-admin", True)

    async def create_token(self, name, is_admin):
        token = f"token-for-{name}"
        return token, self._add(token, name, is_admin)

    async def find_token(self, token):
        return self.tokens.get(hash_token(token))

    async def list_tokens(self):
        return [
            {**info, "usage_count": sum(r["token_id"] == info["id"] for r in self.records)}
            for info in self.tokens.values()
        ]

    async def delete_token(self, token_id):
        for key, info in list(self.tokens.items()):
            if info["id"] == token_id:
                del self.tokens[key]
                return True
        return False

    async def record_usage(self, token_id, endpoint, metadata):
        self.records.append(
            {
                "token_id": token_id,
                "endpoint": endpoint,
                "timestamp": datetime.now(UTC),
                "metadata": metadata,
            }
        )

    async def usage(self, token_id, limit):
        return [r for r in reversed(self.records) if r["token_id"] == token_id][:limit]


@pytest.fixture
def store():
    return MemoryStore()


@pytest.fixture
def client(store):
    settings = Settings(_env_file=None, admin_token=ADMIN, max_image_size_mb=1)
    with TestClient(create_app(store=store, settings=settings)) as test_client:
        yield test_client


@pytest.fixture
def admin():
    return {"Authorization": f"Bearer {ADMIN}"}


@pytest.fixture
def member(client, admin):
    body = client.post("/auth/tokens", json={"name": "shop"}, headers=admin).json()
    return {"Authorization": f"Bearer {body['token']}"}


@pytest.fixture
def picture():
    def make(color, image_format="PNG", size=(64, 64)):
        buffer = io.BytesIO()
        Image.new("RGB", size, color).save(buffer, image_format)
        return buffer.getvalue()

    return make

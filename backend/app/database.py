"""MongoDB storage for API tokens and usage records."""

import hashlib
import secrets
from datetime import UTC, datetime

from bson import ObjectId
from bson.errors import InvalidId
from motor.motor_asyncio import AsyncIOMotorClient


def hash_token(token: str) -> str:
    """Tokens are long and random, so one fast hash is enough to protect them."""
    return hashlib.sha256(token.encode()).hexdigest()


def _object_id(value: str) -> ObjectId | None:
    try:
        return ObjectId(value)
    except (InvalidId, TypeError):
        return None


class MongoStore:
    def __init__(self, url: str, database: str):
        self._client = AsyncIOMotorClient(url, serverSelectionTimeoutMS=5000, tz_aware=True)
        self._tokens = self._client[database]["api_tokens"]
        self._usage = self._client[database]["api_usage"]

    async def start(self) -> None:
        await self.ping()
        await self._tokens.create_index("token_hash", unique=True)
        await self._usage.create_index([("token_id", 1), ("timestamp", -1)])

    async def ping(self) -> None:
        await self._client.admin.command("ping")

    def close(self) -> None:
        self._client.close()

    async def ensure_admin(self, token: str) -> None:
        """Register the configured admin token once."""
        await self._tokens.update_one(
            {"token_hash": hash_token(token)},
            {
                "$setOnInsert": {
                    "name": "initial-admin",
                    "is_admin": True,
                    "created_at": datetime.now(UTC),
                    "last_used_at": None,
                }
            },
            upsert=True,
        )

    async def create_token(self, name: str, is_admin: bool) -> tuple[str, dict]:
        token = secrets.token_urlsafe(32)
        document = {
            "token_hash": hash_token(token),
            "name": name,
            "is_admin": is_admin,
            "created_at": datetime.now(UTC),
            "last_used_at": None,
        }
        result = await self._tokens.insert_one(document)
        return token, self._public({**document, "_id": result.inserted_id})

    async def find_token(self, token: str) -> dict | None:
        document = await self._tokens.find_one({"token_hash": hash_token(token)})
        return self._public(document) if document else None

    async def list_tokens(self) -> list[dict]:
        pipeline = [{"$group": {"_id": "$token_id", "count": {"$sum": 1}}}]
        counts = {row["_id"]: row["count"] async for row in self._usage.aggregate(pipeline)}
        tokens = []
        async for document in self._tokens.find():
            public = self._public(document)
            tokens.append({**public, "usage_count": counts.get(public["id"], 0)})
        return tokens

    async def delete_token(self, token_id: str) -> bool:
        object_id = _object_id(token_id)
        if object_id is None:
            return False
        result = await self._tokens.delete_one({"_id": object_id})
        if result.deleted_count:
            await self._usage.delete_many({"token_id": token_id})
        return bool(result.deleted_count)

    async def record_usage(self, token_id: str, endpoint: str, metadata: dict) -> None:
        now = datetime.now(UTC)
        await self._usage.insert_one(
            {"token_id": token_id, "endpoint": endpoint, "timestamp": now, "metadata": metadata}
        )
        await self._tokens.update_one({"_id": ObjectId(token_id)}, {"$set": {"last_used_at": now}})

    async def usage(self, token_id: str, limit: int) -> list[dict]:
        cursor = self._usage.find({"token_id": token_id}, {"_id": 0, "token_id": 0})
        return await cursor.sort("timestamp", -1).limit(limit).to_list(length=limit)

    @staticmethod
    def _public(document: dict) -> dict:
        """Everything except the hash, which never leaves this module."""
        return {
            "id": str(document["_id"]),
            "name": document["name"],
            "is_admin": document["is_admin"],
            "created_at": document["created_at"],
            "last_used_at": document["last_used_at"],
        }

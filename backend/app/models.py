"""Request and response models."""

from datetime import datetime

from pydantic import BaseModel, Field


class TokenCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80, description="Label for the client using it")
    is_admin: bool = False


class TokenInfo(BaseModel):
    id: str
    name: str
    is_admin: bool
    created_at: datetime
    last_used_at: datetime | None = None
    usage_count: int = 0


class TokenCreated(TokenInfo):
    token: str = Field(description="Shown once. Only its hash is stored.")


class CategoryScore(BaseModel):
    name: str
    score: float = Field(ge=0, le=1)
    flagged: bool


class ModerationResult(BaseModel):
    is_safe: bool
    risk_score: float = Field(ge=0, le=1)
    categories: list[CategoryScore]
    engine: str
    image_sha256: str
    analyzed_at: datetime
    processing_time_ms: int


class UsageRecord(BaseModel):
    endpoint: str
    timestamp: datetime
    metadata: dict


class Health(BaseModel):
    status: str
    database: str

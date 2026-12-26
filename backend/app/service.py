"""Image validation and moderation, independent of the web framework."""

import hashlib
import io
import time
from datetime import UTC, datetime

from PIL import Image, UnidentifiedImageError

from .models import CategoryScore, ModerationResult
from .moderation import ModerationEngine

ALLOWED_FORMATS = ("JPEG", "PNG", "GIF", "WEBP")


class InvalidImageError(ValueError):
    """The upload is not an image this service accepts."""


def load_image(data: bytes, max_pixels: int) -> Image.Image:
    """Decode an upload, trusting its bytes rather than its declared type."""
    try:
        image = Image.open(io.BytesIO(data), formats=ALLOWED_FORMATS)
        if image.width * image.height > max_pixels:
            raise InvalidImageError("Image has too many pixels")
        image.load()
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError) as error:
        raise InvalidImageError("File is not a readable JPEG, PNG, GIF or WebP image") from error
    return image.convert("RGB")


def moderate(
    data: bytes, engine: ModerationEngine, threshold: float, max_pixels: int
) -> ModerationResult:
    started = time.perf_counter()
    scores = engine.score(load_image(data, max_pixels))
    risk = max(scores.values(), default=0.0)
    return ModerationResult(
        is_safe=risk < threshold,
        risk_score=round(risk, 4),
        categories=[
            CategoryScore(name=name, score=round(score, 4), flagged=score >= threshold)
            for name, score in scores.items()
        ],
        engine=engine.name,
        image_sha256=hashlib.sha256(data).hexdigest(),
        analyzed_at=datetime.now(UTC),
        processing_time_ms=round((time.perf_counter() - started) * 1000),
    )

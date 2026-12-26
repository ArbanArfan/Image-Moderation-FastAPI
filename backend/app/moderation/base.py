"""The contract every moderation engine follows."""

from typing import Protocol

from PIL import Image


class ModerationEngine(Protocol):
    """Scores an RGB image. Swap in a trained model or a cloud vision API here."""

    name: str

    def score(self, image: Image.Image) -> dict[str, float]:
        """Return a risk score between 0 and 1 for each category the engine supports."""
        ...

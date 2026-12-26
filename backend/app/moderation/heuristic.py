"""A small, deterministic demo engine.

It measures pixels, not meaning, so it must not be used to make real safety
decisions. It exists so the API can run end to end without a model or a paid key.
"""

import numpy as np
from PIL import Image


class HeuristicEngine:
    name = "heuristic-demo"
    _max_side = 512

    def score(self, image: Image.Image) -> dict[str, float]:
        sample = image.convert("RGB")
        sample.thumbnail((self._max_side, self._max_side))
        pixels = np.asarray(sample, dtype=np.float32)
        return {
            "nudity": self._skin_ratio(pixels),
            "violence": self._dark_red_ratio(pixels),
        }

    @staticmethod
    def _skin_ratio(pixels: np.ndarray) -> float:
        """Share of pixels inside a classic RGB skin-tone range."""
        r, g, b = pixels[..., 0], pixels[..., 1], pixels[..., 2]
        spread = pixels.max(axis=-1) - pixels.min(axis=-1)
        skin = (r > 95) & (g > 40) & (b > 20) & (spread > 15) & (r - g > 15) & (r > b)
        return float(skin.mean())

    @staticmethod
    def _dark_red_ratio(pixels: np.ndarray) -> float:
        """Share of pixels that are strongly and darkly red."""
        r, g, b = pixels[..., 0], pixels[..., 1], pixels[..., 2]
        red = (r > 70) & (r < 190) & (g < 50) & (b < 50)
        return float(red.mean())

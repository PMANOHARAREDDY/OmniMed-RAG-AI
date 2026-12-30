"""Multimodal cautious visual description module (prototype visual analyzer + optional HF VLM)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from api.config import get_settings

UNCERTAINTY_NOTE = (
    "UNCERTAIN IMAGE-DERIVED CONTENT: Automated visual descriptions are approximate and heavily affected "
    "by lighting, focus, angle, and skin tone. This system cannot diagnose any disease from an image alone."
)


@dataclass
class VisualDescriptionResult:
    description: str
    uncertainty_note: str
    confidence_level: str  # "low" | "moderate_low"
    backend_used: str
    is_too_uncertain: bool


class VisionDescriber:
    """Produces cautious, non-diagnostic visual descriptions for uploaded medical images."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self._hf_pipe = None

    def _try_load_hf_vlm(self):
        if not self.settings.enable_hf_models:
            return None
        if self._hf_pipe is None:
            try:
                from transformers import pipeline

                self._hf_pipe = pipeline(
                    "image-to-text",
                    model=self.settings.vlm_model_name,
                )
            except Exception:
                return None
        return self._hf_pipe

    def describe(self, image_path: str) -> VisualDescriptionResult:
        path = Path(image_path)
        if not path.exists():
            return VisualDescriptionResult(
                description="Unable to inspect uploaded image file. Please describe what you see in text.",
                uncertainty_note=UNCERTAINTY_NOTE,
                confidence_level="low",
                backend_used="unavailable",
                is_too_uncertain=True,
            )

        hf_pipe = self._try_load_hf_vlm()
        if hf_pipe is not None:
            try:
                with Image.open(path) as img:
                    rgb = img.convert("RGB")
                    raw = hf_pipe(rgb, max_new_tokens=60)
                    caption = raw[0].get("generated_text", "").strip() if raw else ""
                if caption:
                    cautious = (
                        f"Uncertain automated visual observation (non-diagnostic): {caption}. "
                        "Visual features such as texture, elevation, warmth, and exact border cannot be reliably "
                        "determined from a photograph alone; please review and edit this description."
                    )
                    return VisualDescriptionResult(
                        description=cautious,
                        uncertainty_note=UNCERTAINTY_NOTE,
                        confidence_level="moderate_low",
                        backend_used=f"hf:{self.settings.vlm_model_name}",
                        is_too_uncertain=False,
                    )
            except Exception:
                pass

        return self._heuristic_visual_describe(path)

    def _heuristic_visual_describe(self, path: Path) -> VisualDescriptionResult:
        """Deterministic CPU image-statistics descriptor — strictly non-diagnostic."""
        with Image.open(path) as img:
            rgb = img.convert("RGB")
            w, h = rgb.size
            arr = np.asarray(rgb.resize((160, 160)), dtype=np.float32)

        mean_rgb = arr.mean(axis=(0, 1))
        r_m, g_m, b_m = float(mean_rgb[0]), float(mean_rgb[1]), float(mean_rgb[2])
        brightness = float(arr.mean())
        gray = arr.mean(axis=2)
        contrast = float(gray.std())

        # Edge / texture sharpness via simple gradient magnitude
        gx = np.abs(np.diff(gray, axis=1))
        gy = np.abs(np.diff(gray, axis=0))
        edge_energy = float((gx.mean() + gy.mean()) / 2.0)

        # Redness / erythema proxy in center vs outer border
        ch, cw = arr.shape[:2]
        center = arr[ch // 4 : 3 * ch // 4, cw // 4 : 3 * cw // 4]
        outer_mask = np.ones((ch, cw), dtype=bool)
        outer_mask[ch // 4 : 3 * ch // 4, cw // 4 : 3 * cw // 4] = False
        outer = arr[outer_mask]

        center_red_excess = float(center[:, :, 0].mean() - (center[:, :, 1].mean() + center[:, :, 2].mean()) / 2.0)
        outer_red_excess = float(outer[:, 0].mean() - (outer[:, 1].mean() + outer[:, 2].mean()) / 2.0)
        red_diff = center_red_excess - outer_red_excess

        # Dark pigment contrast ratio
        center_lum = float(center.mean())
        outer_lum = float(outer.mean())
        lum_diff = outer_lum - center_lum

        # Assess image lighting / blur quality
        lighting_issue = brightness < 38 or brightness > 235
        blur_issue = contrast < 8.0 or min(w, h) < 40
        too_uncertain = lighting_issue and blur_issue

        observations: list[str] = []
        if lighting_issue:
            observations.append(
                "lighting appears unusually dark or overexposed, limiting visual clarity"
            )
        if blur_issue:
            observations.append(
                "image resolution or contrast is very low, making surface details unclear"
            )

        if red_diff > 18:
            observations.append(
                "a localized central area with noticeably increased reddish coloration compared with surrounding pixels"
            )
        elif center_red_excess > 25:
            observations.append(
                "broad reddish or pinkish surface tones across much of the visible region"
            )
        elif lum_diff > 28:
            observations.append(
                "a darker-toned central region contrasting with the surrounding lighter background"
            )
        else:
            observations.append(
                "subtle variation in surface coloration without a strongly contrasting central patch"
            )

        if edge_energy > 14:
            observations.append("pronounced visible texture, scaling, or sharp intensity transitions")
        elif edge_energy > 6:
            observations.append("moderate surface texture variation with partially defined borders")
        else:
            observations.append("relatively smooth color transitions with diffuse, indistinct borders")

        desc = (
            f"Uncertain prototype visual observation (non-diagnostic, {w}x{h} px): "
            f"Image shows {'; '.join(observations)}. "
            "No condition or disease can be identified from this photograph alone. "
            "Please add or correct details such as location, itch/pain, duration, scaling, warmth, or spreading."
        )
        return VisualDescriptionResult(
            description=desc,
            uncertainty_note=UNCERTAINTY_NOTE,
            confidence_level="low" if (lighting_issue or blur_issue) else "moderate_low",
            backend_used="local:cautious-visual-feature-descriptor-v1",
            is_too_uncertain=too_uncertain,
        )


_describer_singleton: VisionDescriber | None = None


def get_vision_describer() -> VisionDescriber:
    global _describer_singleton
    if _describer_singleton is None:
        _describer_singleton = VisionDescriber()
    return _describer_singleton

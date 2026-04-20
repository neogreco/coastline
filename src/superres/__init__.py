"""Super-resolution module for Sentinel-2 imagery.

Public API
----------
upsample_scene(scene, model_name, scale, weights_path) -> scene
    Upsample a single in-memory scene dict.

upsample_scenes(input_dir, output_dir, cfg) -> int
    Batch-upsample all preprocessed scenes; returns scene count.

load_model(name, weights_path, in_channels, scale) -> callable
    Low-level model factory.
"""
from .apply import upsample_scene, upsample_scenes
from .models import load_model

__all__ = ["upsample_scene", "upsample_scenes", "load_model"]

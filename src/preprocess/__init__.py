"""Satellite image preprocessing module.

Stages:
  1. Cloud filtering    — cloud_mask.filter_scenes()  ← implemented
  2. Coregistration     — coregister  (pending)
  3. Harmonization      — harmonize   (pending, multi-sensor only)
"""
from src.preprocess.cloud_mask import filter_scenes

__all__ = ["filter_scenes"]

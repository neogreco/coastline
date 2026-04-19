"""Shoreline extraction module.

Pipeline:
  1. Spectral index      — indices/spectral.py
  2. Otsu threshold      — threshold.otsu_threshold()
  3. Sub-pixel contours  — subpixel.extract_contours()
  4. Smooth + filter     — smoothing.smooth_coords(), filter_by_length()
  5. GeoDataFrame output — extract.extract_shoreline()
"""
from src.shoreline.extract import extract_shoreline

__all__ = ["extract_shoreline"]

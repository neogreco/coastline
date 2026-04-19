"""Módulo de preprocesamiento de imágenes satelitales.

Etapas:
  1. Filtrado de nubes — cloud_mask.filtrar_escenas()  ← implementado
  2. Coregistración   — coregister  (pendiente)
  3. Armonización     — harmonize   (pendiente, solo multi-sensor)
"""
from src.preprocess.cloud_mask import filtrar_escenas

__all__ = ["filtrar_escenas"]

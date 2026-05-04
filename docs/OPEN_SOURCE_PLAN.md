# Open Source Plan — publicación del código de tesis

Objetivo: maximizar el impacto académico y el aporte a la comunidad CoastSat **sin retrasar la defensa**. Estrategia: dos vías paralelas — repo propio con DOI (Vía A) + PRs upstream a CoastSat (Vía B).

---

## Decisión de licencia

**Pregunta clave:** ¿el código copia código de CoastSat o solo lo importa como dependencia?

| Caso | Licencia obligatoria |
|---|---|
| Solo `import coastsat` (Phase 3 v2 actual) | **MIT** o **Apache-2.0** (libre elección) |
| Copio funciones de CoastSat y las modifico | **GPLv3** (CoastSat es GPLv3, copyleft) |
| Mezcla: importo y además fork-eo módulos | **GPLv3** |

**Recomendación para esta tesis:** **Apache-2.0**.
- Phase 3 v2 solo importa, no copia → libertad de elección.
- Apache-2.0 incluye cláusula explícita de patentes (más seguro académicamente que MIT).
- Compatible con citas y forks downstream.
- Si más adelante se copia código de CoastSat, se hace en una rama/repo separado bajo GPLv3 (no contamina el principal).

Archivo `LICENSE` en raíz del repo, header en cada `.py`:
```python
# Copyright 2026 Emiliano [Apellido]
# Licensed under the Apache License, Version 2.0
```

---

## Vía A — Repo propio con DOI (prioridad alta)

**Nombre sugerido:** `coastsat-necochea` o `shoreline-necochea-quequen`.
**Plataforma:** GitHub (público), espejo opcional en Zenodo.

### Estructura mínima del repo

```
coastsat-necochea/
├── LICENSE                      # Apache-2.0
├── CITATION.cff                 # cita formal con DOI Zenodo
├── README.md                    # qué hace, cómo instalar, cómo correr, cómo citar
├── requirements.txt             # con CoastSat pinneado a versión testeada
├── pyproject.toml               # paquete instalable
├── config/
│   ├── pipeline_example.yaml    # config de ejemplo (no la del piloto real)
│   └── pipeline_piloto.yaml     # tu corrida real
├── src/                         # código (post Phase 3 v2)
├── tests/
├── notebooks/
│   ├── 01_explore_scene.ipynb
│   ├── 02_index_comparison.ipynb
│   ├── 03_threshold_tuning.ipynb
│   ├── 04_tide_sensitivity.ipynb
│   ├── 05_superres_qualitative.ipynb
│   └── 06_thesis_figures.ipynb
├── docs/
│   ├── architecture.md          # diagrama "extensión de CoastSat"
│   ├── reproducing_thesis.md    # paso a paso para replicar resultados
│   └── contributing.md
└── data/
    └── README.md                # explicar que data/raw/ y models/ son gitignored, dónde bajarlos
```

### CITATION.cff (template)

```yaml
cff-version: 1.2.0
title: "Coastsat-Necochea: extensión de CoastSat para análisis multi-índice y super-resolución de líneas de costa"
authors:
  - family-names: "[Apellido]"
    given-names: "Emiliano"
    affiliation: "UNICEN"
version: "1.0.0"
date-released: "2026-XX-XX"
doi: "10.5281/zenodo.XXXXXXX"
license: Apache-2.0
repository-code: "https://github.com/[user]/coastsat-necochea"
references:
  - type: software
    title: CoastSat
    authors:
      - family-names: Vos
        given-names: Kilian
    doi: "10.1016/j.envsoft.2019.104528"
```

### Workflow Zenodo → DOI

1. Crear cuenta Zenodo (gratis, ORCID-linkeable).
2. Conectar GitHub ↔ Zenodo (Settings → GitHub → activar el repo).
3. Crear release `v1.0.0` en GitHub al momento de defender → Zenodo genera DOI automáticamente.
4. Copiar DOI a `CITATION.cff` y al README.
5. En la tesis (§Anexo o §Implementación) citar: "Código disponible en https://github.com/[user]/coastsat-necochea, DOI: 10.5281/zenodo.XXXXXXX".

### Checklist pre-publicación

- [ ] LICENSE Apache-2.0 en raíz.
- [ ] CITATION.cff completo.
- [ ] README con: badge DOI, qué hace, install, ejemplo de corrida, cómo citar, link a tesis (si pública).
- [ ] requirements.txt con versiones pinneadas (CoastSat == X.Y.Z testeada).
- [ ] `data/raw/`, `models/`, `*.tif`, `*.geojson` grandes en `.gitignore`.
- [ ] Sin secrets (Earth Engine project ID en config de ejemplo, no la real).
- [ ] Tests verdes en CI (GitHub Actions con `pytest -q`).
- [ ] `notebooks/06_thesis_figures.ipynb` reproduce las figuras de §8.
- [ ] `docs/reproducing_thesis.md` paso a paso desde clone a resultados.

---

## Vía B — Contribuciones upstream a CoastSat (prioridad media)

PRs concretos al repo de CoastSat (https://github.com/kvos/CoastSat). Hacer **post-defensa** — no bloquean la tesis.

### PR candidatos (ordenados por impacto y facilidad)

**PR 1 — Fix de QA60 sobre costa (alta prioridad, alto valor)**
- Justificación: ya tenemos evidencia bibliográfica (Coluzzi 2018, Skakun 2022) + nuestro `docs/hallazgo_qa60_cloud_masking.md`.
- Cambio: opción `cloud_mask: cs+` o `s2cloudless` en lugar de QA60 puro para S2 sobre agua.
- Tamaño: medio (1 archivo, ~50 líneas + test).
- Probabilidad de aceptación: alta — bug documentado, fix validado.

**PR 2 — Soporte multi-índice (medio)**
- Justificación: hoy CoastSat hardcodea MNDWI. Permitir NDWI / MNDWI / AWEInsh por config.
- Cambio: parámetro `index` en `extract_shorelines`, dispatch a función de cálculo.
- Tamaño: medio (refactor de `SDS_shoreline.py`).
- Probabilidad: media — kvos puede preferir mantener simplicidad.

**PR 3 — Bandlist explícito en download para S2 (chico)**
- Justificación: AWEInsh requiere B12 (SWIR2), CoastSat S2 no lo trae por default.
- Cambio: parámetro `extra_bands` en `retrieve_images`.
- Tamaño: chico (~15 líneas).
- Probabilidad: alta.

**PR 4 — Carga de tides desde CSV genérico (chico)**
- Justificación: no todos los sitios tienen FES2014 confiable; SHN/IHC/NOAA publican CSVs.
- Cambio: loader alternativo en `SDS_tides`.
- Tamaño: chico-medio.
- Probabilidad: alta.

**PR 5 — Auto-detección de formato de máscara Landsat C2 (chico, alto valor)**
- Justificación: descubierto durante esta tesis al escalar a multi-sensor — CoastSat genera dos formatos de máscara para Landsat C2 según el batch de procesamiento (binaria 0/1 vs. raw QA_PIXEL bitmask). El segundo formato hace que cualquier filtro `cc_from_mask > 0` rechace el 100 % de las escenas, con alta tasa de pérdida silenciosa (en nuestro caso, 63 de 86 escenas L5 perdidas antes del fix).
- Cambio: heurística de auto-detección en el computo de cobertura nubosa: si > 90 % de píxeles ≠ 0 y la media > 256, decodificar bits 1-4 (dilated cloud / cirrus / cloud / cloud shadow) en lugar de tratar como binario. Implementación de referencia disponible en `src/preprocess/cloud_mask.py::cc_from_mask` del repositorio.
- Tamaño: chico (~30 líneas + tests).
- Probabilidad: alta — bug operacional con respaldo de uso real.

**PR 6 — Coregistration robusta a shapes heterogéneas (chico-medio)**
- Justificación: cuando el AOI está cerca del borde de dos paths Landsat (e.g. paths 224087 y 225087 sobre Necochea), las escenas tienen tamaño espacial diferente y `phase_cross_correlation` aborta con `ValueError: images must be same shape`. Sin manejo robusto, el stage entero se interrumpe.
- Cambio: cropear ambas escenas al área común antes de la correlación; si la intersección es < 50×50 px, devolver shift (0, 0) con warning en lugar de excepción. Implementación en `src/preprocess/coregister.py::estimate_shift`.
- Tamaño: chico (~20 líneas).
- Probabilidad: alta — corrección defensiva sin cambio de comportamiento para casos normales.

**PR 7 — Adaptador per-sensor de escala radiométrica y layout de bandas (medio, alto valor)**
- Justificación: Landsat Collection 2 Level-2 viene en float32 con valores 0-1 (reflectancia directa), mientras Sentinel-2 SR Harmonized viene en uint16 escalado por 10 000. Cualquier umbral espectral (detección de nubes, índices) calibrado para Sentinel-2 marca el 100 % de los píxeles Landsat. Adicionalmente, la banda 4 del `ms.tif` significa cosas distintas según el sensor (s2cloudless en S2, SWIR1 en Landsat). El pipeline de la presente tesis es Sentinel-2-first y no opera correctamente sobre Landsat sin este adaptador.
- Cambio: módulo `band_layout` que (a) detecta sensor desde el nombre del archivo, (b) normaliza a una escala común antes de aplicar umbrales, (c) expone una API unificada para acceder bandas por nombre semántico (`green`, `nir`, `swir1`, `swir2`) en lugar de por índice numérico.
- Tamaño: medio (uno-dos días, ~150 líneas + tests).
- Probabilidad: media — cambio estructural, requiere discusión previa con el mantenedor sobre la API.
- Beneficio: habilita series multi-decadales con coherencia metodológica entre sensores.

### Cómo aparecer como contributor

Cualquier PR mergeado te suma como contributor en la página del repo (avatar + commits visibles). Para citar formalmente:
- PR aceptado → tu nombre queda en el git log de CoastSat.
- En tu CV/LinkedIn: "Open source contributor to CoastSat (Vos et al. 2019), PRs #XXX, #YYY".
- En el paper que eventualmente saques de la tesis: agradecimiento + cita a CoastSat con tus PRs como referencia.

### Cómo NO arruinarlo

- No abrir 4 PRs el mismo día. Empezar con el #3 (chico, fácil de revisar) para ganar confianza con kvos.
- Discutir cada PR primero en un Issue: "Found that QA60 systematically misclassifies … is a PR welcome?"
- Cada PR: 1 cambio lógico, tests, docstring actualizado.

---

## Timeline alineado con la tesis

| Fase | Fecha | Acción |
|---|---|---|
| Phase 3 v2 + cierre piloto | abril–mayo 2026 | terminar código, tests verdes |
| Tesis escrita §6–§8 | mayo 2026 | usar resultados del piloto |
| Defensa | mayo–julio 2026 | foco total en defensa |
| **Día de la defensa** | día D | crear release v1.0.0 → DOI Zenodo, repo público |
| Post-defensa semana 1 | D+7 | PR #3 (bandlist S2) — el más chico, primer contacto |
| Post-defensa mes 1 | D+30 | PR #1 (QA60 fix) si #3 fue bien recibido |
| Post-defensa mes 2–3 | D+60–90 | Issue + discusión sobre multi-índice (PR #2) |

**Regla de oro:** nada de esto bloquea la defensa. El repo y los PRs son **upside**, no requisitos.

---

## Riesgos y mitigación

| Riesgo | Mitigación |
|---|---|
| Subir secrets (GEE project ID, paths locales) | `.gitignore` agresivo, revisar `git diff` antes de cada push, `git-secrets` pre-commit |
| Datos de terceros no redistribuibles (SHN, imágenes) | nunca commitear `data/raw/` ni `data/external/`; documentar dónde bajarlos |
| CoastSat hace breaking change y rompe el wrapper | pinnear versión exacta en `requirements.txt`; CI semanal contra `main` de CoastSat para detectar |
| PR upstream rechazado | mantenerlo como branch en el fork propio; documentar el fork en el README como "alternativa con multi-índice" |
| El director (Paula) prefiere repo privado | mantener privado hasta defensa, abrir el día D |

---

## Decisión inmediata

Antes de seguir codeando, confirmar con la directora:
1. ¿Repo público OK al momento de defender?
2. ¿Apache-2.0 OK como licencia?
3. ¿Citar CoastSat + Zenodo en la tesis (§Implementación o §Anexo) está alineado con los requisitos formales de UNICEN?

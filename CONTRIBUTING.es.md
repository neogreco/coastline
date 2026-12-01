# Cómo contribuir a coastline

*[Read in English](CONTRIBUTING.md)*

¡Gracias por tu interés! Son bienvenidos reportes de errores, nuevas áreas de estudio, sensores, índices, tests y documentación. Los issues y pull requests se pueden escribir en español o en inglés.

## Formas de contribuir

- **Reportar un error o proponer una idea**: abrí un [issue](https://github.com/neogreco/coastline/issues/new/choose) con alguna de las plantillas.
- **Hacer una pregunta**: abrí un issue con la etiqueta *question*.
- **Aportar código o documentación**: seguí el flujo de abajo.

Para cambios grandes (una etapa nueva, un sensor nuevo, un cambio de API), abrí primero un issue para acordar el enfoque antes de invertir tiempo.

## Flujo de trabajo

1. Hacé un **fork** del repositorio y cloná tu fork:
   ```bash
   git clone --recurse-submodules https://github.com/<tu-usuario>/coastline.git
   ```
2. Creá una rama desde `main` con un nombre descriptivo: `feature/<tema>` o `fix/<tema>`.
3. Prepará el entorno (Python 3.12, ver [docs/install.md](docs/install.md)):
   ```bash
   python -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   ```
4. Hacé tu cambio, con tests cuando tenga sentido.
5. Corré la suite: `pytest`
6. Abrí un **pull request** contra `main` y completá la plantilla. La integración continua corre los tests automáticamente.
7. El mantenedor lo revisa; una vez aprobado, se mergea.

`main` está protegida: todo cambio, incluidos los del mantenedor, entra por pull request.

## Convenciones

- **Código en inglés**: nombres de módulos, funciones, variables y parámetros, docstrings y comentarios.
- Un cambio lógico por pull request, chico y enfocado.
- Mensajes de commit con el formato `tipo: descripción corta` (`feat:`, `fix:`, `docs:`, `test:`, `refactor:`).
- Todo comportamiento nuevo debería venir con un test en `tests/`.
- No commitear imágenes crudas, credenciales ni IDs de proyecto de Earth Engine. Usar la variable de entorno `GEE_PROJECT`.
- No commitear salidas generadas, salvo las publicadas a propósito en `data/full/`.

## Cómo volverse colaborador

Cualquiera puede contribuir con forks y pull requests, sin permisos especiales. Después de tu primer pull request mergeado, el mantenedor te va a invitar a ser **colaborador** del repositorio. Como colaborador podés crear ramas directamente en este repositorio y ayudar a revisar y clasificar issues. Los cambios a `main` siguen entrando por pull request.

## Código de conducta

Al participar aceptás seguir el [Código de Conducta](CODE_OF_CONDUCT.md).

## Licencia

Al contribuir, aceptás que tus aportes se publiquen bajo la [licencia MIT](LICENSE).

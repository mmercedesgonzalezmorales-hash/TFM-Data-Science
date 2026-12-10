# Cómo contribuir

## Entorno

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.lock
pip install --no-deps -e .
zt-preparar            # Gold desde la instantánea versionada (lo necesitan algunos tests)
```

## Flujo de trabajo de ramas

- `main` es la rama estable: lo que hay en `main` es lo que se entrega y se publica. No se hace push directo a `main`.
- Cada cambio va en una rama corta creada desde `main`, con prefijo según el tipo:
  `feature/<tema>`, `fix/<tema>`, `datos/<tema>` (nueva instantánea), `modelo/<tema>` (nuevos candidatos), `docs/<tema>`.
  La rama `mlops` reúne la puesta a punto MLOps del proyecto.
- Se abre un pull request contra `main`. **Solo se fusiona si CI está en verde** (quality gate, smoke test de
  entrenamiento, reproducción, Docker y despliegue) y otra persona lo ha revisado.
- Fusión con *squash* y mensaje descriptivo; la rama se borra después.
- Las versiones se publican creando una release en GitHub sobre `main` (*Releases → Draft a new release*, etiqueta
  semántica `v1.0.1`). Al publicarla se ejecuta `publicacion.yml` (wheel en PyPI e imagen en Docker Hub). Antes, sube la versión en `pyproject.toml` y en
  `src/zonas_tensionadas/__init__.py` (un test comprueba que coinciden); la etiqueta lleva ese mismo número.

## Antes de abrir un pull request

Ejecuta en local los mismos controles que CI:

```bash
ruff check . && ruff format --check .
git ls-files -z | xargs -0 detect-secrets-hook --baseline .secrets.baseline
pip-audit -r requirements-dev.lock
pytest --cov                       # cobertura mínima 85 %
zt-entrenar --smoke --candidatos B0,M1 --registro /tmp/registro-smoke
```

Si un hallazgo de `detect-secrets` es un falso positivo (por ejemplo, una huella SHA-256), actualiza la línea base con
`detect-secrets scan --baseline .secrets.baseline` y revísala con `detect-secrets audit .secrets.baseline`.

## Dependencias

Las versiones están fijadas en `pyproject.toml` (directas) y en `requirements.lock` / `requirements-dev.lock` (todas,
incluidas las transitivas). Para cambiar una: edítala en `pyproject.toml`, regenera los `.lock` en un entorno limpio
con Python 3.12 (`pip install .` / `pip install .[dev]` y `pip freeze`), y comprueba que `pip-audit` sigue limpio y que
el job de reproducción de CI da las mismas cifras.

## Datos nuevos

1. Descarga la nueva versión: `zt-preparar --fuente descarga`.
2. Comprime el CSV en `data/snapshots/incasol_fianzas_municipi_<fecha>.csv.gz` (`gzip -9n`), añade su entrada a
   `data/snapshots/catalogo.json` (huellas del CSV y del `.gz`, filas, columnas) y cambia `vigente`.
3. Regenera resultados y revisa los cambios de cifras en el pull request.

## Modelos nuevos

1. Añade el candidato en `src/zonas_tensionadas/modelado.py` (clase con `fit` y `predict`) y en
   `entrenamiento.CANDIDATOS`.
2. `zt-entrenar --candidatos <código>` lo registra como versión nueva y lo marca como `challenger` si es el mejor de la
   ronda.
3. `zt-promocionar --simular` y, si procede, `zt-promocionar`. Las reglas están en `docs/registro_y_promocion.md`.
4. Versiona la carpeta nueva de `models/registry/` en el pull request.

## Estilo

Código y documentación en español. Formato y lint con `ruff` (configuración en `pyproject.toml`, línea de 120).
Los logs se escriben con `zonas_tensionadas.logs.get_logger` y un campo `evento`, nunca con `print`.

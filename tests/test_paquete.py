"""Tests del empaquetado: metadatos, puntos de entrada y notebook ejecutado."""

from __future__ import annotations

import tomllib
from importlib import import_module

import nbformat
import pytest

import zonas_tensionadas
from zonas_tensionadas.rutas import RAIZ

PYPROJECT = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))


def test_nombre_y_version_documentados():
    proyecto = PYPROJECT["project"]
    assert proyecto["name"] == "tfm-zonas-tensionadas"
    assert proyecto["version"] == zonas_tensionadas.__version__


def test_dependencias_fijadas():
    for dep in PYPROJECT["project"]["dependencies"] + PYPROJECT["project"]["optional-dependencies"]["dev"]:
        assert "==" in dep, f"dependencia sin versión fijada: {dep}"


@pytest.mark.parametrize("comando", sorted(PYPROJECT["project"]["scripts"]))
def test_puntos_de_entrada_importables(comando):
    modulo, funcion = PYPROJECT["project"]["scripts"][comando].split(":")
    assert callable(getattr(import_module(modulo), funcion))


def test_cli_ayuda(capsys):
    from zonas_tensionadas import evaluacion, frontal

    for f in (evaluacion.cli, frontal.cli):
        with pytest.raises(SystemExit) as e:
            f(["--help"])
        assert e.value.code == 0
    assert "usage" in capsys.readouterr().out


@pytest.mark.parametrize("nombre", ["01_eda.ipynb", "02_preparacion_datos.ipynb"])
def test_notebook_ejecutado_sin_errores(nombre):
    nb = nbformat.read(RAIZ / "notebooks" / nombre, as_version=4)
    codigo = [c for c in nb.cells if c.cell_type == "code"]
    assert codigo and all(c.get("execution_count") for c in codigo)
    assert not any(o.get("output_type") == "error" for c in codigo for o in c.get("outputs", []))

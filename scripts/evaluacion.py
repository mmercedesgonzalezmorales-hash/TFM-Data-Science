"""Entrega 03 · previsión congelada, efecto, placebos y salida por municipio (equivale a zt-evaluar).

La lógica vive en el paquete (src/zonas_tensionadas/evaluacion.py); este script solo la ejecuta.
Uso, desde la raíz del repositorio y con el paquete instalado (pip install -e .):
    python scripts/evaluacion.py --help
"""

from zonas_tensionadas.evaluacion import cli

if __name__ == "__main__":
    cli()

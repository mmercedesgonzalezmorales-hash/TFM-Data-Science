"""Entrega 04 · datos del prototipo del frontal (equivale a zt-frontal).

La lógica vive en el paquete (src/zonas_tensionadas/frontal.py); este script solo la ejecuta.
Uso, desde la raíz del repositorio y con el paquete instalado (pip install -e .):
    python scripts/frontal_mockup.py --help
"""

from zonas_tensionadas.frontal import cli

if __name__ == "__main__":
    cli()

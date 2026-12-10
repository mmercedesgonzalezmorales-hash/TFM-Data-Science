"""Entrega 02 · pipeline Bronze -> Silver -> Gold (equivale a zt-preparar).

La lógica vive en el paquete (src/zonas_tensionadas/datos.py); este script solo la ejecuta.
Uso, desde la raíz del repositorio y con el paquete instalado (pip install -e .):
    python scripts/preparacion_datos.py --help
"""

from zonas_tensionadas.datos import cli

if __name__ == "__main__":
    cli()

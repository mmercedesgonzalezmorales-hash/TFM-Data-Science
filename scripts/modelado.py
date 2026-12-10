"""Entrega 03 · backtests y elección del modelo (equivale a zt-backtest).

La lógica vive en el paquete (src/zonas_tensionadas/modelado.py); este script solo la ejecuta.
Uso, desde la raíz del repositorio y con el paquete instalado (pip install -e .):
    python scripts/modelado.py --help
"""

from zonas_tensionadas.modelado import cli

if __name__ == "__main__":
    cli()

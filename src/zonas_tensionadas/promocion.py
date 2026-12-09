"""Promoción del modelo: challenger contra champion.

Criterio (automático y reproducible; se lanza a mano con ``zt-promocionar``):
  - Si todavía no hay champion, el challenger pasa a champion (primera puesta en producción).
  - Si hay champion, se comparan sus métricas principales (error medio del grupo en los backtests, %).
    El challenger se promociona solo si mejora al champion en al menos ``MEJORA_MINIMA`` puntos.
    Es el mismo umbral que usa la elección de modelo de la Entrega 03: diferencias menores se consideran
    empate y se prefiere lo que ya está en producción.
Cada decisión, promocione o no, se anota en ``models/registry/contrafactual/promociones.jsonl``.

Uso:
    zt-promocionar              # compara y decide
    zt-promocionar --simular    # solo informa de lo que haría
"""

from __future__ import annotations

import argparse
from pathlib import Path

from zonas_tensionadas import logs, registro

log = logs.get_logger("promocion")

MEJORA_MINIMA = 0.25  # puntos porcentuales de error medio del grupo


def decidir(m_challenger: float, m_champion: float | None, mejora_minima: float = MEJORA_MINIMA) -> bool:
    """True si el challenger debe pasar a champion."""
    if m_champion is None:
        return True
    return (m_champion - m_challenger) >= mejora_minima


def promocionar(raiz: Path | None = None, simular: bool = False) -> dict:
    """Compara challenger y champion y, si procede, mueve el alias champion. Devuelve la decisión."""
    indice = registro.leer_indice(raiz)
    alias = indice["alias"]
    if "challenger" not in alias:
        raise RuntimeError("No hay challenger: entrena candidatos primero (zt-entrenar)")
    challenger = alias["challenger"]
    champion = alias.get("champion")
    m_ch = registro.metrica(challenger, raiz)
    m_cp = registro.metrica(champion, raiz) if champion else None
    if champion == challenger:
        promociona, motivo = False, "el challenger ya es el champion"
    else:
        promociona = decidir(m_ch, m_cp)
        if m_cp is None:
            motivo = "no había champion: primera puesta en producción"
        elif promociona:
            motivo = f"mejora el error en {m_cp - m_ch:.2f} puntos (mínimo {MEJORA_MINIMA})"
        else:
            motivo = f"no mejora lo suficiente: {m_cp - m_ch:+.2f} puntos (mínimo {MEJORA_MINIMA})"
    decision = {
        "challenger": challenger,
        "metrica_challenger": m_ch,
        "champion_anterior": champion,
        "metrica_champion": m_cp,
        "promociona": promociona,
        "motivo": motivo,
        "mejora_minima": MEJORA_MINIMA,
        "simulacion": simular,
    }
    if not simular:
        if promociona:
            registro.asignar_alias("champion", challenger, motivo, raiz)
        registro.anotar_promocion(decision, raiz)
    log.info("decisión de promoción", extra={"evento": "promocion", **decision})
    return decision


def cli(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(
        prog="zt-promocionar", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--registro", type=Path, default=None, help="carpeta del registro (por defecto models/registry)")
    ap.add_argument("--simular", action="store_true", help="no mueve alias: solo informa")
    args = ap.parse_args(argv)
    logs.configurar()
    promocionar(args.registro, args.simular)


if __name__ == "__main__":
    cli()

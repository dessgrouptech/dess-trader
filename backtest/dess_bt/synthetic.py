"""Gerador de dados SINTETICOS - uso exclusivo em testes de software do motor.

ATENCAO: resultados obtidos com estes dados NAO dizem nada sobre o mercado real e nunca
devem ser apresentados como desempenho da estrategia.
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta
from typing import List

from .data import Bar


def random_walk_days(n_days: int, seed: int = 1, start: datetime = datetime(2030, 1, 2),
                     first_hhmm: int = 900, last_hhmm: int = 1759, tick: float = 5.0,
                     preco: float = 130000.0, drifts=(-1.0, 0.0, 0.0, 1.0)) -> List[Bar]:
    """drifts=(0.0,) gera passeio aleatorio SEM deriva (martingale): nenhuma regra causal
    pode ter expectativa bruta positiva nele - serve para detectar vazamento de futuro."""
    rng = random.Random(seed)
    bars: List[Bar] = []
    day = start
    made = 0
    while made < n_days:
        if day.weekday() < 5:
            drift = rng.choice(drifts) * 0.15                  # regimes: baixa / lateral / alta
            vol = rng.choice([1.0, 1.0, 1.5, 3.0])
            t = day.replace(hour=first_hhmm // 100, minute=first_hhmm % 100)
            end = day.replace(hour=last_hhmm // 100, minute=last_hhmm % 100)
            while t <= end:
                o = preco
                path = [o]
                for _ in range(4):
                    step = rng.gauss(drift, vol) * 6
                    path.append(path[-1] + round(step / tick) * tick)
                c = path[-1]
                h, l = max(path), min(path)
                bars.append(Bar(t, o, h, l, c, float(rng.randint(50, 500))))
                preco = c
                t += timedelta(minutes=1)
            made += 1
        day += timedelta(days=1)
    return bars

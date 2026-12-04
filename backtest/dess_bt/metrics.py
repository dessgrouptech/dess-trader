"""Metricas de desempenho com incerteza estatistica.

- Taxa de acerto com intervalo de Wilson 95%.
- Expectativa com IC 95% por bootstrap EM BLOCOS DE DIAS (preserva correlacao intradiaria).
- Drawdown maximo sobre a curva de resultado fechado (R$).
- Concentracao: participacao do melhor dia no lucro total.
- Quebras por regime, direcao, hora, mes e motivo de saida.
"""
from __future__ import annotations

import math
import random
from collections import defaultdict
from typing import Dict, Iterable, List, Sequence


def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    ph = k / n
    den = 1 + z * z / n
    centro = (ph + z * z / (2 * n)) / den
    meia = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / den
    return (max(0.0, centro - meia), min(1.0, centro + meia))


def max_drawdown(values: Sequence[float]) -> float:
    eq = peak = 0.0
    dd = 0.0
    for v in values:
        eq += v
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
    return dd


def max_consec_losses(values: Sequence[float]) -> int:
    best = cur = 0
    for v in values:
        cur = cur + 1 if v < 0 else 0
        best = max(best, cur)
    return best


def bootstrap_by_day(day_groups: List[List[float]], iters: int = 2000, seed: int = 7) -> tuple[float, float]:
    """IC 95% da expectativa por operacao, reamostrando DIAS inteiros."""
    if not day_groups:
        return (0.0, 0.0)
    rng = random.Random(seed)
    m = len(day_groups)
    stats = []
    for _ in range(iters):
        tot = cnt = 0
        for _ in range(m):
            g = day_groups[rng.randrange(m)]
            tot += sum(g)
            cnt += len(g)
        if cnt:
            stats.append(tot / cnt)
    stats.sort()
    if not stats:
        return (0.0, 0.0)
    return (stats[int(0.025 * len(stats))], stats[int(0.975 * len(stats)) - 1])


def _pct(xs: List[float], q: float) -> float:
    if not xs:
        return 0.0
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * (len(xs) - 1) + 0.5))]


def summarize(trades: Iterable, days_total: int | None = None) -> Dict:
    t = list(trades)
    n = len(t)
    net = [x.net_brl for x in t]
    wins = [x for x in t if x.net_brl > 0]
    losses = [x for x in t if x.net_brl <= 0]
    gp = sum(x.net_brl for x in wins)
    gl = -sum(x.net_brl for x in losses)
    by_day: Dict = defaultdict(list)
    for x in t:
        by_day[x.entry_dt.date()].append(x.net_brl)
    day_net = {d: sum(v) for d, v in by_day.items()}
    total = sum(net)
    lo, hi = wilson(len(wins), n)
    e_lo, e_hi = bootstrap_by_day(list(by_day.values()))
    avg_w = gp / len(wins) if wins else 0.0
    avg_l = gl / len(losses) if losses else 0.0
    be = avg_l / (avg_w + avg_l) if (avg_w + avg_l) > 0 else float("nan")
    return {
        "operacoes": n,
        "dias_com_operacao": len(by_day),
        "dias_total": days_total if days_total is not None else len(by_day),
        "ops_por_dia_operado": n / len(by_day) if by_day else 0.0,
        "taxa_acerto": len(wins) / n if n else 0.0,
        "taxa_acerto_ic95": (lo, hi),
        "acerto_equilibrio": be,
        "lucro_liquido_brl": total,
        "expectativa_brl": total / n if n else 0.0,
        "expectativa_ic95_brl": (e_lo, e_hi),
        "profit_factor": gp / gl if gl > 0 else float("inf") if gp > 0 else 0.0,
        "ganho_medio_brl": avg_w,
        "perda_media_brl": avg_l,
        "payoff": avg_w / avg_l if avg_l > 0 else float("inf"),
        "drawdown_max_brl": max_drawdown(net),
        "perdas_seguidas_max": max_consec_losses(net),
        "dias_positivos_pct": (sum(1 for v in day_net.values() if v > 0) / len(day_net)) if day_net else 0.0,
        "melhor_dia_brl": max(day_net.values()) if day_net else 0.0,
        "pior_dia_brl": min(day_net.values()) if day_net else 0.0,
        "concentracao_melhor_dia": (max(day_net.values()) / total) if total > 0 else float("nan"),
        "lucro_sem_melhor_dia_brl": total - (max(day_net.values()) if day_net else 0.0),
        "mfe_mediana_vencedoras": _pct([x.mfe for x in wins], 0.5),
        "mae_mediana_vencedoras": _pct([x.mae for x in wins], 0.5),
        "mae_p90_vencedoras": _pct([x.mae for x in wins], 0.9),
        "mfe_mediana_perdedoras": _pct([x.mfe for x in losses], 0.5),
    }


def breakdown(trades: Iterable, key) -> Dict[str, Dict]:
    groups: Dict = defaultdict(list)
    for x in trades:
        groups[key(x)].append(x)
    out = {}
    for k in sorted(groups, key=str):
        g = groups[k]
        w = sum(1 for x in g if x.net_brl > 0)
        gp = sum(x.net_brl for x in g if x.net_brl > 0)
        gl = -sum(x.net_brl for x in g if x.net_brl <= 0)
        out[str(k)] = {"n": len(g), "acerto": w / len(g), "liquido": sum(x.net_brl for x in g),
                       "pf": gp / gl if gl > 0 else float("inf")}
    return out


def fmt_summary(s: Dict) -> str:
    def f(v):
        if isinstance(v, tuple):
            return "[" + ", ".join(f(x) for x in v) + "]"
        if isinstance(v, float):
            return f"{v:.4f}" if abs(v) < 10 else f"{v:,.2f}"
        return str(v)
    return "\n".join(f"| {k} | {f(v)} |" for k, v in s.items())


def fmt_breakdown(title: str, b: Dict[str, Dict]) -> str:
    lines = [f"\n**{title}**\n", "| grupo | n | acerto | liquido R$ | PF |", "|---|---|---|---|---|"]
    for k, v in b.items():
        pf = "inf" if v["pf"] == float("inf") else f"{v['pf']:.2f}"
        lines.append(f"| {k} | {v['n']} | {v['acerto']:.1%} | {v['liquido']:.2f} | {pf} |")
    return "\n".join(lines)

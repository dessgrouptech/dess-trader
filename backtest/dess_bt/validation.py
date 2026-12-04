"""Validacao: separacao cronologica, walk-forward, sensibilidade e estresse de execucao.

Regras anti-sobreajuste aplicadas aqui:
- dados fora da amostra (OOS) sao definidos UMA vez, cronologicamente, e nunca entram na
  selecao de parametros;
- no walk-forward, cada janela de teste usa parametros escolhidos apenas com a janela de
  treino imediatamente anterior; as barras de treino servem so de aquecimento dos
  indicadores, e somente operacoes com ENTRADA nos dias de teste sao contabilizadas;
- a grade e pequena (27 combinacoes) e definida a priori;
- o objetivo de selecao e conservador: media - 1 erro padrao, com numero minimo de operacoes.
"""
from __future__ import annotations

import itertools
import math
from dataclasses import replace
from typing import Dict, List, Sequence

from .data import Bar
from .engine import Costs, run
from .strategy import Params

GRADE_PADRAO = {
    "stop_pts": [100.0, 150.0, 200.0],
    "alvo_pts": [75.0, 100.0, 150.0],
    "er_min": [0.25, 0.30, 0.40],
}


def days_of(bars: Sequence[Bar]) -> List:
    out, seen = [], set()
    for b in bars:
        if b.day not in seen:
            seen.add(b.day)
            out.append(b.day)
    return out


def slice_days(bars: Sequence[Bar], days: Sequence) -> List[Bar]:
    s = set(days)
    return [b for b in bars if b.day in s]


def split_chrono(bars: Sequence[Bar], frac_dev: float = 0.6):
    d = days_of(bars)
    k = int(len(d) * frac_dev)
    return slice_days(bars, d[:k]), slice_days(bars, d[k:]), d[:k], d[k:]


def objective(trades, min_trades: int = 30) -> float:
    n = len(trades)
    if n < min_trades:
        return -math.inf
    xs = [t.net_brl for t in trades]
    m = sum(xs) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1)) if n > 1 else 0.0
    return m - sd / math.sqrt(n)


def grid_params(base: Params, grade: Dict = GRADE_PADRAO) -> List[Params]:
    keys = list(grade)
    return [replace(base, **dict(zip(keys, combo))) for combo in itertools.product(*(grade[k] for k in keys))]


def walk_forward(bars: Sequence[Bar], base: Params, costs: Costs = Costs(), train_days: int = 60,
                 test_days: int = 20, grade: Dict = GRADE_PADRAO, min_trades: int = 30,
                 mode: str = "pessimista"):
    d = days_of(bars)
    windows = []
    oos_trades = []
    k = 0
    while k + train_days + test_days <= len(d):
        tr, te = d[k:k + train_days], d[k + train_days:k + train_days + test_days]
        assert max(tr) < min(te), "janela de teste deve ser posterior ao treino"
        tr_bars = slice_days(bars, tr)
        best, best_score = None, -math.inf
        for prm in grid_params(base, grade):
            sc = objective(run(tr_bars, prm, costs, mode).trades, min_trades)
            if sc > best_score:
                best, best_score = prm, sc
        if best is None:                     # nenhum candidato com amostra minima: nao opera
            windows.append({"treino": (tr[0], tr[-1]), "teste": (te[0], te[-1]), "params": None,
                            "score_treino": None, "ops_teste": 0})
            k += test_days
            continue
        te_set = set(te)
        res = run(slice_days(bars, list(tr) + list(te)), best, costs, mode)
        t_oos = [t for t in res.trades if t.entry_dt.date() in te_set]
        oos_trades.extend(t_oos)
        windows.append({"treino": (tr[0], tr[-1]), "teste": (te[0], te[-1]),
                        "params": {g: getattr(best, g) for g in grade}, "score_treino": best_score,
                        "ops_teste": len(t_oos), "liquido_teste": sum(t.net_brl for t in t_oos)})
        k += test_days
    return windows, oos_trades


SENSIBILIDADE = {
    "ema_rapida": [7, 9, 11], "ema_lenta": [17, 21, 25], "er_min": [0.24, 0.30, 0.36],
    "atr_min_frac_alvo": [0.32, 0.40, 0.48], "atr_max_frac_stop": [0.64, 0.80, 0.96],
    "stop_pts": [120.0, 150.0, 180.0], "alvo_pts": [80.0, 100.0, 120.0],
}


def sensitivity(bars: Sequence[Bar], base: Params, costs: Costs = Costs(), mode: str = "pessimista"):
    """Perturbacao de +-20% um parametro por vez. Estrategia robusta = metricas estaveis."""
    rows = []
    for name, vals in SENSIBILIDADE.items():
        for v in vals:
            prm = replace(base, **{name: type(getattr(base, name))(v)})
            tr = run(bars, prm, costs, mode).trades
            n = len(tr)
            w = sum(1 for t in tr if t.net_brl > 0)
            gp = sum(t.net_brl for t in tr if t.net_brl > 0)
            gl = -sum(t.net_brl for t in tr if t.net_brl <= 0)
            rows.append({"param": name, "valor": v, "n": n, "acerto": w / n if n else 0.0,
                         "liquido": sum(t.net_brl for t in tr),
                         "pf": gp / gl if gl > 0 else float("inf")})
    return rows


ABLACOES = {
    "completo": {},
    "sem_vwap": {"filtro_vwap": False},
    "sem_eficiencia": {"filtro_er": False},
    "sem_inclinacao": {"filtro_incl": False},
    "sem_filtro_volatilidade": {"filtro_vol": False},
    "so_cruzamento_emas": {"filtro_vwap": False, "filtro_er": False, "filtro_incl": False, "filtro_vol": False},
}


def ablation(bars: Sequence[Bar], base: Params, costs: Costs = Costs(), mode: str = "pessimista"):
    """Remove um filtro por vez. Um filtro so se justifica se melhorar expectativa/robustez
    (e nao apenas a taxa de acerto). Rodar SOMENTE em dados de desenvolvimento."""
    out = {}
    for k, kw in ABLACOES.items():
        tr = run(bars, replace(base, **kw), costs, mode).trades
        n = len(tr)
        gp = sum(t.net_brl for t in tr if t.net_brl > 0)
        gl = -sum(t.net_brl for t in tr if t.net_brl <= 0)
        out[k] = {"n": n, "acerto": (sum(1 for t in tr if t.net_brl > 0) / n) if n else 0.0,
                  "liquido": sum(t.net_brl for t in tr), "expectativa": (sum(t.net_brl for t in tr) / n) if n else 0.0,
                  "pf": gp / gl if gl > 0 else float("inf")}
    return out


def stress(bars: Sequence[Bar], prm: Params, costs: Costs = Costs(), mode: str = "pessimista"):
    cenarios = {
        "base": costs,
        "slippage_2_ticks": replace(costs, slip_ticks=2),
        "slippage_3_ticks": replace(costs, slip_ticks=3),
        "taxas_x2": replace(costs, taxas_ida_volta_brl=costs.taxas_ida_volta_brl * 2),
        "slip2_taxas_x2": replace(costs, slip_ticks=2, taxas_ida_volta_brl=costs.taxas_ida_volta_brl * 2),
    }
    out = {}
    for k, c in cenarios.items():
        tr = run(bars, prm, c, mode).trades
        out[k] = {"n": len(tr), "liquido": sum(t.net_brl for t in tr),
                  "acerto": (sum(1 for t in tr if t.net_brl > 0) / len(tr)) if tr else 0.0}
    return out

"""Testes de corretude do motor (NAO sao testes de desempenho da estrategia)."""
from datetime import datetime

import pytest

from dess_bt import engine as E
from dess_bt.data import Bar, load_profit_csv, resample, renko_from_bars
from dess_bt.engine import Costs, run, _try_fill
from dess_bt.metrics import wilson, max_drawdown, max_consec_losses
from dess_bt.strategy import Params, Signal, SignalEngine, Snapshot, ALTA
from dess_bt.synthetic import random_walk_days
from dess_bt.validation import walk_forward, days_of


# ----------------------------------------------------------------------------- helpers
def mk(day, hhmm, o, h, l, c, v=100.0):
    return Bar(datetime(2030, 1, day, hhmm // 100, hhmm % 100), o, h, l, c, v)


class FakeSignals:
    """Substitui o SignalEngine: emite sinais nos horarios indicados (dia, hhmm) -> direcao."""
    plan = {}

    def __init__(self, p):
        self.p = p
        self.snap = Snapshot(0, 0, 50.0, 0, 0.5, 1.0, ALTA)

    def update(self, b):
        self.b = b
        return self.snap

    def signal(self, b):
        d = self.plan.get((b.dt.day, b.hhmm))
        if not d:
            return None
        trig = b.h + 5 if d > 0 else b.l - 5
        return Signal(d, trig, trig + d * 10, ALTA, self.snap)


@pytest.fixture
def fake(monkeypatch):
    monkeypatch.setattr(E, "SignalEngine", FakeSignals)
    FakeSignals.plan = {}
    return FakeSignals


P = Params(stop_pts=100, alvo_pts=50, hora_inicio=900, hora_fim_entradas=1600, hora_zerar=1645,
           pausa_pos_perda=0)
C0 = Costs(taxas_ida_volta_brl=0.0, slip_ticks=0)


# ----------------------------------------------------------------------------- dados
def test_loader_profit_format():
    txt = ("Ativo;Data;Hora;Abertura;Máximo;Mínimo;Fechamento;Volume;Quantidade\n"
           "WINZ30;02/01/2030;09:01:00;130.010,0;130.050,0;129.990,0;130.040,0;1.000.000,00;250\n"
           "WINZ30;02/01/2030;09:00:00;130.000,0;130.020,0;129.980,0;130.010,0;900.000,00;200\n"
           "WINZ30;02/01/2030;09:00:00;130.000,0;130.020,0;129.980,0;130.010,0;900.000,00;200\n"
           "WINZ30;02/01/2030;09:02:00;abc;1;1;1;1;1\n")
    bars, rep = load_profit_csv(txt)
    assert [b.hhmm for b in bars] == [900, 901]          # ordenado e deduplicado
    assert bars[0].o == 130000.0 and bars[1].c == 130040.0
    assert bars[0].vol == 200                              # usa Quantidade, nao Volume financeiro
    assert rep.duplicates == 1 and rep.rows_invalid == 1


def test_resample_two_minutes():
    b = [mk(2, 900, 10, 12, 9, 11, 1), mk(2, 901, 11, 15, 10, 14, 2), mk(2, 902, 14, 14, 13, 13, 3)]
    r = resample(b, 2)
    assert len(r) == 2
    assert (r[0].o, r[0].h, r[0].l, r[0].c, r[0].vol) == (10, 15, 9, 14, 3)
    assert r[1].hhmm == 902


def test_renko_bricks_exact_size():
    b = [mk(2, 900, 100, 100, 100, 100)] + [mk(2, 901 + k, 100, 200, 100, 100 + 30 * (k + 1)) for k in range(5)]
    bricks = renko_from_bars(b, 50)
    assert bricks and all(abs(x.c - x.o) == 50 for x in bricks)


# ----------------------------------------------------------------------------- indicadores
def test_indicators_ema_atr_vwap():
    p = Params(ema_rapida=1, ema_lenta=3, atr_n=2)
    s = SignalEngine(p)
    s.update(mk(2, 900, 10, 12, 8, 10, 1))
    s.update(mk(2, 901, 10, 14, 10, 14, 1))
    # EMA(3): alpha = 0.5 -> 10 + 0.5*(14-10) = 12
    assert s.ema_l == pytest.approx(12.0)
    # ATR Wilder n=2: seed 4; TR=max(14,10)-min(10,10)=4 -> 4
    assert s.atr == pytest.approx(4.0)
    assert s.vwap == pytest.approx(((30 / 3) + (38 / 3)) / 2)
    s.update(mk(3, 900, 20, 20, 20, 20, 5))               # novo dia reinicia VWAP
    assert s.vwap == pytest.approx(20.0)


def test_efficiency_ratio_recursive():
    s = SignalEngine(Params(er_n=3))
    for k in range(20):                                   # tendencia limpa -> ER = 1
        s.update(mk(2, 900 + k, 100 + 5 * k, 105 + 5 * k, 100 + 5 * k, 100 + 5 * k))
    assert s.er == pytest.approx(1.0)
    s2 = SignalEngine(Params(er_n=3))
    for k in range(40):                                   # serrilhado -> ER baixo
        c = 100 if k % 2 == 0 else 110
        s2.update(mk(2, 900 + k, c, c, c, c))
    assert s2.er < 0.6


def test_signal_engine_is_causal():
    bars = random_walk_days(6, seed=3)
    full = SignalEngine(Params())
    snaps_full = [(full.update(b), full.signal(b)) for b in bars]
    k = len(bars) // 2
    part = SignalEngine(Params())
    snaps_part = [(part.update(b), part.signal(b)) for b in bars[:k]]
    assert [s[0] for s in snaps_part] == [s[0] for s in snaps_full[:k]]
    assert [s[1] for s in snaps_part] == [s[1] for s in snaps_full[:k]]


def test_no_edge_on_driftless_random_walk():
    """Martingale: nenhuma regra causal tem expectativa bruta > 0. Detecta vazamento de futuro
    ou vies de preenchimento favoravel. Com slippage o resultado deve ser negativo."""
    import math
    from dess_bt.data import resample as rs
    bars = rs(random_walk_days(120, seed=99, drifts=(0.0,)), 2)
    p = Params(filtro_vol=False)                 # mais operacoes => teste mais forte
    t0 = run(bars, p, Costs(slip_ticks=0, taxas_ida_volta_brl=0)).trades
    pts = [t.pts for t in t0]
    n = len(pts)
    m = sum(pts) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in pts) / (n - 1))
    assert n > 200
    assert m / (sd / math.sqrt(n)) < 2.5, "expectativa positiva em ruido puro: suspeita de look-ahead"
    t1 = run(bars, p, Costs(slip_ticks=1, taxas_ida_volta_brl=0)).trades
    assert sum(t.pts for t in t1) / len(t1) < m


def test_engine_no_lookahead_across_days():
    """Operacoes dos primeiros N dias nao mudam quando dias futuros sao acrescentados."""
    bars = random_walk_days(10, seed=11)
    d = days_of(bars)
    first = [b for b in bars if b.day in set(d[:5])]
    t1 = run(first, Params()).trades
    t2 = [t for t in run(bars, Params()).trades if t.entry_dt.date() in set(d[:5])]
    assert [(t.entry_dt, t.exit_px) for t in t1] == [(t.entry_dt, t.exit_px) for t in t2]


# ----------------------------------------------------------------------------- preenchimento
def _sig(d, trig, lim):
    return Signal(d, trig, lim, ALTA, None)


def test_fill_stop_limit_cases():
    s = _sig(1, 100, 110)
    assert _try_fill(s, mk(2, 900, 95, 99, 90, 98), 5) is None            # nao atinge
    assert _try_fill(s, mk(2, 900, 95, 101, 90, 98), 5) == 105            # gatilho + slip
    assert _try_fill(s, mk(2, 900, 95, 101, 90, 98), 20) == 110           # teto no limite
    assert _try_fill(s, mk(2, 900, 105, 120, 104, 110), 5) == 110          # gap dentro do limite
    assert _try_fill(s, mk(2, 900, 120, 125, 115, 120), 5) is None        # gap alem do limite, nao volta
    assert _try_fill(s, mk(2, 900, 120, 125, 108, 120), 5) == 110          # volta ao limite
    v = _sig(-1, 100, 90)
    assert _try_fill(v, mk(2, 900, 105, 110, 99, 100), 5) == 95


# ----------------------------------------------------------------------------- saidas
def _day(rows, day=2):
    return [mk(day, h, *r) for h, r in rows]


def test_stop_and_target_same_bar_counts_stop(fake):
    fake.plan = {(2, 1000): 1}
    bars = _day([(1000, (1000, 1010, 995, 1005)),     # sinal: gatilho 1015
                 (1001, (1010, 1020, 1010, 1015)),     # entra 1015 (stop 915, alvo 1065)
                 (1002, (1015, 1100, 900, 1000)),      # toca os dois -> STOP
                 (1700, (1000, 1000, 1000, 1000))])
    t = run(bars, P, C0).trades
    assert len(t) == 1 and t[0].reason == "STOP" and t[0].pts == -100


def test_target_requires_trade_through(fake):
    fake.plan = {(2, 1000): 1}
    bars = _day([(1000, (1000, 1010, 995, 1005)),
                 (1001, (1010, 1020, 1010, 1015)),
                 (1002, (1015, 1065, 1000, 1060)),     # so toca o alvo: nao executa
                 (1003, (1060, 1070, 1050, 1068)),     # negocia alem: executa no alvo
                 (1700, (1000, 1000, 1000, 1000))])
    t = run(bars, P, C0).trades
    assert t[0].reason == "ALVO" and t[0].exit_px == 1065 and t[0].pts == 50


def test_gap_through_stop_fills_at_open(fake):
    fake.plan = {(2, 1000): 1}
    bars = _day([(1000, (1000, 1010, 995, 1005)),
                 (1001, (1010, 1020, 1010, 1015)),
                 (1002, (880, 890, 870, 880)),
                 (1700, (1000, 1000, 1000, 1000))])
    t = run(bars, P, Costs(taxas_ida_volta_brl=0, slip_ticks=1)).trades
    # entrada 1015+5=1020 (limite 1025), stop 920, gap abre 880 -> 875
    assert t[0].reason == "STOP_GAP" and t[0].exit_px == 875


def test_entry_bar_pessimistic_vs_parity(fake):
    fake.plan = {(2, 1000): 1}
    bars = _day([(1000, (1000, 1010, 995, 1005)),
                 (1001, (1000, 1020, 900, 1010)),      # entra 1015 e a minima atinge o stop 915
                 (1002, (1010, 1100, 1005, 1090)),
                 (1700, (1000, 1000, 1000, 1000))])
    pess = run(bars, P, C0, "pessimista").trades
    par = run(bars, P, C0, "paridade_ntsl").trades
    assert pess[0].reason == "STOP_BARRA_ENTRADA"
    assert par[0].reason == "ALVO"


def test_time_exit_and_no_overnight(fake):
    fake.plan = {(2, 1600): 1}
    bars = _day([(1600, (1000, 1010, 995, 1005)),
                 (1601, (1010, 1020, 1010, 1015)),     # entra 1015
                 (1645, (1015, 1030, 1010, 1020)),     # fecha >= hora_zerar -> zera na abertura seguinte
                 (1646, (1025, 1030, 1020, 1025))])
    bars += _day([(900, (1000, 1000, 1000, 1000))], day=3)
    t = run(bars, P, C0).trades
    assert len(t) == 1 and t[0].reason == "HORARIO" and t[0].exit_px == 1025


def test_last_bar_of_day_forces_exit(fake):
    fake.plan = {(2, 1000): 1}
    bars = _day([(1000, (1000, 1010, 995, 1005)), (1001, (1010, 1020, 1010, 1015)),
                 (1002, (1015, 1020, 1000, 1010))])
    bars += _day([(900, (2000, 2000, 2000, 2000))], day=3)
    t = run(bars, P, C0).trades
    assert t[0].reason == "FIM_DIA" and t[0].exit_dt.day == 2


def test_order_expires_after_one_bar(fake):
    fake.plan = {(2, 1000): 1}
    bars = _day([(1000, (1000, 1010, 995, 1005)),
                 (1001, (1005, 1010, 1000, 1005)),     # nao atinge 1015
                 (1002, (1005, 1100, 1000, 1090)),     # atingiria, mas a ordem expirou
                 (1700, (1000, 1000, 1000, 1000))])
    r = run(bars, P, C0)
    assert r.trades == [] and r.orders[0].filled is False


def test_costs_applied():
    p = Params()
    c = Costs(ponto_brl=0.2, taxas_ida_volta_brl=1.0, contratos=1)
    bars = random_walk_days(15, seed=5)
    for t in run(bars, p, c).trades:
        assert t.net_brl == pytest.approx(t.pts * 0.2 - 1.0)


# ----------------------------------------------------------------------------- risco
def test_max_consecutive_losses_stops_day(fake):
    P2 = Params(stop_pts=100, alvo_pts=50, hora_inicio=900, hora_fim_entradas=1600,
                hora_zerar=1645, max_perdas_seguidas=2, perda_max_dia_pts=10000, pausa_pos_perda=0)
    fake.plan = {(2, 1000): 1, (2, 1003): 1, (2, 1006): 1}
    loss = [(1000, (1000, 1010, 995, 1005)), (1001, (1010, 1020, 1010, 1015)), (1002, (1015, 1015, 900, 905))]
    rows = loss + [(h + 3, r) for h, r in loss] + [(h + 6, r) for h, r in loss] + [(1700, (1000,) * 4)]
    r = run(_day(rows), P2, C0)
    assert len(r.trades) == 2 and r.blocked.get("max_perdas_seguidas") == 1


def test_max_ops_per_day(fake):
    P2 = Params(stop_pts=100, alvo_pts=50, hora_inicio=900, hora_fim_entradas=1600,
                hora_zerar=1645, max_ops_dia=1, pausa_pos_perda=0)
    fake.plan = {(2, 1000): 1, (2, 1004): 1}
    win = [(1000, (1000, 1010, 995, 1005)), (1001, (1010, 1020, 1010, 1015)), (1002, (1015, 1080, 1010, 1075))]
    rows = win + [(h + 4, r) for h, r in win] + [(1700, (1000,) * 4)]
    r = run(_day(rows), P2, C0)
    assert len(r.trades) == 1 and r.blocked.get("max_ops_dia") == 1


def test_no_entries_outside_window(fake):
    fake.plan = {(2, 1630): 1}
    P2 = Params(stop_pts=100, alvo_pts=50, hora_inicio=900, hora_fim_entradas=1600, hora_zerar=1645)
    r = run(_day([(1630, (1000, 1010, 995, 1005)), (1631, (1010, 1020, 1010, 1015))]), P2, C0)
    assert r.trades == [] and r.blocked.get("fora_horario") == 1


# ----------------------------------------------------------------------------- metricas / validacao
def test_wilson_known_value():
    lo, hi = wilson(7, 10)
    assert lo == pytest.approx(0.3968, abs=1e-3) and hi == pytest.approx(0.8922, abs=1e-3)


def test_drawdown_and_streak():
    assert max_drawdown([10, -5, -10, 20, -30]) == 30
    assert max_consec_losses([1, -1, -1, 2, -1]) == 2


def test_walk_forward_is_chronological_and_disjoint():
    bars = random_walk_days(30, seed=2)
    wins, oos = walk_forward(bars, Params(), Costs(), train_days=10, test_days=5, min_trades=1,
                             grade={"stop_pts": [150.0], "alvo_pts": [100.0], "er_min": [0.3]})
    assert len(wins) == 4
    for w in wins:
        assert w["treino"][1] < w["teste"][0]
    test_days = set()
    for w in wins:
        d0, d1 = w["teste"]
        test_days |= {d for d in days_of(bars) if d0 <= d <= d1}
    assert all(t.entry_dt.date() in test_days for t in oos)

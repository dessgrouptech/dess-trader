"""Logica de SINAL da DESS_Scalp_Trend_v1_0_SIM (espelho do NTSL).

Separacao de responsabilidades (igual ao NTSL):
  - strategy.py  -> indicadores, regime e sinal (nao sabe nada de ordens ou risco)
  - engine.py    -> execucao simulada (preenchimento, stop/alvo, horario, custos)
  - risk         -> limites diarios (dentro de engine.RiskState)

Tudo e calculado no FECHAMENTO da barra i usando apenas barras <= i.
A ordem resultante vale somente para a barra i+1 (no NTSL, ordens pendentes expiram se
nao forem reenviadas no candle seguinte).

Indicadores calculados manualmente (recursivos), de forma identica ao NTSL, para nao
depender de assinaturas de funcoes nativas que ainda nao foram verificadas na compilacao.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, asdict
from typing import Optional

from .data import Bar

# Codigos de regime (os mesmos usados no NTSL e nos relatorios)
ALTA, BAIXA, LATERAL, VOL_ANORMAL, VOL_BAIXA, AQUECENDO = 1, -1, 0, 2, 3, 9
REGIME_NOME = {ALTA: "ALTA", BAIXA: "BAIXA", LATERAL: "LATERAL",
               VOL_ANORMAL: "VOL_ANORMAL", VOL_BAIXA: "VOL_BAIXA", AQUECENDO: "AQUECENDO"}


@dataclass
class Params:
    # ---- Parametros expostos ao usuario no NTSL (devem espelhar a OCO do Profit) ----
    stop_pts: float = 150.0
    alvo_pts: float = 100.0
    hora_inicio: int = 915         # HHMM: primeira barra (fechamento) que pode gerar sinal
    hora_fim_entradas: int = 1630  # HHMM: ultima barra que pode gerar sinal
    hora_zerar: int = 1645         # HHMM: zera posicao ao fechar a barra >= este horario
    max_ops_dia: int = 6
    max_perdas_seguidas: int = 2
    perda_max_dia_pts: float = 300.0
    # ---- Constantes internas (fixas no NTSL; variam aqui SOMENTE em testes de robustez) ----
    tick: float = 5.0
    ema_rapida: int = 9
    ema_lenta: int = 21
    atr_n: int = 14
    er_n: int = 10
    er_min: float = 0.30
    incl_n: int = 3                # inclinacao da EMA lenta: ema_lenta - ema_lenta[incl_n]
    atr_min_frac_alvo: float = 0.40
    atr_max_frac_stop: float = 0.80
    choque_mult: float = 3.0       # amplitude > choque_mult * ATR anterior => choque
    choque_barras: int = 5         # barras sem entradas apos choque
    pausa_pos_perda: int = 3       # barras sem entradas apos stop
    limite_ticks_entrada: int = 2  # stop-limit: limite = gatilho + N ticks
    aquecimento: int = 30          # barras minimas antes de qualquer sinal
    # ---- Chaves de ABLACAO (somente pesquisa; no NTSL todos os filtros estao ligados) ----
    filtro_vwap: bool = True
    filtro_er: bool = True
    filtro_incl: bool = True
    filtro_vol: bool = True

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Snapshot:
    ema_r: float
    ema_l: float
    atr: float
    vwap: float
    er: float
    incl: float
    regime: int


@dataclass
class Signal:
    direction: int            # +1 compra, -1 venda
    trigger: float            # preco de disparo do stop
    limit: float              # preco limite do stop-limit
    regime: int
    snap: Snapshot


class SignalEngine:
    """Calcula indicadores e sinal barra a barra. Estado minimo, sem acesso ao futuro."""

    def __init__(self, p: Params):
        self.p = p
        self.n = 0
        self.ema_r = self.ema_l = self.atr = 0.0
        self.prev_close: Optional[float] = None
        self.day = None
        self.cum_pv = self.cum_v = 0.0
        self.vwap = 0.0
        self.closes: deque = deque(maxlen=1)       # apenas o fechamento anterior
        self.er_d = self.er_a = 0.0
        self.ema_l_hist: deque = deque(maxlen=p.incl_n + 1)
        self.choque_rest = 0
        self.er = 0.0
        self.last_snap: Optional[Snapshot] = None

    # ------------------------------------------------------------------ indicadores
    def update(self, b: Bar) -> Snapshot:
        p = self.p
        self.n += 1
        atr_anterior = self.atr
        if self.n == 1:
            self.ema_r = self.ema_l = b.c
            self.atr = b.h - b.l
        else:
            ar, al = 2.0 / (p.ema_rapida + 1), 2.0 / (p.ema_lenta + 1)
            self.ema_r += ar * (b.c - self.ema_r)
            self.ema_l += al * (b.c - self.ema_l)
            tr = max(b.h, self.prev_close) - min(b.l, self.prev_close)
            self.atr += (tr - self.atr) / p.atr_n
        self.prev_close = b.c

        if b.day != self.day:                      # VWAP diaria
            self.day = b.day
            self.cum_pv = self.cum_v = 0.0
        w = b.vol if b.vol > 0 else 1.0
        self.cum_pv += (b.h + b.l + b.c) / 3.0 * w
        self.cum_v += w
        self.vwap = self.cum_pv / self.cum_v

        # Eficiencia direcional exponencial (variante recursiva do Efficiency Ratio de Kaufman):
        # |media exp. das variacoes| / media exp. das |variacoes|. 1 = movimento limpo, 0 = ruido.
        # Recursiva para que o NTSL nao precise de consultas posicionais nem de arrays.
        if self.n >= 2:
            dv = b.c - self.closes[-1]
            ae = 2.0 / (p.er_n + 1)
            self.er_d += ae * (dv - self.er_d)
            self.er_a += ae * (abs(dv) - self.er_a)
        self.closes.append(b.c)
        self.er = abs(self.er_d) / self.er_a if self.er_a > 0 else 0.0

        self.ema_l_hist.append(self.ema_l)
        incl = self.ema_l - self.ema_l_hist[0] if len(self.ema_l_hist) == self.ema_l_hist.maxlen else 0.0

        # choque: amplitude anormal em relacao ao ATR ANTERIOR (evita autoinclusao)
        if self.choque_rest > 0:
            self.choque_rest -= 1
        if self.n > p.aquecimento and atr_anterior > 0 and (b.h - b.l) > p.choque_mult * atr_anterior:
            self.choque_rest = p.choque_barras

        regime = self._regime(b, incl)
        self.last_snap = Snapshot(self.ema_r, self.ema_l, self.atr, self.vwap, self.er, incl, regime)
        return self.last_snap

    def _regime(self, b: Bar, incl: float) -> int:
        p = self.p
        if self.n < p.aquecimento:
            return AQUECENDO
        if p.filtro_vol:
            if self.choque_rest > 0 or self.atr > p.atr_max_frac_stop * p.stop_pts:
                return VOL_ANORMAL
            if self.atr < p.atr_min_frac_alvo * p.alvo_pts:
                return VOL_BAIXA
        er_ok = (self.er >= p.er_min) or not p.filtro_er
        up = self.ema_r > self.ema_l and ((b.c > self.vwap) or not p.filtro_vwap) and ((incl > 0) or not p.filtro_incl)
        dn = self.ema_r < self.ema_l and ((b.c < self.vwap) or not p.filtro_vwap) and ((incl < 0) or not p.filtro_incl)
        if up and er_ok:
            return ALTA
        if dn and er_ok:
            return BAIXA
        return LATERAL

    # ------------------------------------------------------------------ sinal
    def signal(self, b: Bar) -> Optional[Signal]:
        """Setup de pullback na tendencia, avaliado no fechamento da barra b.

        Compra: regime ALTA, a minima tocou a EMA rapida, o fechamento voltou acima dela e o
        candle e de alta. Gatilho = maxima + 1 tick (confirmacao de retomada na barra seguinte).
        Venda: espelho exato.
        """
        s = self.last_snap
        p = self.p
        if s is None:
            return None
        if s.regime == ALTA and b.l <= s.ema_r and b.c > s.ema_r and b.c > b.o:
            trig = b.h + p.tick
            return Signal(1, trig, trig + p.limite_ticks_entrada * p.tick, s.regime, s)
        if s.regime == BAIXA and b.h >= s.ema_r and b.c < s.ema_r and b.c < b.o:
            trig = b.l - p.tick
            return Signal(-1, trig, trig - p.limite_ticks_entrada * p.tick, s.regime, s)
        return None

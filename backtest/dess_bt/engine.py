"""Motor de execucao simulada barra a barra.

Premissas de preenchimento (conservadoras por padrao, todas documentadas):

Entrada (stop-limit, valida somente na barra seguinte ao sinal):
  - abertura alem do gatilho e dentro do limite -> preenche na abertura + slippage (teto = limite)
  - abertura alem do limite -> so preenche se o preco voltar ao limite (preenche no limite)
  - maxima/minima atinge o gatilho -> preenche no gatilho + slippage (teto = limite)
  - ordem nao executada expira (nunca se presume execucao)

Saidas (stop e alvo fixos em pontos a partir do preco REAL de entrada = OCO do Profit):
  - stop: stop a mercado -> preco do stop - slippage; gap alem do stop -> abertura - slippage
  - alvo: ordem limite; exige negociacao ALEM do alvo (alvo + 1 tick) para contar preenchimento
  - stop e alvo tocados na mesma barra -> assume STOP (pior caso)
  - modo "pessimista": OCO ativa desde a barra da entrada; se a minima (compra) da barra de
    entrada atingir o stop, conta STOP. O alvo na barra de entrada so conta se o FECHAMENTO
    ja estiver alem do alvo.
  - modo "paridade_ntsl": saidas so a partir da barra seguinte (como o backtest do Profit,
    onde as ordens de saida da estrategia so existem depois do fechamento da barra de entrada).
    Use para comparar operacao a operacao com o relatorio do Profit.

Horario: ao fechar uma barra com hora >= hora_zerar, ou na ultima barra do dia, zera a
mercado (abertura da barra seguinte do mesmo dia; se nao houver, fechamento da barra atual).
Nunca carrega posicao para o dia seguinte.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from .data import Bar
from .strategy import Params, Signal, SignalEngine, REGIME_NOME


@dataclass
class Costs:
    ponto_brl: float = 0.20          # WIN: R$ 0,20 por ponto por contrato
    taxas_ida_volta_brl: float = 1.00  # emolumentos+registro+corretagem por contrato (CONFIRMAR com a corretora)
    slip_ticks: int = 1              # slippage em ordens stop/mercado (por lado)
    contratos: int = 1


@dataclass
class Trade:
    entry_dt: object
    exit_dt: object
    direction: int
    entry_px: float
    exit_px: float
    reason: str
    regime: str
    entry_hhmm: int
    pts: float            # resultado em pontos JA com slippage (por contrato)
    net_brl: float        # resultado liquido em R$ (todos os contratos, apos taxas)
    mfe: float            # maxima excursao favoravel (pontos)
    mae: float            # maxima excursao adversa (pontos)
    bars: int
    atr_entrada: float
    er_entrada: float


@dataclass
class _Pos:
    direction: int
    entry_px: float
    entry_i: int
    entry_dt: object
    stop: float
    alvo: float
    regime: str
    hhmm: int
    atr: float
    er: float
    mfe: float = 0.0
    mae: float = 0.0


@dataclass
class OrderLog:
    dt: object
    direction: int
    trigger: float
    limit: float
    filled: bool = False
    reason_not_filled: str = ""


@dataclass
class Result:
    trades: List[Trade]
    orders: List[OrderLog]
    bars_total: int
    bars_in_session: int
    bars_in_position: int
    regime_bars: dict
    blocked: dict
    params: Params
    costs: Costs
    mode: str
    days: int


class RiskState:
    def __init__(self, p: Params):
        self.p = p
        self.reset()

    def reset(self):
        self.ops = 0
        self.consec = 0
        self.pnl_pts = 0.0
        self.pause_until = -1

    def block_reason(self, i: int) -> Optional[str]:
        p = self.p
        if self.ops >= p.max_ops_dia:
            return "max_ops_dia"
        if self.consec >= p.max_perdas_seguidas:
            return "max_perdas_seguidas"
        if self.pnl_pts <= -p.perda_max_dia_pts:
            return "perda_max_dia"
        if i < self.pause_until:
            return "pausa_pos_perda"
        return None

    def on_close(self, pts: float, i: int):
        self.pnl_pts += pts
        if pts < 0:
            self.consec += 1
            self.pause_until = i + 1 + self.p.pausa_pos_perda
        else:
            self.consec = 0


def run(bars: List[Bar], p: Params, costs: Costs = Costs(), mode: str = "pessimista") -> Result:
    if mode not in ("pessimista", "paridade_ntsl"):
        raise ValueError("mode invalido")
    sig = SignalEngine(p)
    risk = RiskState(p)
    slip = costs.slip_ticks * p.tick
    trades: List[Trade] = []
    orders: List[OrderLog] = []
    pos: Optional[_Pos] = None
    pending: Optional[Signal] = None
    pending_log: Optional[OrderLog] = None
    pending_day = None
    exit_at_open = False
    cur_day = None
    bars_session = bars_pos = 0
    regime_bars: dict = {}
    blocked: dict = {}

    def close(i: int, b: Bar, px: float, reason: str):
        nonlocal pos
        assert pos is not None
        pts = (px - pos.entry_px) * pos.direction
        net = pts * costs.ponto_brl * costs.contratos - costs.taxas_ida_volta_brl * costs.contratos
        trades.append(Trade(pos.entry_dt, b.dt, pos.direction, pos.entry_px, px, reason, pos.regime,
                            pos.hhmm, pts, net, pos.mfe, pos.mae, i - pos.entry_i + 1, pos.atr, pos.er))
        risk.on_close(pts, i)
        pos = None

    def excursions(b: Bar):
        d = pos.direction
        fav = (b.h - pos.entry_px) if d > 0 else (pos.entry_px - b.l)
        adv = (pos.entry_px - b.l) if d > 0 else (b.h - pos.entry_px)
        pos.mfe = max(pos.mfe, fav)
        pos.mae = max(pos.mae, adv)

    def check_exits(i: int, b: Bar) -> bool:
        """Saidas em barra posterior a entrada. Retorna True se fechou."""
        d = pos.direction
        excursions(b)
        if d > 0:
            if b.o <= pos.stop:
                close(i, b, b.o - slip, "STOP_GAP"); return True
            if b.l <= pos.stop:
                close(i, b, pos.stop - slip, "STOP"); return True
            if b.h >= pos.alvo + p.tick:
                close(i, b, pos.alvo, "ALVO"); return True
        else:
            if b.o >= pos.stop:
                close(i, b, b.o + slip, "STOP_GAP"); return True
            if b.h >= pos.stop:
                close(i, b, pos.stop + slip, "STOP"); return True
            if b.l <= pos.alvo - p.tick:
                close(i, b, pos.alvo, "ALVO"); return True
        return False

    for i, b in enumerate(bars):
        if b.day != cur_day:
            cur_day = b.day
            risk.reset()
            assert pos is None, "posicao carregada entre dias (bug)"
        nxt = bars[i + 1] if i + 1 < len(bars) else None

        # 0) zeragem por horario agendada no fechamento anterior
        if exit_at_open and pos is not None:
            excursions(Bar(b.dt, b.o, b.o, b.o, b.o, 0))
            close(i, b, b.o - slip * pos.direction, "HORARIO")
        exit_at_open = False

        # 1) saidas de posicao aberta em barra anterior
        if pos is not None and pos.entry_i < i:
            check_exits(i, b)

        # 2) ordem de entrada pendente (vale apenas para esta barra)
        if pending is not None and pos is None:
            fill = None
            if pending_day == b.day:
                fill = _try_fill(pending, b, slip)
            if fill is not None:
                s = pending.snap
                d = pending.direction
                pos = _Pos(d, fill, i, b.dt, fill - d * p.stop_pts, fill + d * p.alvo_pts,
                           REGIME_NOME[pending.regime], b.hhmm, s.atr, s.er)
                risk.ops += 1
                pending_log.filled = True
                if mode == "pessimista":
                    _entry_bar_exit(i, b, pos, p, slip, close)
            else:
                pending_log.reason_not_filled = "novo_dia" if pending_day != b.day else "nao_atingido"
        pending = None
        pending_log = None

        # 3) fechamento da barra: indicadores e estatisticas
        snap = sig.update(b)
        in_session = p.hora_inicio <= b.hhmm <= p.hora_zerar
        if in_session:
            bars_session += 1
            regime_bars[REGIME_NOME[snap.regime]] = regime_bars.get(REGIME_NOME[snap.regime], 0) + 1
        if pos is not None:
            bars_pos += 1

        # 4) zeragem por horario / fim do dia
        if pos is not None:
            last_of_day = nxt is None or nxt.day != b.day
            if b.hhmm >= p.hora_zerar or last_of_day:
                if last_of_day:
                    close(i, b, b.c - slip * pos.direction, "FIM_DIA")
                else:
                    exit_at_open = True

        # 5) novo sinal (somente sem posicao e sem zeragem pendente)
        if pos is None and not exit_at_open:
            s = sig.signal(b)
            if s is not None:
                reason = None
                if not (p.hora_inicio <= b.hhmm <= p.hora_fim_entradas) or b.hhmm >= p.hora_zerar:
                    reason = "fora_horario"
                else:
                    reason = risk.block_reason(i + 1)
                if reason:
                    blocked[reason] = blocked.get(reason, 0) + 1
                else:
                    pending, pending_day = s, b.day
                    pending_log = OrderLog(b.dt, s.direction, s.trigger, s.limit)
                    orders.append(pending_log)

    days = len({b.day for b in bars})
    return Result(trades, orders, len(bars), bars_session, bars_pos, regime_bars, blocked,
                  p, costs, mode, days)


def _try_fill(s: Signal, b: Bar, slip: float) -> Optional[float]:
    if s.direction > 0:
        if b.o >= s.trigger:
            if b.o <= s.limit:
                return min(b.o + slip, s.limit)
            return s.limit if b.l <= s.limit else None
        if b.h >= s.trigger:
            return min(s.trigger + slip, s.limit)
        return None
    if b.o <= s.trigger:
        if b.o >= s.limit:
            return max(b.o - slip, s.limit)
        return s.limit if b.h >= s.limit else None
    if b.l <= s.trigger:
        return max(s.trigger - slip, s.limit)
    return None


def _entry_bar_exit(i, b: Bar, pos: _Pos, p: Params, slip: float, close) -> None:
    """Modo pessimista: OCO ja ativa na barra da entrada, ordem dos eventos desconhecida."""
    d = pos.direction
    if d > 0:
        pos.mae = max(pos.mae, pos.entry_px - b.l)
        pos.mfe = max(pos.mfe, b.c - pos.entry_px)   # so o que e certo apos o preenchimento
        if b.l <= pos.stop:
            close(i, b, pos.stop - slip, "STOP_BARRA_ENTRADA")
        elif b.c >= pos.alvo + p.tick:
            close(i, b, pos.alvo, "ALVO_BARRA_ENTRADA")
    else:
        pos.mae = max(pos.mae, b.h - pos.entry_px)
        pos.mfe = max(pos.mfe, pos.entry_px - b.c)
        if b.h >= pos.stop:
            close(i, b, pos.stop + slip, "STOP_BARRA_ENTRADA")
        elif b.c <= pos.alvo - p.tick:
            close(i, b, pos.alvo, "ALVO_BARRA_ENTRADA")

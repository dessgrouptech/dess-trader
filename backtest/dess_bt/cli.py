"""Linha de comando.

Uso (a partir da pasta backtest/):
  python -m dess_bt.cli backtest  --csv dados/WIN_1min.csv --tf 2
  python -m dess_bt.cli validar   --csv dados/WIN_1min.csv --tf 2
  python -m dess_bt.cli paridade  --csv dados/WIN_2min.csv           (compara com o Profit)
  python -m dess_bt.cli auditar   --csv operacoes_versao_antiga.csv  (versoes antigas / benchmark)

Todos os relatorios sao gravados em ../reports/ com data/hora e a identificacao dos dados
usados, para rastreabilidade. Nenhum resultado e gerado sem dados de entrada.
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
from dataclasses import asdict
from datetime import datetime
from types import SimpleNamespace

from . import metrics as M
from .data import load_profit_file, parse_number, renko_from_bars, resample, _parse_dt, _norm
from .engine import Costs, run
from .strategy import Params
from .validation import split_chrono, walk_forward, sensitivity, stress, ablation

REPORTS = os.environ.get("DESS_REPORTS") or os.path.join(os.path.dirname(__file__), "..", "..", "reports")


def _load(args):
    bars, rep = load_profit_file(args.csv)
    if not bars:
        sys.exit("ERRO: nenhuma barra valida no arquivo.")
    if args.tf and args.tf > 1:
        bars = resample(bars, args.tf)
    if args.renko:
        bars = renko_from_bars(bars, args.renko)
    head = (f"Arquivo: {os.path.abspath(args.csv)}\n\nLinhas lidas: {rep.rows_read} | validas: {rep.rows_ok} | "
            f"invalidas: {rep.rows_invalid} | duplicadas: {rep.duplicates}\n\n"
            f"Periodo: {rep.first} a {rep.last} | dias: {rep.days} | barras apos agregacao: {len(bars)} | "
            f"representacao: {'Renko ' + str(args.renko) + ' pts (APROXIMADO)' if args.renko else str(args.tf or 1) + ' min'}\n")
    return bars, head


def _costs(args) -> Costs:
    return Costs(taxas_ida_volta_brl=args.taxas, slip_ticks=args.slip)


def _write(name: str, text: str) -> str:
    os.makedirs(REPORTS, exist_ok=True)
    path = os.path.abspath(os.path.join(REPORTS, f"{datetime.now():%Y%m%d_%H%M%S}_{name}.md"))
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


def _section(title, trades, days):
    s = M.summarize(trades, days)
    out = [f"\n## {title}\n", "| metrica | valor |", "|---|---|", M.fmt_summary(s)]
    out.append(M.fmt_breakdown("Por regime na entrada", M.breakdown(trades, lambda t: t.regime)))
    out.append(M.fmt_breakdown("Por direcao", M.breakdown(trades, lambda t: "COMPRA" if t.direction > 0 else "VENDA")))
    out.append(M.fmt_breakdown("Por hora de entrada", M.breakdown(trades, lambda t: f"{t.entry_hhmm // 100:02d}h")))
    out.append(M.fmt_breakdown("Por mes", M.breakdown(trades, lambda t: f"{t.entry_dt:%Y-%m}")))
    out.append(M.fmt_breakdown("Por motivo de saida", M.breakdown(trades, lambda t: t.reason)))
    return "\n".join(out)


def cmd_backtest(args):
    bars, head = _load(args)
    p = Params()
    res = run(bars, p, _costs(args), args.modo)
    txt = [f"# Backtest DESS_Scalp_Trend_v1_0_SIM ({args.modo})\n", head,
           f"\nParametros: `{p.to_dict()}`\n\nCustos: `{asdict(res.costs)}`\n",
           f"\nExposicao: {res.bars_in_position}/{res.bars_in_session} barras de sessao "
           f"({res.bars_in_position / max(1, res.bars_in_session):.1%})\n",
           f"\nBarras por regime (sessao): `{res.regime_bars}`\n\nSinais bloqueados: `{res.blocked}`\n",
           f"\nOrdens enviadas: {len(res.orders)} | executadas: {sum(o.filled for o in res.orders)}\n",
           _section("Resultado", res.trades, res.days)]
    path = _write("backtest", "\n".join(txt))
    print("\n".join(txt))
    print(f"\nRelatorio: {path}")


def cmd_validar(args):
    bars, head = _load(args)
    costs = _costs(args)
    p = Params()
    dev, oos, ddev, doos = split_chrono(bars, args.frac_dev)
    if len(ddev) < 40 or len(doos) < 20:
        print(f"AVISO: amostra pequena (dev={len(ddev)} dias, oos={len(doos)} dias). Conclusoes nao serao confiaveis.")
    txt = [f"# Validacao DESS_Scalp_Trend_v1_0_SIM\n", head, f"\nCustos: `{asdict(costs)}`\n",
           f"\nDesenvolvimento: {ddev[0]} a {ddev[-1]} ({len(ddev)} dias) | "
           f"Fora da amostra: {doos[0]} a {doos[-1]} ({len(doos)} dias)\n"]
    r_dev = run(dev, p, costs, "pessimista")
    txt.append(_section("1. Desenvolvimento - parametros padrao (pre-registrados)", r_dev.trades, r_dev.days))
    txt.append("\n## 2. Sensibilidade (somente desenvolvimento)\n\n| param | valor | n | acerto | liquido | PF |\n|---|---|---|---|---|---|")
    for r in sensitivity(dev, p, costs):
        pf = "inf" if r["pf"] == float("inf") else f"{r['pf']:.2f}"
        txt.append(f"| {r['param']} | {r['valor']} | {r['n']} | {r['acerto']:.1%} | {r['liquido']:.2f} | {pf} |")
    txt.append("\n## 2b. Ablacao de filtros (somente desenvolvimento)\n\n| variante | n | acerto | liquido | expectativa | PF |\n|---|---|---|---|---|---|")
    for k, v in ablation(dev, p, costs).items():
        pf = "inf" if v["pf"] == float("inf") else f"{v['pf']:.2f}"
        txt.append(f"| {k} | {v['n']} | {v['acerto']:.1%} | {v['liquido']:.2f} | {v['expectativa']:.2f} | {pf} |")
    r_oos = run(oos, p, costs, "pessimista")
    txt.append(_section("3. FORA DA AMOSTRA - parametros padrao (execucao unica)", r_oos.trades, r_oos.days))
    txt.append("\n## 4. Estresse de execucao (fora da amostra)\n\n| cenario | n | acerto | liquido |\n|---|---|---|---|")
    for k, v in stress(oos, p, costs).items():
        txt.append(f"| {k} | {v['n']} | {v['acerto']:.1%} | {v['liquido']:.2f} |")
    wins, wf_tr = walk_forward(bars, p, costs, args.wf_treino, args.wf_teste)
    txt.append(f"\n## 5. Walk-forward (treino {args.wf_treino} dias / teste {args.wf_teste} dias)\n")
    txt.append("| treino | teste | params | ops teste | liquido teste |\n|---|---|---|---|---|")
    for w in wins:
        txt.append(f"| {w['treino'][0]}..{w['treino'][1]} | {w['teste'][0]}..{w['teste'][1]} | "
                   f"{w['params']} | {w['ops_teste']} | {w.get('liquido_teste', 0):.2f} |")
    if wf_tr:
        txt.append(_section("5b. Walk-forward - operacoes OOS concatenadas", wf_tr, None))
    else:
        txt.append("\nWalk-forward sem janelas suficientes (dados insuficientes).\n")
    path = _write("validacao", "\n".join(txt))
    print("\n".join(txt))
    print(f"\nRelatorio: {path}")


def cmd_paridade(args):
    bars, head = _load(args)
    res = run(bars, Params(), _costs(args), "paridade_ntsl")
    os.makedirs(REPORTS, exist_ok=True)
    path = os.path.abspath(os.path.join(REPORTS, f"{datetime.now():%Y%m%d_%H%M%S}_paridade_trades.csv"))
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["entrada", "saida", "lado", "preco_entrada", "preco_saida", "motivo", "pontos", "regime"])
        for t in res.trades:
            w.writerow([t.entry_dt, t.exit_dt, "C" if t.direction > 0 else "V", t.entry_px, t.exit_px,
                        t.reason, t.pts, t.regime])
    print(head)
    print(f"{len(res.trades)} operacoes exportadas para comparacao com o relatorio do Profit: {path}")


def cmd_auditar(args):
    """Le uma lista de operacoes NORMALIZADA (ver docs/03_GUIA e README) de versoes antigas
    ou do benchmark e calcula as mesmas metricas. Linhas sem fechamento sao reportadas como
    POSICOES ABERTAS (possivel perda oculta), nunca descartadas em silencio."""
    raw = open(args.csv, "rb").read().decode("utf-8-sig", errors="replace")
    rows = list(csv.reader(raw.splitlines(), delimiter=";"))
    hdr = [_norm(h) for h in rows[0]]
    col = {h: i for i, h in enumerate(hdr)}
    need = {"abertura", "fechamento", "lado", "preco_entrada", "preco_saida", "qtd"}
    if not need.issubset(col):
        sys.exit(f"ERRO: colunas obrigatorias ausentes: {need - set(col)}")
    trades, abertas, invalidas = [], 0, 0
    for r in rows[1:]:
        try:
            if not r[col["fechamento"]].strip() or not r[col["preco_saida"]].strip():
                abertas += 1
                continue
            ent = _parse_dt(r[col["abertura"]], None)
            sai = _parse_dt(r[col["fechamento"]], None)
            d = 1 if r[col["lado"]].strip().upper().startswith("C") else -1
            pe, ps = parse_number(r[col["preco_entrada"]]), parse_number(r[col["preco_saida"]])
            q = parse_number(r[col["qtd"]])
            pts = (ps - pe) * d
            if "resultado_brl" in col and r[col["resultado_brl"]].strip():
                net = parse_number(r[col["resultado_brl"]])
            else:
                net = pts * 0.20 * q - args.taxas * q
        except (ValueError, IndexError):
            invalidas += 1
            continue
        trades.append(SimpleNamespace(entry_dt=ent, exit_dt=sai, direction=d, net_brl=net, pts=pts,
                                      mfe=0.0, mae=0.0, regime="n/d", entry_hhmm=ent.hour * 100 + ent.minute,
                                      reason="n/d"))
    trades.sort(key=lambda t: t.entry_dt)
    txt = [f"# Auditoria de operacoes: {os.path.basename(args.csv)}\n",
           f"Operacoes fechadas: {len(trades)} | POSICOES ABERTAS/sem saida: {abertas} | linhas invalidas: {invalidas}\n",
           _section("Resultado", trades, None)]
    path = _write("auditoria_" + os.path.splitext(os.path.basename(args.csv))[0], "\n".join(txt))
    print("\n".join(txt))
    print(f"\nRelatorio: {path}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="dess_bt")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("backtest", cmd_backtest), ("validar", cmd_validar),
                     ("paridade", cmd_paridade), ("auditar", cmd_auditar)):
        sp = sub.add_parser(name)
        sp.add_argument("--csv", required=True)
        sp.add_argument("--tf", type=int, default=0, help="agregar candles em N minutos")
        sp.add_argument("--renko", type=float, default=0.0, help="tijolo Renko em pontos (aproximado)")
        sp.add_argument("--taxas", type=float, default=1.00, help="R$ ida+volta por contrato")
        sp.add_argument("--slip", type=int, default=1, help="ticks de slippage em stop/mercado")
        sp.add_argument("--modo", default="pessimista", choices=["pessimista", "paridade_ntsl"])
        sp.add_argument("--frac-dev", dest="frac_dev", type=float, default=0.6)
        sp.add_argument("--wf-treino", dest="wf_treino", type=int, default=60)
        sp.add_argument("--wf-teste", dest="wf_teste", type=int, default=20)
        sp.set_defaults(fn=fn)
    args = ap.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()

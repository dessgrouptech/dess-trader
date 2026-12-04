"""Verificacoes ESTATICAS do codigo NTSL (nao substituem a compilacao no Profit).

Garantem: ausencia de consultas posicionais e lacos, blocos balanceados, variaveis
declaradas, paridade de constantes/inputs com o espelho Python e inventario fechado
de funcoes nativas (toda funcao nova precisa ser conscientemente adicionada a lista e
verificada na documentacao/compilacao).
"""
import os
import re

import pytest

from dess_bt.strategy import Params

NTSL = os.path.join(os.path.dirname(__file__), "..", "..", "ntsl", "DESS_Scalp_Trend_v1_0_SIM.ntsl")

# Funcoes/identificadores nativos usados. Os marcados PENDENTE tem assinatura nao
# confirmada em documentacao acessivel nesta sessao (ver docs/05_TESTES.md).
NATIVOS = {
    "Open", "High", "Low", "Close", "Date", "Time", "Quantity",          # series
    "Position", "IsBought", "IsSold", "BuyPrice", "SellPrice",          # posicao
    "BuyStop", "SellShortStop", "SellToCoverStop", "SellToCoverLimit",  # ordens
    "BuyToCoverStop", "BuyToCoverLimit", "ClosePosition",
    "Max", "Min", "Abs", "IntToStr", "FloatToStr", "ConsoleLog", "LastBarOnChart",
}
PALAVRAS = {"input", "var", "begin", "end", "if", "then", "else", "and", "or", "not",
            "Float", "Integer", "Boolean", "true", "false"}


def _code():
    src = open(NTSL, encoding="utf-8").read()
    code = re.sub(r"//[^\n]*", "", src)                 # remove comentarios
    code = re.sub(r'"[^"]*"', '""', code)               # remove literais de texto
    return src, code


def test_no_positional_queries_or_loops():
    _, code = _code()
    assert "[" not in code and "]" not in code, "consulta posicional [n] encontrada"
    assert not re.search(r"\b(for|while|repeat)\b", code, re.I), "laco encontrado"


def test_begin_end_balanced():
    _, code = _code()
    b = len(re.findall(r"\bbegin\b", code, re.I))
    e = len(re.findall(r"\bend\b", code, re.I))
    assert b == e and b > 0


def test_no_forbidden_patterns():
    src, code = _code()
    low = src.lower()
    assert "martingale" not in re.sub(r"//[^\n]*", "", low)
    # nenhuma funcao de envio de ordem para conta real especifica / aumento de posicao
    assert not re.search(r"\b(BuyAtMarket|SellShortAtMarket)\b", code), "entrada a mercado nao prevista"


def _decls(code):
    var_block = re.search(r"\bvar\b(.*?)\bbegin\b", code, re.S | re.I).group(1)
    names = set()
    for line in var_block.split(";"):
        if ":" in line:
            names |= {n.strip() for n in line.split(":")[0].split(",") if n.strip()}
    inp_block = re.search(r"\binput\b(.*?)\bvar\b", code, re.S | re.I).group(1)
    inputs = dict(re.findall(r"(\w+)\(([-\d.]+)\)", inp_block))
    return names, inputs


def test_all_identifiers_declared_or_native():
    _, code = _code()
    names, inputs = _decls(code)
    body = re.search(r"\bbegin\b(.*)$", code, re.S | re.I).group(1)
    used = set(re.findall(r"\b([A-Za-z_]\w*)\b", body))
    unknown = used - names - set(inputs) - NATIVOS - PALAVRAS
    assert not unknown, f"identificadores nao declarados/nao inventariados: {sorted(unknown)}"
    unused = names - used
    assert not unused, f"variaveis declaradas e nao usadas: {sorted(unused)}"


def test_parity_with_python_defaults():
    _, code = _code()
    _, inputs = _decls(code)
    p = Params()
    pares = {"StopPontos": p.stop_pts, "AlvoPontos": p.alvo_pts, "HoraInicio": p.hora_inicio,
             "HoraFimEntradas": p.hora_fim_entradas, "HoraZerar": p.hora_zerar,
             "MaxOpsDia": p.max_ops_dia, "MaxPerdasSeguidas": p.max_perdas_seguidas,
             "PerdaMaxDiaPontos": p.perda_max_dia_pts}
    for k, v in pares.items():
        assert float(inputs[k]) == pytest.approx(v), k
    const = dict(re.findall(r"(c\w+)\s*:=\s*([-\d.]+)\s*;", code))
    cpares = {"cTick": p.tick, "cEmaR": p.ema_rapida, "cEmaL": p.ema_lenta, "cAtrN": p.atr_n,
              "cErN": p.er_n, "cErMin": p.er_min, "cAtrMinFrac": p.atr_min_frac_alvo,
              "cAtrMaxFrac": p.atr_max_frac_stop, "cChoqueMult": p.choque_mult,
              "cChoqueBarras": p.choque_barras, "cPausa": p.pausa_pos_perda,
              "cLimTicks": p.limite_ticks_entrada, "cAquec": p.aquecimento}
    for k, v in cpares.items():
        assert float(const[k]) == pytest.approx(v), k
    assert p.incl_n == 3  # registrador h1/h2/h3 no NTSL


def test_user_inputs_are_few():
    _, code = _code()
    _, inputs = _decls(code)
    assert len(inputs) <= 10

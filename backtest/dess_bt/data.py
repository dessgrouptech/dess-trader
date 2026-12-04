"""Carregamento de dados de candles exportados do Profit (Nelogica) e construcao de barras.

Formato esperado (exportacao padrao do grafico no Profit, pode variar por versao):
    Ativo;Data;Hora;Abertura;Maximo;Minimo;Fechamento;Volume;Quantidade
    WINZ26;04/12/2026;10:02:00;130.125,0;130.200,0;...

O loader e tolerante:
- detecta delimitador (; , ou tab);
- normaliza cabecalhos (acentos, caixa);
- aceita decimal com virgula e separador de milhar com ponto;
- ordena cronologicamente (o Profit costuma exportar do mais recente para o mais antigo);
- descarta linhas duplicadas por timestamp.

Nada aqui inventa dados: linhas invalidas sao contadas e reportadas, nunca preenchidas.
"""
from __future__ import annotations

import csv
import io
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from typing import Iterable, List, Optional


@dataclass(frozen=True)
class Bar:
    dt: datetime          # instante de ABERTURA do candle (como o Profit rotula)
    o: float
    h: float
    l: float
    c: float
    vol: float            # quantidade de contratos (preferencial) ou volume

    @property
    def day(self) -> date:
        return self.dt.date()

    @property
    def hhmm(self) -> int:
        """Hora no formato HHMM inteiro, igual a funcao Time do NTSL."""
        return self.dt.hour * 100 + self.dt.minute


_ALIASES = {
    "data": "date", "date": "date",
    "hora": "time", "time": "time",
    "abertura": "open", "open": "open",
    "maximo": "high", "max": "high", "high": "high",
    "minimo": "low", "min": "low", "low": "low",
    "fechamento": "close", "close": "close", "ultimo": "close",
    "quantidade": "qty", "qtd": "qty", "quantity": "qty",
    "volume": "volume", "vol": "volume",
}


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return s.strip().lower().replace(".", "")


def parse_number(s: str) -> float:
    """Converte '130.125,50' -> 130125.5 e '130125.5' -> 130125.5."""
    s = s.strip().replace(" ", "")
    if not s:
        raise ValueError("numero vazio")
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    return float(s)


def _parse_dt(d: str, t: Optional[str]) -> datetime:
    d = d.strip()
    t = (t or "").strip()
    if " " in d and not t:
        d, t = d.split(" ", 1)
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d/%m/%y"):
        try:
            day = datetime.strptime(d, fmt)
            break
        except ValueError:
            continue
    else:
        raise ValueError(f"data invalida: {d!r}")
    if t:
        for fmt in ("%H:%M:%S", "%H:%M"):
            try:
                tm = datetime.strptime(t, fmt)
                return day.replace(hour=tm.hour, minute=tm.minute, second=tm.second)
            except ValueError:
                continue
        raise ValueError(f"hora invalida: {t!r}")
    return day


@dataclass
class LoadReport:
    rows_read: int = 0
    rows_ok: int = 0
    rows_invalid: int = 0
    duplicates: int = 0
    first: Optional[datetime] = None
    last: Optional[datetime] = None
    days: int = 0


def load_profit_csv(text: str) -> tuple[List[Bar], LoadReport]:
    sample = text[:4096]
    delim = ";" if sample.count(";") >= sample.count(",") / 2 else ","
    if "\t" in sample and sample.count("\t") > sample.count(delim):
        delim = "\t"
    reader = csv.reader(io.StringIO(text), delimiter=delim)
    rows = [r for r in reader if any(x.strip() for x in r)]
    if not rows:
        raise ValueError("arquivo vazio")
    header = [_ALIASES.get(_norm(h), _norm(h)) for h in rows[0]]
    needed = {"date", "open", "high", "low", "close"}
    if not needed.issubset(header):
        raise ValueError(f"cabecalho sem colunas obrigatorias {needed - set(header)}: {rows[0]}")
    idx = {name: header.index(name) for name in header if name in _ALIASES.values()}
    rep = LoadReport()
    bars: dict[datetime, Bar] = {}
    for r in rows[1:]:
        rep.rows_read += 1
        try:
            dt = _parse_dt(r[idx["date"]], r[idx["time"]] if "time" in idx else None)
            o, h, l, c = (parse_number(r[idx[k]]) for k in ("open", "high", "low", "close"))
            vol_key = "qty" if "qty" in idx else ("volume" if "volume" in idx else None)
            vol = parse_number(r[idx[vol_key]]) if vol_key else 0.0
            if not (l <= min(o, c) and h >= max(o, c) and l > 0):
                raise ValueError("OHLC inconsistente")
        except (ValueError, IndexError):
            rep.rows_invalid += 1
            continue
        if dt in bars:
            rep.duplicates += 1
            continue
        bars[dt] = Bar(dt, o, h, l, c, vol)
        rep.rows_ok += 1
    out = [bars[k] for k in sorted(bars)]
    if out:
        rep.first, rep.last = out[0].dt, out[-1].dt
        rep.days = len({b.day for b in out})
    return out, rep


def load_profit_file(path: str) -> tuple[List[Bar], LoadReport]:
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return load_profit_csv(raw.decode(enc))
        except UnicodeDecodeError:
            continue
    raise ValueError("codificacao nao reconhecida")


def resample(bars: Iterable[Bar], minutes: int) -> List[Bar]:
    """Agrega candles de 1 min (ou menores) em candles de N minutos, alinhados ao relogio,
    sem cruzar dias. O rotulo e o instante de abertura do bloco."""
    out: List[Bar] = []
    cur: Optional[list] = None
    key = None
    for b in bars:
        m = b.dt.hour * 60 + b.dt.minute
        k = (b.day, m // minutes)
        if k != key:
            if cur:
                out.append(Bar(*cur))
            start = (m // minutes) * minutes
            dt0 = b.dt.replace(hour=start // 60, minute=start % 60, second=0)
            cur = [dt0, b.o, b.h, b.l, b.c, b.vol]
            key = k
        else:
            cur[2] = max(cur[2], b.h)
            cur[3] = min(cur[3], b.l)
            cur[4] = b.c
            cur[5] += b.vol
    if cur:
        out.append(Bar(*cur))
    return out


def renko_from_bars(bars: Iterable[Bar], brick: float) -> List[Bar]:
    """Renko APROXIMADO a partir de candles (usa apenas o fechamento de cada candle).

    Limitacao importante: o Renko do Profit e construido tick a tick. Construir a partir de
    candles perde o caminho intrabarra e tende a produzir backtests OTIMISTAS. Use somente
    para triagem; qualquer conclusao sobre Renko exige validacao no Profit com dados de tick.
    Cada tijolo recebe o timestamp do candle que o completou e reinicia a cada dia.
    """
    out: List[Bar] = []
    ref = None
    day = None
    vol_acc = 0.0
    for b in bars:
        if b.day != day:
            day, ref, vol_acc = b.day, b.c, 0.0
            continue
        vol_acc += b.vol
        while b.c >= ref + brick:
            out.append(Bar(b.dt, ref, ref + brick, ref, ref + brick, vol_acc))
            ref += brick
            vol_acc = 0.0
        while b.c <= ref - brick:
            out.append(Bar(b.dt, ref, ref, ref - brick, ref - brick, vol_acc))
            ref -= brick
            vol_acc = 0.0
    return out

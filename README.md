# DESS Trader — DESS_Scalp_Trend_v1_0_SIM

Estratégia de scalp a favor da tendência para o minicontrato de índice (WIN) da B3, em NTSL (Profit/Nelogica), acompanhada de um motor de backtest e validação estatística em Python que espelha a mesma lógica.

> **Status (04/12/2026): CANDIDATA NÃO VALIDADA. Uso exclusivo em simulação.**
> O código não foi compilado no Profit e não há backtest com dados reais de mercado. Nenhum número de desempenho existe ainda. Ver [docs/G_PARECER_HOMOLOGACAO.md](docs/G_PARECER_HOMOLOGACAO.md).

## Estrutura

```
ntsl/DESS_Scalp_Trend_v1_0_SIM.ntsl   Estratégia (entregável C)
backtest/dess_bt/                      Motor de pesquisa em Python (somente biblioteca padrão)
  data.py        leitura de CSV do Profit, agregação de timeframe, Renko aproximado
  strategy.py    indicadores, regime e sinal (espelho do NTSL)
  engine.py      execução simulada: stop-limit, OCO, horário, custos, limites de risco
  metrics.py     métricas com IC de Wilson e bootstrap por dia
  validation.py  divisão cronológica, walk-forward, sensibilidade, ablação, estresse
  cli.py         comandos backtest | validar | paridade | auditar
  synthetic.py   dados sintéticos — SOMENTE para testes de software
backtest/tests/                        Testes do motor e verificações estáticas do NTSL
dados/                                 Onde colocar as exportações do Profit (ver dados/LEIA-ME.md)
reports/                               Relatórios gerados (com data/hora e arquivo de origem)
docs/                                  Entregáveis A, B, D, E, F, G
```

## Arquitetura

O sinal, a execução e o risco ficam em blocos separados, tanto no NTSL (seções [1]–[8]) quanto no Python (`strategy.py`, `engine.py`, `RiskState`). As regras são idênticas nos dois lados, e os testes estáticos verificam que as constantes do NTSL e do Python coincidem. O fluxo de validação é:

1. Exportar candles de 1 min do WIN do Profit (`dados/`).
2. `python -m dess_bt.cli validar` → desenvolvimento, sensibilidade e ablação; depois, fora da amostra uma única vez, estresse de custos e walk-forward.
3. `python -m dess_bt.cli paridade` → lista de operações para comparar, uma a uma, com o backtest do Profit.
4. Compilar o NTSL, rodar o backtest no Profit e conferir a paridade.
5. Simulação supervisionada (somente após o parecer favorável).

## Uso rápido

```powershell
cd backtest
python -m pytest -q                                              # testes (29)
python -m dess_bt.cli validar  --csv ..\dados\WIN_1min.csv --tf 2
python -m dess_bt.cli backtest --csv ..\dados\WIN_1min.csv --tf 2
python -m dess_bt.cli auditar  --csv ..\dados\operacoes_scalp_flow.csv
```

Opções: `--taxas` (R$ ida+volta/contrato, padrão 1,00), `--slip` (ticks, padrão 1), `--modo pessimista|paridade_ntsl`, `--renko N` (aproximado), `--wf-treino/--wf-teste` (dias).

## Documentos

| | Documento |
|---|---|
| A | [Auditoria das versões anteriores](docs/A_AUDITORIA.md) |
| B | [Pesquisa quantitativa](docs/B_PESQUISA.md) |
| C | [Código NTSL](ntsl/DESS_Scalp_Trend_v1_0_SIM.ntsl) |
| D | [Guia de instalação](docs/D_GUIA_INSTALACAO.md) |
| E | [Testes e evidências](docs/E_TESTES.md) |
| F | [Relatório de performance](docs/F_PERFORMANCE.md) |
| G | [Parecer de homologação](docs/G_PARECER_HOMOLOGACAO.md) |

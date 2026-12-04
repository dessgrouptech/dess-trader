# F. Relatório de performance

**Status: SEM RESULTADOS. Nenhum backtest com dados reais de mercado foi executado** (não havia dados disponíveis; ver `A_AUDITORIA.md`).

Este documento não contém números de desempenho. Os resultados obtidos com dados sintéticos são verificações de software (`E_TESTES.md`) e não constam aqui de propósito.

## Como este relatório será preenchido

`python -m dess_bt.cli validar --csv ..\dados\WIN_1min_....csv --tf 2` gera em `reports/` um relatório datado com todas as métricas abaixo. As tabelas serão copiadas para cá **sem edição**, com o nome do arquivo de origem.

### Métricas obrigatórias (para cada amostra: desenvolvimento, fora da amostra, walk-forward)

| Métrica | Observação |
|---|---|
| n de operações, dias operados, operações por dia | n é sempre mostrado ao lado do acerto |
| Taxa de acerto + IC 95% (Wilson) | comparada à taxa de equilíbrio |
| Lucro líquido, expectativa + IC 95% (bootstrap por dia) | após slippage e taxas |
| Profit factor, ganho médio, perda média, payoff | |
| Drawdown máximo (R$), maior sequência de perdas | |
| Exposição (% de candles posicionado) | |
| % de dias positivos, melhor/pior dia, lucro sem o melhor dia | concentração |
| Quebras por regime, direção, hora, mês e motivo de saída | |
| MFE/MAE medianas de vencedoras e perdedoras | calibra stop e alvo |
| Estresse: slippage ×2 e ×3, taxas ×2 | margem de segurança |
| Comparação com o DESS Scalp Flow e o benchmark (mesma janela) | |

### Registro de uso dos dados fora da amostra

| Data | Hipótese/versão | Período OOS | Resultado | Decisão |
|---|---|---|---|---|
| — | — | — | — | — |

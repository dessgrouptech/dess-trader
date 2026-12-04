# Changelog

## [v1.0 SIM] — 04/12/2026
### Adicionado
- `ntsl/DESS_Scalp_Trend_v1_0_SIM.ntsl`: estratégia candidata (pullback na EMA 9 a favor da tendência, com filtros VWAP + EMA 9/21 + eficiência direcional + inclinação + volatilidade ATR/choque). Stop e alvo fixos compatíveis com a OCO, limites diários, zeragem por horário e proteção de emergência. **Não compilada, não validada.**
- `backtest/dess_bt`: motor de validação em Python (biblioteca padrão) espelhando o NTSL; métricas com IC; walk-forward; sensibilidade; ablação; estresse; auditoria de listas de operações.
- 29 testes automatizados, incluindo verificações estáticas do NTSL e teste de ausência de vantagem em passeio aleatório.
- Documentos A–G.

### Decisões
- A eficiência direcional usa uma forma exponencial recursiva (em vez da janela de Kaufman), para o NTSL não precisar de `[n]` nem de arrays.
- Indicadores calculados manualmente no NTSL, para reduzir a dependência de assinaturas de funções nativas não confirmadas.

### Não realizado
- Auditoria do DESS Scalp Flow e do benchmark (material não fornecido).
- Backtests com dados reais.

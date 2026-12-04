# B. Pesquisa quantitativa — hipóteses, método e plano de testes

> Nenhum resultado com dados reais existe ainda. Este documento registra **a priori** a hipótese, a metodologia e os critérios de decisão, para que a validação não seja ajustada depois de ver os resultados.

## 1. A aritmética da meta de 70%

A taxa de acerto, sozinha, não mede vantagem. O acerto de equilíbrio é:

`p* = perda_líquida / (ganho_líquido + perda_líquida)`

Com stop 150 e alvo 100, cada operação tem 1 tick de slippage na entrada, 1 tick na saída por stop e R$ 1,00 de taxas (≈ 5 pts):

| | pontos |
|---|---|
| ganho líquido (alvo) | 100 − 5 − 5 = **90** |
| perda líquida (stop) | 150 + 5 + 5 + 5 = **165** |
| acerto de equilíbrio | 165 / 255 = **64,7%** |
| expectativa com 70% de acerto | 0,70·90 − 0,30·165 = **13,5 pts ≈ R$ 2,70 por operação** |

Consequências:
1. **Com essa geometria, o acaso já entrega cerca de 60% de acerto.** O teste com passeio aleatório sem deriva (seção 6) mostrou 58–62%. Para se chegar a 70%, só os últimos ~10 p.p. vêm de vantagem real.
2. A margem é pequena: 1 tick a mais de slippage no stop reduz a expectativa em cerca de 1,5 pt por operação. O teste de estresse é obrigatório.
3. Ampliar o stop eleva o acerto **e** o equilíbrio. O critério de decisão é a expectativa líquida e o PF fora da amostra, não o acerto.

### Tamanho mínimo de amostra (IC 95% de Wilson)

| acerto observado | limite inferior desejado | n mínimo |
|---|---|---|
| 70% | ≥ 60% | 88 |
| 72% | ≥ 65% | 166 |
| 70% | ≥ 65% | 338 |
| 75% | ≥ 70% | 306 |

Com cerca de 2 operações por dia, comprovar estatisticamente "≥ 65%" exige de 6 a 9 meses de operações **fora da amostra**.

## 2. Hipótese da v1.0 (pré-registrada)

> No WIN, em candles de 2 min, quando o preço está do mesmo lado da VWAP diária que o cruzamento de médias exponenciais 9/21 e o movimento é direcionalmente eficiente, um recuo até a EMA 9 seguido de rompimento do candle de sinal tem probabilidade de atingir +100 pts antes de −150 pts acima do equilíbrio de custos.

### Componentes e justificativa

| Componente | Papel | Por que este e não outro |
|---|---|---|
| VWAP diária | lado institucional do dia | referência objetiva e comum no WIN, sem parâmetro |
| EMA 9 × 21 | direção de curto prazo | o par mais simples; os períodos entram no teste de sensibilidade |
| Eficiência direcional (ER exponencial, n=10) | separa tendência de lateralidade | substitui o ADX com menos parâmetros e é recursiva (NTSL sem `[n]`) |
| Inclinação da EMA 21 (3 candles) | confirmação de direção | **candidata a remoção**: no teste com ruído, deu resultado idêntico à versão completa |
| ATR(14) de Wilder | filtro de volatilidade | define as faixas "insuficiente" e "anormal" em relação ao stop/alvo da OCO |
| Choque (amplitude > 3×ATR) | suspensão após candle extremo | preserva capital em notícias e leilões |
| Gatilho stop-limit (máx + 1 tick, limite +2 ticks) | confirmação de retomada | evita comprar no meio do recuo e limita o slippage na entrada |

### Regimes

| Código | Regime | Ação |
|---|---|---|
| 1 | Tendência de alta | só compras em pullback |
| −1 | Tendência de baixa | só vendas em pullback |
| 0 | Lateral | nenhuma entrada |
| 2 | Volatilidade anormal (ATR > 0,8×stop ou choque) | nenhuma entrada |
| 3 | Volatilidade insuficiente (ATR < 0,4×alvo) | nenhuma entrada |
| 9 | Aquecimento (< 30 candles) | nenhuma entrada |

### Por que stop e alvo fixos (e não proporcionais ao ATR)

A OCO do Profit trabalha com distâncias fixas. Stops e alvos proporcionais ao ATR exigiriam que a própria estratégia enviasse as saídas, e o requisito é proteção **independente** pela OCO. A solução adotada mantém as saídas fixas (iguais às da OCO) e usa o ATR para **decidir se opera**: só entra quando a volatilidade atual é compatível com as distâncias fixas. Se os dados mostrarem que distâncias adaptativas são claramente superiores, isso será proposto como uma v1.1 com a ressalva de que dispensa a OCO fixa.

### Alternativas que ficam fora da v1.0 (e por quê)

- **ADX**: redundante com a eficiência direcional e exige mais parâmetros e funções nativas.
- **Fluxo de ordens / agressão**: o NTSL de candles não dá acesso confiável ao book/times & trades no backtest. Sem como fazer backtest, não entra.
- **Renko como representação principal**: o Renko feito a partir de candles é otimista (perde o caminho intrabarra). Entra só como triagem (`--renko`); qualquer conclusão exige teste no Profit com dados de tick.

## 3. Metodologia

1. **Dados**: candles de 1 min do WIN, série contínua, agregados no motor (1, 2 e 5 min; Renko aproximado só para triagem).
2. **Divisão cronológica**: os primeiros 60% dos dias formam o desenvolvimento; os últimos 40% ficam **fora da amostra**, usados uma única vez por hipótese.
3. **Execução conservadora** (modo `pessimista`): stop e alvo na mesma barra contam como STOP; o alvo exige negociação além do preço; gaps executam na abertura; ordens de entrada expiram em 1 candle.
4. **Custos**: 1 tick de slippage por lado em ordens stop/mercado; R$ 1,00 de taxas por contrato ida e volta (confirmar com a corretora).
5. **Somente no desenvolvimento**: escolha do timeframe, ablação de filtros e sensibilidade (±20%, um parâmetro por vez).
6. **Fora da amostra**: parâmetros padrão pré-registrados, execução única, mais estresse (slippage ×2 e ×3, taxas ×2).
7. **Walk-forward**: 60 dias de treino / 20 de teste, grade de 27 combinações definida a priori, objetivo = média − 1 erro-padrão, com mínimo de 30 operações no treino.
8. **Comparação**: versões antigas e benchmark na mesma janela de datas (`auditar`).

## 4. Plano de experimentos (em ordem; cada um com justificativa registrada)

| # | Experimento | Dados | Decisão que habilita |
|---|---|---|---|
| E1 | Timeframe 1 / 2 / 5 min | desenvolvimento | timeframe da v1 |
| E2 | Ablação dos filtros | desenvolvimento | remover filtros sem valor (prioridade: a inclinação) |
| E3 | MFE/MAE das operações | desenvolvimento | conferir se 150/100 é coerente com a distribuição de excursões |
| E4 | Sensibilidade ±20% | desenvolvimento | robustez (descartar se o resultado depender de um valor exato) |
| E5 | Fora da amostra, execução única | OOS | aprovação estatística |
| E6 | Estresse de custos | OOS | margem de segurança |
| E7 | Walk-forward | todos | estabilidade temporal da escolha de parâmetros |
| E8 | Renko (triagem) | desenvolvimento | se é promissor, testar no Profit com ticks |
| E9 | Comparação com o Scalp Flow e o benchmark | mesma janela | posicionamento |

Regra de parada: no máximo 2 ciclos de revisão da hipótese sobre o desenvolvimento. Se a hipótese falhar fora da amostra, ela é **rejeitada e documentada**, sem novos ajustes no mesmo período.

## 5. Critérios de decisão (fora da amostra, depois dos custos)

| Critério | Mínimo para aprovar |
|---|---|
| Expectativa líquida | > 0 com IC 95% (bootstrap por dia) com limite inferior ≥ 0 — ou, se n for insuficiente, ponto > 0 e aprovação condicionada a mais dados |
| Profit factor | ≥ 1,20 no cenário base e ≥ 1,05 com slippage de 2 ticks |
| Acerto | ≥ acerto de equilíbrio + 5 p.p.; a meta de 70% é reportada com o IC |
| Drawdown máximo | ≤ 3 × a perda máxima diária configurada |
| Concentração | lucro positivo mesmo sem o melhor dia |
| Regimes/meses | nenhum mês responde por mais de 50% do lucro |
| Integridade | zero posições sem saída; zero operações overnight |

Se o acerto ficar em 60–65% com expectativa e robustez superiores às de uma variante com 70%, a variante de 60–65% será a recomendada.

## 6. Verificações já executadas (motor, NÃO mercado)

Passeio aleatório sem deriva, 120 a 250 dias sintéticos, candles de 2 min:

| condição | resultado | interpretação |
|---|---|---|
| sem slippage, sem taxas | média ≈ 0 pt/operação, \|t\| < 1, em todas as variantes | não há vazamento de informação futura |
| 1 tick de slippage | média de −4 a −9 pts | os custos são aplicados corretamente |
| acerto | 55–62% | baseline da geometria 150/100 (seção 1) |
| filtro de inclinação | resultado idêntico ao da versão completa | provável redundância (verificar em E2) |

Esses números são **propriedades do motor**, não indicam desempenho no mercado.

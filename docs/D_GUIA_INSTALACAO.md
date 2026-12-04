# D. Guia de instalação — DESS_Scalp_Trend_v1_0_SIM

> **Somente simulação.** Não associe esta estratégia a uma conta real.
> Os nomes de menus do Profit variam entre versões. Os caminhos abaixo são orientativos e devem ser confirmados na sua instalação; registre as diferenças em `docs/E_TESTES.md`.

## O que o usuário configura

| # | Onde | O quê |
|---|---|---|
| 1 | Automação do Profit | ativo (contrato WIN vigente), conta **Simulador**, quantidade **1** |
| 2 | Automação do Profit | OCO de stop e alvo, limites de risco e horário de zeragem |
| 3 | Automação do Profit | ativar / desativar |

Os demais parâmetros já têm padrões documentados e **não devem ser ajustados no dia a dia**.

## Parâmetros da estratégia

| Parâmetro | Padrão | Regra |
|---|---|---|
| StopPontos | 150 | **igual ao stop da OCO** |
| AlvoPontos | 100 | **igual ao alvo da OCO** |
| SaidaPelaOCO | 1 | 1 na automação (a OCO protege); 0 **somente** no backtest |
| HoraInicio | 915 | evita o leilão e os primeiros minutos |
| HoraFimEntradas | 1630 | última entrada |
| HoraZerar | 1645 | a estratégia envia o zeramento a partir deste horário |
| MaxOpsDia | 6 | entradas executadas por dia |
| MaxPerdasSeguidas | 2 | encerra o dia |
| PerdaMaxDiaPontos | 300 | perda **estimada** que encerra o dia (2 stops) |

StopPontos e AlvoPontos também definem os filtros de volatilidade. Mudar esses valores muda o comportamento da estratégia e exige nova validação.

## 1. Compilação

1. Abra o editor de estratégias do Profit e crie uma nova estratégia do tipo **execução/automação**.
2. Cole o conteúdo de `ntsl/DESS_Scalp_Trend_v1_0_SIM.ntsl` e salve com o nome `DESS_Scalp_Trend_v1_0_SIM`.
3. Compile. Se houver erro, consulte a tabela de pendências em `docs/E_TESTES.md` (funções com assinatura ainda não confirmada). Os erros mais prováveis e as correções previstas:
   - `BuyStop`/`SellShortStop`/`...ToCoverStop` com 2 argumentos: ajustar à assinatura documentada na sua versão.
   - `Quantity`: se não existir, use `Volume` (a VWAP passa a ponderar pelo volume financeiro).
   - Linhas `ConsoleLog` (marcadas `// LOG`): se as aspas ou a concatenação não forem aceitas, comente essas linhas. A lógica não depende delas.
4. Não altere a lógica para "fazer compilar" sem registrar a mudança e replicá-la no Python.

## 2. Backtest no Profit (paridade)

1. Abra um gráfico do **WIN contínuo** em **2 minutos**, com o mesmo período exportado para `dados/`.
2. Aplique a estratégia com **SaidaPelaOCO = 0** (a estratégia envia stop e alvo).
3. Rode o backtest e exporte a lista de operações.
4. No Python: `python -m dess_bt.cli paridade --csv ..\dados\WIN_1min.csv --tf 2`.
5. Compare operação a operação (entrada, saída, preço, motivo). Diferenças esperadas e aceitáveis:
   - stop e alvo na mesma barra (o Profit pode escolher outro preenchimento);
   - preço de execução com slippage (o modo de paridade usa a configuração `--slip`; para comparar, use `--slip 0` se o backtest do Profit não aplicar slippage).
   Qualquer outra diferença é um defeito e bloqueia a homologação.

## 3. Automação no simulador

1. Abra a janela de automação de estratégias e selecione `DESS_Scalp_Trend_v1_0_SIM`.
2. **Ativo**: contrato WIN vigente (o vencimento é bimestral; troque na rolagem). **Conta**: Simulador. **Quantidade**: 1.
3. **Frequência de execução**: no **fechamento do candle**, nunca "a cada tick" (o backtest assume fechamento).
4. **Gráfico/periodicidade**: 2 minutos.
5. **OCO**: stop = **150 pontos (30 ticks)** e alvo = **100 pontos (20 ticks)**. Confirme se a sua versão pede pontos ou ticks.
6. **Parâmetro SaidaPelaOCO = 1**.
7. **Limites de risco da automação** (camada independente da estratégia):
   - perda máxima diária: R$ 60 por contrato (300 pts × R$ 0,20). Ao atingir, a automação deve zerar e parar;
   - posição máxima: 1 contrato;
   - horário de zeragem da automação: **16:50** (5 min depois da estratégia, como redundância);
   - horário de início: 09:10 (a estratégia só entra a partir de 09:15).
8. Ative a automação e acompanhe o primeiro pregão inteiro.

## 4. Checklist antes de ativar (todo dia)

- [ ] Conta selecionada = **Simulador**
- [ ] Contrato WIN vigente (não vencido)
- [ ] Quantidade = 1
- [ ] OCO 150/100 ativa e igual aos parâmetros da estratégia
- [ ] Execução no fechamento do candle, gráfico de 2 min
- [ ] Limite diário e horário de zeragem configurados na automação
- [ ] Sem posição ou ordem pendente herdada do dia anterior
- [ ] Sem notícia de alto impacto programada (a estratégia suspende após o choque, mas não antecipa a notícia)

## 5. Desativação e incidentes

- **Desativar**: desligue a automação e confira se a posição está zerada e se não há ordens pendentes (inclusive restos da OCO).
- **Posição divergente** (estratégia ≠ conta): desative, zere manualmente no simulador, registre o evento e envie o log.
- **Alerta "posição sem cobertura"** no log: a estratégia zerou a mercado e travou o dia. Investigue se a OCO foi criada (veja os Eventos).
- **Desconexão ou reinício**: ao religar, confira posição e ordens antes de reativar. O comportamento da estratégia no reinício ainda **não foi validado** (`docs/E_TESTES.md`, item P7).

## 6. Logs

As mensagens `DESS ORDEM`, `DESS ENTRADA`, `DESS SAIDA` e `DESS ALERTA` são emitidas só em tempo real (`LastBarOnChart`). Guarde o log de cada pregão de simulação junto com o relatório de ordens, para a auditoria.

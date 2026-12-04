# E. Testes — evidências executadas e pendências

Data da execução: 04/12/2026 · Python 3.12.10 · pytest 9.0.3 · Windows 10.

## 1. Executado nesta sessão

### 1.1 Suíte automatizada — `cd backtest; python -m pytest -q` → **29 passed**

| Grupo | Testes | O que garante |
|---|---|---|
| Dados | loader no formato Profit, agregação de 2 min, Renko | ordem cronológica, deduplicação, linhas inválidas contadas, Quantidade ≠ Volume |
| Indicadores | EMA, ATR de Wilder, VWAP com reinício diário, eficiência direcional | valores calculados à mão conferem |
| Causalidade | prefixo × série completa (sinal e motor); **passeio aleatório sem deriva** | sem look-ahead: em ruído puro a expectativa bruta ≈ 0 (\|t\| < 2,5) e com slippage fica negativa |
| Preenchimento | 7 casos de stop-limit (gap, limite, retorno ao limite, venda) | entrada nunca presumida; slippage limitado |
| Saídas | stop+alvo na mesma barra → STOP; alvo exige negociação além; gap no stop; barra de entrada pessimista × paridade; ordem expira em 1 candle | execução conservadora |
| Horário | zeragem no horário; zeragem forçada na última barra do dia; sem entrada fora da janela | **nunca há posição overnight** (há uma `assert` no motor) |
| Risco | perdas seguidas encerram o dia; máximo de operações por dia | limites aplicados |
| Custos | líquido = pts × 0,20 − taxas | custos aplicados em toda operação |
| Métricas | Wilson (7/10 → [0,397; 0,892]), drawdown, sequência de perdas | estatística correta |
| Walk-forward | janelas cronológicas e disjuntas; operações OOS só nos dias de teste | sem vazamento treino → teste |
| **NTSL estático** | sem `[n]`, sem laços, `begin`/`end` balanceados, todas as variáveis declaradas e usadas, sem entrada a mercado, ≤ 10 inputs, **constantes e inputs idênticos ao Python** | paridade de configuração |

### 1.2 Teste de mutação das verificações estáticas
Defeitos injetados numa cópia do NTSL. **Todos detectados:**

| Mutação | Detectada por |
|---|---|
| `Close[1]` em vez de `fechAnt` | sem consultas posicionais |
| variável não declarada | identificadores declarados |
| `begin` sem `end` | blocos balanceados |
| `cErMin` 0,30 → 0,35 | paridade com o Python |
| laço `for` | sem laços + identificadores |

### 1.3 Ponta a ponta com dados sintéticos (teste de software)
`validar`, `backtest --renko 50` e `paridade` executados sobre 120 dias sintéticos (64.800 linhas no formato Profit, ordem decrescente, decimal com vírgula): leitura sem erros, relatórios gerados. **Os números desses relatórios não são resultado de mercado** e não foram copiados para nenhum documento de desempenho.

## 2. NÃO executado (depende do Profit ou de dados reais)

### 2.1 Funções NTSL com assinatura não confirmada
O manual oficial não pôde ser lido nesta sessão (a cópia pública acessível só exibia a capa). O índice do manual confirma a **existência** de `BuyStop`, `SellToCoverStop`, `IsBought`, `Position`, `ConsoleLog`, `MediaExp` e `AvgTrueRange`. As assinaturas abaixo foram **assumidas** e precisam ser confirmadas na compilação:

| Função | Uso assumido | Se falhar |
|---|---|---|
| `BuyStop(preco, limite)` / `SellShortStop(preco, limite)` | stop-limit de entrada | ajustar à assinatura; manter o limite |
| `SellToCoverStop(preco, limite)` / `BuyToCoverStop(preco, limite)` | stop de saída (só no backtest) | idem |
| `SellToCoverLimit(preco)` / `BuyToCoverLimit(preco)` | alvo (só no backtest) | — |
| `ClosePosition` | zeragem a mercado | — |
| `Position`, `IsBought`, `IsSold`, `BuyPrice`, `SellPrice` | posição real e preço médio | essencial; não substituir por estado interno |
| `Quantity` | peso da VWAP | usar `Volume` |
| `Date`, `Time` (HHMM) | dia e janela horária | adaptar o formato |
| `Max`, `Min`, `Abs` | TR e eficiência | — |
| `ConsoleLog`, `IntToStr`, `FloatToStr`, `LastBarOnChart` | logs | comentar as linhas `// LOG` |

Premissa de linguagem **não verificada**: variáveis em `var` **preservam o valor entre barras** (necessário para EMAs, ATR, VWAP e contadores). Teste P0 abaixo.

### 2.2 Testes pendentes no Profit (ordem de execução)

| ID | Teste | Critério de aprovação |
|---|---|---|
| P0 | Variáveis persistem entre barras | plotar/logar `emaR` e comparar com a EMA 9 nativa: diferença < 1 tick após o aquecimento |
| P1 | Compilação sem erros nem alertas de comportamento indefinido | 0 erros, 0 alertas |
| P2 | Indicadores NTSL × Python nos mesmos candles | EMA/ATR/VWAP iguais até o arredondamento |
| P3 | Paridade de operações (backtest do Profit × `paridade`) | 100% das entradas iguais; saídas iguais, salvo stop+alvo na mesma barra |
| P4 | OCO: criada na execução da entrada; cancelada após `ClosePosition` | nenhuma ordem órfã nos Eventos |
| P5 | OCO + zeragem por horário simultâneas | nenhuma posição invertida |
| P6 | Ordem de entrada não executada expira no candle seguinte | nenhuma ordem de entrada viva após 1 candle |
| P7 | Reinício da automação com posição aberta | a estratégia lê a posição real e não duplica a entrada |
| P8 | Ordem rejeitada (ex.: conta sem limite no simulador) | nenhuma operação registrada; nenhum estado "posicionado" |
| P9 | Desconexão durante a posição | a OCO permanece no servidor; documentar o comportamento |
| P10 | Execução parcial | a OCO cobre a quantidade executada |
| P11 | Proteção de emergência (posição sem OCO) | com a OCO desativada de propósito no simulador: zera e trava o dia |
| P12 | Leilão de abertura e rolagem de vencimento | sem entrada antes de 09:15; sem salto de ATR que trave o dia inteiro |
| P13 | Entrada e stop da OCO no mesmo candle | log `DESS AVISO`; a operação conta em `opsDia` e nas perdas seguidas |

## 3. Diferenças conhecidas entre NTSL e Python (documentadas, não são defeitos)

1. **Resultado para gestão de risco**: o NTSL não tem acesso ao preço de saída e **estima** o resultado (±stop/alvo pelo candle). O Python usa o preço real. Com o padrão (2 perdas seguidas = fim do dia), a decisão é a mesma.
2. **Zeragem na última barra do dia**: o Python zera em qualquer caso; o NTSL depende de `HoraZerar` e do horário de zeragem da automação.
3. **Proteção de emergência**: existe só no NTSL (no Python a OCO nunca falha). No backtest do Profit (SaidaPelaOCO = 0), ela pode disparar na barra seguinte à entrada se o fechamento ultrapassar o stop em 4 ticks antes de a saída da estratégia existir. É raro, mas gera uma divergência de paridade aceitável se identificada.
5. **Entrada e saída no mesmo candle** (OCO na automação): o NTSL não enxerga a operação pela `Position` e a contabiliza **de forma conservadora** só para o risco (seção [5](d) do código). O Python, no modo `pessimista`, contabiliza o resultado exato. Teste pendente: P13, que é provocar o caso no simulador num candle volátil e conferir o log `DESS AVISO`.
4. **Barra de entrada**: o modo `pessimista` considera a OCO ativa já na barra da entrada; o modo `paridade_ntsl` reproduz o backtest do Profit (saídas a partir da barra seguinte).

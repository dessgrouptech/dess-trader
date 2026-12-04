# A. Auditoria das versões anteriores (DESS Scalp Flow) e do benchmark

**Status: NÃO REALIZADA — material ausente.**

Em 04/12/2026, a pasta do projeto (`d:\Dess Trader`) estava vazia. Uma busca em `D:\`, Documentos, Downloads, Área de Trabalho e nas pastas de instalação do Profit não encontrou:

- códigos NTSL do DESS Scalp Flow (nenhuma versão);
- arquivos de Eventos da automação;
- históricos de ordens ou relatórios de operações;
- registros do robô comercial usado como benchmark;
- dados de candles do WIN.

Por isso, **este documento não contém nenhum problema comprovado.** Tudo abaixo é **protocolo** ou **hipótese**, e cada item está marcado assim.

---

## 1. Material necessário

Copiar para `d:\Dess Trader\dados\` (detalhes em `dados/LEIA-ME.md`):

| Item | Para quê |
|---|---|
| Código `.ntsl` de cada versão do DESS Scalp Flow | Auditar a lógica de entrada/saída e os erros de programação |
| Eventos da automação (log do Profit) do mesmo período das ordens | Rejeições, desconexões, reinícios, divergências de posição |
| Histórico de ordens (todas, inclusive canceladas e rejeitadas) | Reentradas, ordens duplicadas, OCO, ordens parciais |
| Relatório de operações (posições abertas e fechadas) | Taxa de acerto, payoff, drawdown e custos reais |
| Os mesmos itens do robô benchmark, na mesma janela de datas | Comparação justa |
| Candles de 1 min do WIN cobrindo o mesmo período | Reproduzir as versões antigas no motor e verificar a paridade |

## 2. Protocolo de auditoria (a executar quando os dados chegarem)

### 2.1 Desempenho real
`python -m dess_bt.cli auditar --csv <operacoes>.csv` calcula, com as mesmas métricas da nova estratégia:
- n, taxa de acerto (IC 95% de Wilson) e **taxa de equilíbrio** (o acerto mínimo para empatar dado o payoff observado);
- lucro líquido, profit factor, expectativa com IC por bootstrap de dias, drawdown, maior sequência de perdas;
- concentração (o lucro sem o melhor dia) e quebras por hora, mês e direção;
- **posições abertas ou sem saída**, contadas e reportadas à parte (possível perda oculta), nunca descartadas.

### 2.2 Execução (cruzando Eventos × Ordens × Operações)

| Verificação | Como comprovar | Classificação |
|---|---|---|
| Reentrada imediata após stop | entrada < N candles após um stop, na mesma direção | lógica |
| Ordens duplicadas ou conflitantes | duas ordens de entrada ativas ao mesmo tempo; ordem de entrada ativa com posição aberta | programação |
| Posição sem cobertura | posição aberta sem stop ativo (ordens × eventos) por mais de 1 candle | programação/OCO |
| OCO órfã / virada de mão | ordem da OCO executada depois de a posição já ter zerado | plataforma/OCO |
| Rejeições | eventos de rejeição: motivo, frequência e efeito sobre o estado da estratégia | execução |
| Parciais | quantidade executada < quantidade enviada; cobertura proporcional? | execução |
| Divergência de posição | posição da estratégia ≠ posição da conta após reinício ou desconexão | sincronização |
| Slippage real | preço executado − preço da ordem, em stops e saídas a mercado | custo |
| Horário | posições abertas após o horário de zeragem; entradas no leilão de abertura | configuração |

### 2.3 Programação × ausência de vantagem
- **Erro de programação**: o comportamento real diverge do que o código diz que deveria acontecer (reproduzir no motor com o mesmo sinal e comparar).
- **Ausência de vantagem**: a execução está correta, mas a expectativa no período fica dentro do IC de zero, ou o acerto fica abaixo da taxa de equilíbrio.
- Para separar os dois: (1) reimplementar a regra antiga no motor; (2) rodar nos mesmos candles; (3) se o resultado ideal também perde, o problema é estatístico; se o ideal ganha e o real perde, o problema é de execução.

## 3. Hipóteses a verificar (NÃO são achados)

São falhas frequentes em robôs NTSL de scalp. Ficam registradas para orientar a busca, sem afirmar que ocorrem no DESS Scalp Flow:

1. Sinal recalculado a cada tick (execução "a cada tick") gera entradas que o backtest por fechamento não mostra.
2. Ordem de saída da estratégia somada à OCO da plataforma gera duas saídas e uma posição invertida.
3. Estado interno (comprado/vendido) mantido em variável própria, em vez de lido da posição real, dessincroniza após rejeição ou reinício.
4. Funções de indicador chamadas dentro de condicionais ficam com séries desatualizadas.
5. Alvo muito menor que o stop gera acerto alto com expectativa negativa depois dos custos.
6. Ausência de limite de perdas consecutivas concentra o drawdown em poucos dias.

## 4. O que foi aproveitado das versões anteriores

**Nada**, por falta de acesso. A v1.0 foi escrita do zero, a partir dos requisitos. Depois da auditoria, componentes das versões antigas que demonstrarem utilidade poderão ser incorporados numa v1.1, com justificativa e validação.

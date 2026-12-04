# G. Parecer de homologação — DESS_Scalp_Trend_v1_0_SIM

**Data:** 04/12/2026
**Parecer: NÃO HOMOLOGADA.**

| Etapa | Situação |
|---|---|
| Testes técnicos no **replay/simulador** (P0–P12) | **Liberado** — é o próximo passo |
| Simulação supervisionada para medir desempenho | **Bloqueado** até cumprir as condições da seção 2 |
| Conta real | **Vetado** |

## 1. Fundamentação

**O que está demonstrado:**
- O motor de validação é causal: não há look-ahead (testes de prefixo e de passeio aleatório sem deriva).
- A execução simulada é conservadora, aplica custos e risco, e nunca carrega posição overnight (29 testes automatizados).
- O NTSL não usa consultas posicionais nem laços, declara todas as variáveis e tem constantes idênticas às do espelho Python (verificação estática com teste de mutação).
- O projeto respeita os requisitos de risco: 1 contrato, sem martingale, sem grade, sem virada de mão, posição real como fonte da verdade, proteção pela OCO, proteção de emergência e limites diários.

**O que NÃO está demonstrado:**
- **Existência de vantagem estatística.** Não há nenhum backtest com dados reais. A meta de 70% não foi atingida nem refutada.
- **Compilação no Profit.** Há assinaturas de funções assumidas (`E_TESTES.md` §2.1).
- **Comportamento da OCO**, reinício, rejeições, parciais e desconexão no Profit.
- **Auditoria das versões anteriores**, por ausência do material.

## 2. Condições para avançar à simulação supervisionada

1. Compilação sem erros nem alertas (P1) e variáveis persistentes (P0).
2. Paridade NTSL × Python aprovada (P2, P3).
3. Testes de execução P4–P8 e P11 aprovados no simulador.
4. Backtest com dados reais (≥ 12 meses recomendados) cumprindo os critérios de `B_PESQUISA.md` §5 **fora da amostra**, com o tamanho de amostra informado.
5. Auditoria do DESS Scalp Flow e do benchmark concluída, com a comparação na mesma janela.

## 3. Condições que impedem o uso real (todas devem ser removidas)

- Nenhum dos itens da seção 2 foi cumprido.
- Ausência de um período mínimo de simulação supervisionada com resultado consistente com o backtest (proposta: ≥ 60 pregões, desvio de expectativa dentro do IC do backtest).
- Custos reais (taxas da corretora, slippage medido na simulação) não confirmados.
- A operação em conta real exige uma **autorização específica e explícita** do responsável, que este projeto não presume.

## 4. Riscos principais

| Risco | Mitigação prevista |
|---|---|
| Margem estreita: com 150/100, o equilíbrio fica em ~65% e o acaso dá ~60% | decisão por expectativa e PF fora da amostra, não pelo acerto; estresse de slippage |
| Estratégia sem vantagem real | critério de rejeição pré-registrado; não forçar ajustes no mesmo período |
| OCO e estratégia conflitantes | SaidaPelaOCO = 1 na automação (a estratégia não envia stop/alvo) + testes P4/P5 |
| Dessincronização após reinício | leitura da posição real a cada candle + teste P7 |
| Assinaturas de funções diferentes do assumido | tabela de correções na compilação; paridade obrigatória depois de qualquer ajuste |

# Dados de entrada

Coloque aqui as exportações do Profit. Nada nesta pasta é gerado automaticamente.

## 1. Candles do WIN (obrigatório para backtest)

- Gráfico do **WIN em série contínua** (WIN$ / WINFUT, conforme a versão do Profit), **1 minuto**.
- O maior período disponível; o ideal são 12 meses ou mais, com períodos de alta, baixa, lateralidade e estresse.
- Exportar pelo menu de exportação de dados do gráfico em CSV. O carregador aceita `;`, `,` ou tabulação, decimais com vírgula e ordem decrescente.
- Colunas mínimas: `Data; Hora; Abertura; Máximo; Mínimo; Fechamento`. Recomendadas também: `Volume; Quantidade` (a VWAP usa a Quantidade).
- Nome sugerido: `WIN_1min_AAAAMMDD_AAAAMMDD.csv`.

Atenção: a série contínua tem saltos na rolagem de vencimento. A estratégia opera apenas intradiário, então o efeito fica restrito ao ATR das primeiras barras do dia da rolagem.

## 2. Operações das versões antigas e do benchmark (para a auditoria)

Formato normalizado aceito por `python -m dess_bt.cli auditar` (separador `;`):

```
abertura;fechamento;lado;preco_entrada;preco_saida;qtd;resultado_brl
02/12/2026 10:15:00;02/12/2026 10:21:00;C;130.150;130.250;1;19,00
02/12/2026 11:02:00;;V;130.400;;1;
```

- `lado`: C (compra) ou V (venda).
- `fechamento`/`preco_saida` vazios = posição aberta (é reportada, nunca descartada).
- `resultado_brl` é opcional; sem ele, o resultado é calculado com R$ 0,20/ponto menos `--taxas`.

Se o relatório do Profit vier em outro layout, envie o arquivo original: o conversor será escrito a partir do arquivo real, sem supor o formato.

## 3. Eventos e histórico de ordens

Envie os arquivos originais (texto, CSV ou print). O cruzamento com as operações será feito a partir do formato real.

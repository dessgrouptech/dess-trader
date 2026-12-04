# DESS Trader — instruções permanentes do projeto

## Regras de engenharia
- O NTSL (`ntsl/`) e o espelho Python (`backtest/dess_bt/strategy.py` + `engine.py`) devem ter lógica IDÊNTICA. Toda mudança em um exige mudança no outro e `python -m pytest -q` verde (o teste `test_parity_with_python_defaults` compara as constantes).
- NTSL: proibido usar consultas posicionais `[n]`, laços, martingale, grade, aumento de posição e virada de mão. Funções nativas novas devem ser adicionadas a `NATIVOS` em `tests/test_ntsl_static.py` e listadas como pendentes de verificação em `docs/E_TESTES.md`.
- Versões publicadas nunca são editadas: uma mudança de lógica gera um arquivo novo (`..._v1_1_SIM.ntsl`), registrado no `CHANGELOG.md`.
- Somente simulação. Não criar nenhum mecanismo de conta real sem autorização explícita.

## Regras de pesquisa
- Nunca apresentar resultados de dados sintéticos como desempenho. Nunca inventar dados.
- Os dados fora da amostra (os últimos 40% dos dias, em ordem cronológica) são usados UMA vez por hipótese. Registrar em `docs/F_PERFORMANCE.md` cada uso do OOS.
- Taxa de acerto sempre acompanhada de IC de Wilson, da taxa de equilíbrio e de n. Com stop 150 e alvo 100, o acaso já dá cerca de 60% de acerto.
- Preferir remover filtros a adicionar: cada filtro precisa mostrar valor incremental na ablação (dados de desenvolvimento).

## Comandos
- Testes: `cd backtest; python -m pytest -q`
- Validação: `python -m dess_bt.cli validar --csv ..\dados\ARQ.csv --tf 2`
- Relatórios de teste com dados sintéticos: definir `DESS_REPORTS` para uma pasta temporária.

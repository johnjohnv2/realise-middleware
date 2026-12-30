# Rodada 2: REPROVADA na validação

**Conclusão:** 14 versões novas, nenhuma aprovada. São 32 tentativas no total. O teste final (2021–2026) continua fechado.

Regras fixadas antes em [PREREGISTRO_V2.md](../docs/PREREGISTRO_V2.md). Números completos em [backtest_v2.json](backtest_v2.json). R = múltiplo do risco, após custos.

## Desenvolvimento (2009–2016)
| Família | Expectativa por versão | Resultado |
|---|---|---|
| Queda curta em tendência (`rsi2`) | +0,047 a +0,070 R | 1 das 4 versões passou: RSI(2) < 10, stop de 2,5 ATR, 1.154 operações, +0,065 R |
| Fechamento na mínima (`ibs`) | −0,020 a −0,008 R | reprovada |
| Momentum mensal (`momentum`) | +0,050 a +0,201 R | 101 a 179 operações (mínimo 200) e IC cruza zero |
| Virada do mês (`virada_mes`) | −0,042 a 0,000 R | reprovada |

## Validação da escolhida (2017–2020)
| Critério | Resultado | |
|---|---|---|
| Pelo menos 100 operações | 493 | passou |
| Expectativa e IC 95% acima de zero | −0,009 R; IC de −0,103 a +0,078 | **reprovou** |
| Profit factor ≥ 1,15 | 0,96 | **reprovou** |
| Positivo com custos dobrados | −0,028 R | **reprovou** |
| Melhor que entrada aleatória (p < 0,05) | p = 0,314 | **reprovou** |
| Deflated Sharpe ≥ 0,95 | 0,03 | **reprovou** |
| Drawdown ≤ 15% | 10,8% | passou |

A carteira perdeu 3,2% em quatro anos. O SPY com a mesma exposição média (16%) ganhou 9,6%.

A taxa de acerto foi de 62%, e mesmo assim houve prejuízo: ganho médio de 0,35 R contra perda média de 0,61 R. Taxa de acerto alta não é vantagem.

## Leitura
- A vantagem de 2009–2016 não se repetiu. A causa não foi testada; sorte na escolha e enfraquecimento do padrão são hipóteses.
- Momentum não foi refutado nem comprovado: faltam operações neste universo de 24 ETFs. É a única família que justifica novo teste, com dados novos ou universo maior.
- Cada nova tentativa sobre os mesmos dados aumenta a chance de aprovar algo por sorte. Não é recomendável abrir uma rodada 3 nesta mesma base.

## Limitações
As mesmas da [rodada 1](BACKTEST.md), e a validação já havia sido usada uma vez.

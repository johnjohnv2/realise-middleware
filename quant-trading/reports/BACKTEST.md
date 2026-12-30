# Backtest: setup REPROVADO na validação

**Conclusão:** nenhuma estratégia tem evidência suficiente para dinheiro real. O teste final (2021–2026) não foi aberto e continua disponível.

Critérios fixados antes, em [PREREGISTRO.md](../docs/PREREGISTRO.md). Números completos em [backtest.json](backtest.json). R = múltiplo do risco da operação, já com custos.

## Escolha no desenvolvimento (2009–2016)
| Setup | Expectativa mediana das 6 versões |
|---|---|
| Recuperação do RSI em tendência de alta | **+0,325 R** |
| Recuo até a EMA21 | −0,010 R |
| Rompimento com volume | −0,076 R |

Escolhida: RSI cruza 40 para cima, stop de 2,5 ATR, alvo de 4 vezes o stop. 267 operações, +0,388 R.

## Validação (2017–2020)
120 operações, 49,2% de acerto, ganho médio 1,77 R, perda média 1,01 R, profit factor 1,70.

| Critério | Resultado | |
|---|---|---|
| Pelo menos 100 operações | 120 | passou |
| Expectativa e IC 95% acima de zero | +0,357 R; IC de −0,132 a +0,876 | **reprovou** |
| Profit factor ≥ 1,15 | 1,70 | passou |
| Positivo com custos dobrados | +0,299 R | passou |
| Melhor que entrada aleatória (p < 0,05) | p = 0,137; aleatória rende +0,210 R | **reprovou** |
| Deflated Sharpe ≥ 0,95 | 0,66 | **reprovou** |
| Drawdown ≤ 15% | 4,6% | passou |

Mais da metade do ganho aparece também em entradas aleatórias: é a alta do mercado, não o sinal.

## Contra simplesmente comprar (2017–2020, sem dividendos)
| | Retorno ao ano | Sharpe | Drawdown |
|---|---|---|---|
| Sistema (30% investido em média) | 2,4% | 0,64 | 4,6% |
| SPY com a mesma exposição de 30% | 4,3% | 0,73 | 11,2% |
| SPY | 13,5% | 0,73 | 34,1% |
| 24 ETFs, pesos iguais | 12,0% | 0,79 | 28,7% |

O sistema caiu menos, mas rendeu menos que o SPY mesmo com exposição igual.

## Outros testes
- **Walk-forward 2012–2020:** 299 operações, +0,283 R, IC de +0,021 a +0,584. É favorável, mas se sobrepõe ao período usado na escolha.
- **Modelo complexo (logística):** ganho com IC de −0,022 a +0,419. Não adotado.
- **Filtro de regime (2009–2020):** +0,380 R em alta, +0,351 lateral e +0,334 em baixa. O filtro de tendência quase não acrescentou; só alta volatilidade foi pior (+0,070).
- **Indicadores:** RSI, distância da EMA9 e da VWAP têm correlação de 0,74 a 0,83; contam como uma confirmação só. MACD positivo nunca coincide com este setup.
- **Custos ×4:** +0,220 R, IC cruza zero.
- **Pior operação:** −2,47 R, por gap. O stop não limita a perda ao planejado.
- **Choque teórico:** com 100% investido, um gap geral de 15% custa 15% do capital, muito além do limite diário de 2%.

## Limitações
- ETFs escolhidos hoje: o viés de sobrevivência diminui, mas não some. As regras foram escritas por quem conhece a história.
- Sem dividendos e sem rendimento do caixa, nos dois lados.
- Custos são hipóteses (5 pontos-base por lado, mais 5 no stop), não medições.
- Notícias e eventos não entram no backtest, por falta de histórico com data de publicação.
- 4h e 1h não foram testados: só há cerca de um ano de dado real e incompleto.
- Na simulação de carteira, a pausa por drawdown dura 60 pregões; na prática depende de revisão humana.
- 4 anos com 120 operações concentradas em 29 meses dão pouco poder estatístico: reprovar não prova que a vantagem é zero.

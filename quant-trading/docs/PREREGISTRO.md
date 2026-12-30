# Pré-registro (escrito antes de qualquer backtest)

**Dados:** 24 ETFs líquidos, diário, só ajuste de split, 2008-01 a 2026-12. Sem dividendos, nos dois lados da comparação.

| Amostra | Período | Uso |
|---|---|---|
| Aquecimento | 2008 | indicadores (EMA200, posto de ATR em 252 dias) |
| Desenvolvimento | 2009-01-01 a 2016-12-31 | escolher 1 configuração |
| Validação | 2017-01-01 a 2020-12-31 | aprovar ou reprovar a escolhida |
| Teste final | 2021-01-01 a 2026-12-28 | aberto **só** se a validação aprovar, uma única vez |

Embargo: não há entrada cujo prazo máximo (40 pregões) passe do fim da amostra.

**Tentativas:** 18 = 3 setups (pullback, breakout, rsi_recovery) × stop de 1,5 / 2,5 / 3,5 ATR × alvo de 2,5 / 4,0 vezes o stop.
Todas só compram, em regime de alta, com entrada na abertura seguinte. Prazo máximo: 40 pregões.

**Escolha (desenvolvimento):** maior expectativa líquida em R entre as que têm n ≥ 200, com mediana das configurações do mesmo setup > 0.

**Aprovação (validação), todos obrigatórios:**
1. n ≥ 100 operações
2. Expectativa líquida > 0 e limite inferior do IC 95% (bootstrap por mês) > 0
3. Profit factor ≥ 1,15
4. Expectativa > 0 com custos dobrados
5. Melhor que entradas aleatórias no mesmo regime e com as mesmas saídas (p < 0,05)
6. Deflated Sharpe ≥ 0,95 com 18 tentativas
7. Drawdown da carteira ≤ 15%

**Teste final:** os mesmos sete critérios. Reprovou em qualquer fase, o setup fica em pesquisa.

**Modelo complexo:** regressão logística com 8 indicadores, em walk-forward, como filtro do setup escolhido. Só é adotada se a melhora da expectativa tiver IC 95% inteiro acima de zero.

**Viés conhecido:** a lista de ETFs foi escolhida hoje e quem escreveu as regras conhece a história do mercado. Nenhum teste estatístico remove isso; só dados futuros.

**Ticks suspeitos:** pavios isolados acima de 8% (ex.: GLD 2009-07-08, XLF 2017-03-17, XLI 2019-02-26) ficam na rodada principal, pois não há segunda fonte para confirmar. Uma rodada de sensibilidade os recorta.

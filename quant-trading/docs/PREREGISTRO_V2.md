# Pré-registro, rodada 2 (escrito antes de rodar)

Mesmos dados, custos, períodos e sete critérios da [rodada 1](PREREGISTRO.md). Nada foi afrouxado.

**14 versões novas, 32 tentativas acumuladas** (18 da rodada 1 + 14). Todas compram só em regime de alta, na abertura seguinte ao sinal, com alvo de 2,5 vezes o stop.

| Família | Hipótese | Entrada | Saída, além de stop e alvo | Versões |
|---|---|---|---|---|
| `rsi2` | Queda curta em tendência de alta reverte | RSI(2) < 5 ou 10 | fechamento acima da média de 5 dias; 10 pregões | 2 × stop 2,5/3,5 ATR |
| `ibs` | Fechar perto da mínima do dia reverte | posição no dia < 0,1 ou 0,2 | posição > 0,8; 5 pregões | 2 × stop 2,5/3,5 ATR |
| `momentum` | Quem mais subiu continua subindo | fim do mês, entre os 3 ou 5 maiores retornos de 6 ou 12 meses, sem o último mês | deixa o grupo no fim do mês; 126 pregões | 4, stop 3,5 ATR |
| `virada_mes` | Compras concentradas na virada do mês | sinal no último pregão do mês ou 3 antes | 4 ou 7 pregões | 2, stop 2,5 ATR |

**Escolha (2009–2016):** n ≥ 200, IC 95% inteiro acima de zero, mediana da família > 0 e melhor que entrada aleatória (p < 0,05). Entre as que passarem, a de maior expectativa dividida pelo erro. Só **uma** vai à validação.

**Validação (2017–2020)** e **teste final (2021–2026):** os sete critérios; o teste só abre se a validação aprovar.

**Ressalvas:**
- A validação já foi usada uma vez, e o período 2009–2020 foi visto em diagnósticos da rodada 1. Ela vale menos do que na primeira vez.
- `rsi2` e `ibs` costumam sair antes do alvo. A relação 2,5:1 é do plano da ordem, não do ganho médio.
- Momentum usa preço sem dividendos, o que prejudica títulos de renda fixa.
- As hipóteses vêm de padrões já publicados. Quem as escolheu conhece a história, e padrões publicados tendem a enfraquecer.

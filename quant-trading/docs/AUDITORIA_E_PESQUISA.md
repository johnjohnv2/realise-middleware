# Auditoria e pesquisa (30/12/2026)

## 1. Código que já existia
Não havia código de trading nem testes. O repositório tem um servidor de atendimento (`server.js`), que não foi alterado. Achados por leitura, sem executar:

| Risco | Achado |
|---|---|
| Alto | `POST /webhook` e `DELETE /history/:contactId` não têm autenticação nem assinatura |
| Alto | Mensagens e dados de clientes vão inteiros para o log |
| Alto | O texto do agente confirma agendamento, mas nenhum agendamento é criado |
| Médio | Falha no envio ao GHL não é verificada e aparece como sucesso |
| Médio | Sem timeout, repetição controlada ou proteção contra webhook duplicado |
| Médio | Histórico só em memória: perde no reinício e cresce sem limite |

## 2. MCP da Robinhood
| Item | Constatado nesta sessão |
|---|---|
| Conta | Só uma conta dedicada aceita ordens do agente; as outras são somente leitura e não contam como capital |
| Ordem de entrada | **Indisponível**: a ferramenta de compra e venda simples não está liberada no conector |
| Proteção | OCO (alvo limite + stop a mercado): cotas inteiras, sessão regular, GTC até 90 dias |
| Entrada + proteção juntas | Não há. Sempre existe um intervalo sem stop entre a compra e a OCO |
| Fração | Existe na corretora, mas a OCO não protege frações |
| Trailing stop, paper trading | Não encontrados |
| Earnings, book, negociabilidade | Ferramentas não liberadas no conector |
| Notícias e calendário macro | Não encontrados no MCP |

A [ajuda da Robinhood](https://robinhood.com/us/en/support/articles/trading-with-your-agent/) diz que a aprovação de ordens vem **desligada** por padrão para agentes externos. Foi lida por trecho de busca.

### Qualidade dos dados
- **Ajuste "all" (com dividendos):** inutilizável. Gera preço negativo (XLU em 1.850 dias), cobre só cerca de 50 pagamentos por ativo e não acompanha splits posteriores. Usei só o ajuste de split.
- **1 hora:** antes de 22/12/2025 as barras são sintéticas. As reais somam cerca de um ano, não trazem 9:30–10:00 e têm perto de 20% do volume diário. A VWAP de sessão e o volume relativo intradiário não são confiáveis.
- **Diário:** 12 barras do EEM descartadas (salto de 208%) e 4 ticks absurdos corrigidos em dois outros ativos. Sem segunda fonte para confirmar.

## 3. Pesquisa
**Limite:** arXiv e SSRN estão bloqueados na rede desta sessão. Tudo abaixo vem de resumos e trechos de busca, não dos textos completos.

| Trabalho | O que mostra | Limitação | Adotado aqui |
|---|---|---|---|
| [AI-Trader](https://arxiv.org/abs/2512.10971) (dez/2025) | A maioria dos agentes teve retorno fraco; controle de risco define robustez | Cerca de 5 semanas, um único período; modelo de custos não localizado | Risco fora do alcance da IA |
| [AlphaForgeBench](https://arxiv.org/abs/2602.18481) (fev/2026) | LLM decidindo ordens varia muito entre execuções; melhor gerar código | Um ativo, custo fixo, sem slippage nem liquidez | Decisão só em código determinístico |
| [FINSABER](https://arxiv.org/abs/2505.07078) (2025) | Vantagens de LLM somem em prazos e universos maiores | Não examinado por completo | Período longo, vários regimes |
| [Summoning the Oracle](https://arxiv.org/abs/2605.24564) (2026) | O modelo já conhece o passado: há vazamento nos pesos | Idem | IA não avalia trades históricos |
| [Deflated Sharpe](https://papers.ssrn.com/abstract=2460551), [PBO](https://papers.ssrn.com/abstract=2326253) | Testar muitas versões infla o resultado | Fórmula do DSR escrita de memória, sem conferir no original | DSR com 18 tentativas; PBO não calculado |
| [Implementation Risk](https://arxiv.org/abs/2603.20319) (2026) | O motor de backtest é fonte própria de erro | Idem | Mesmas regras de execução no backtest e no paper |

Bibliotecas: NumPy, pandas, PyYAML e pytest. A documentação delas não foi consultada nesta rodada.
Calendário macro: [Fed](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm) e BLS ([emprego](https://www.bls.gov/schedule/news_release/empsit.htm), [CPI](https://www.bls.gov/schedule/news_release/cpi.htm)), também por trecho de busca.

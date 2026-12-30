# Sistema quantitativo: pesquisa e paper trading

**Situação:** em pesquisa. As duas rodadas foram reprovadas na validação: [rodada 1](reports/BACKTEST.md) e [rodada 2](reports/BACKTEST_V2.md). Não existe código capaz de enviar ordem real.

Leia também: [auditoria e pesquisa](docs/AUDITORIA_E_PESQUISA.md) e [critérios fixados antes do teste](docs/PREREGISTRO.md).

## Instalar
```bash
cd quant-trading && pip install -r requirements.txt && python -m pytest -q
```

## Dados
Os preços não vão para o repositório. Peça ao Claude, com o conector da Robinhood ligado, `get_equity_historicals` diário, `adjustment_type=split`, desde 2008-01-01, para os ativos de `config/config.yaml`. Depois:
```bash
python -m qtrade.cli import --split arquivo1.txt arquivo2.txt   # carga completa
python -m qtrade.cli update --split novo.txt                    # inclua a última barra já gravada
```

## Usar
| Ação | Comando |
|---|---|
| Refazer o backtest | `python -m qtrade.research` e `python -m qtrade.research_v2` |
| Ver sinais do dia antes de processar | `python -m qtrade.cli signals --day AAAA-MM-DD` |
| Processar um pregão fechado | `python -m qtrade.cli step --day AAAA-MM-DD --research state/research.json` |
| Resumo diário | `python -m qtrade.cli status` |
| **Pausar** (bloqueia entradas, mantém stops) | `python -m qtrade.cli pause` / `resume` |
| **Parar serviço** (pausa e encerra) | `python -m qtrade.cli stop` / `start` |
| Ver o que bloqueia o modo real | `python -m qtrade.cli gate` |

Zerar posições não tem comando: é decisão separada, feita por você. Rode os pregões em ordem, depois do fechamento e antes da abertura seguinte. O diário fica em `state/paper.db`, tabela `journal`.

`research.json` traz, por ativo: `symbol`, `collected_at`, `items` (`source`, `url`, `headline`, `published_at`), `earnings` (`{"status": "not_applicable"}` para ETF, ou `scheduled` com `date`) e `blocking_event`. Sem ele, não há entrada.

## Módulos
`data` coleta e validação · `events` notícias, earnings e macro · `signals` indicadores, regime e setups · `stats` expectativa e incerteza · `risk` limites · `execution` ordens, conciliação e recuperação · `approvals` aprovação humana · `paper` simulador e diário · `backtest` e `research` testes

## Limites
Os tetos ficam em `qtrade/config.py`; a configuração só reduz. Risco por operação de 0,5% (teto 1%), perda diária de 2%, semanal de 4%, drawdown de 10%.

A chave `QTRADE_APPROVAL_KEY` deve ficar só com você. Se o agente tiver acesso a ela ou puder editar o código, a trava deixa de ser independente: mantenha também a aprovação de ordens ligada na Robinhood.

## Limitações do paper
- Executa pela barra diária: sem fila, sem impacto e sem execução parcial.
- Falhas de corretora são cobertas por testes com corretora falsa, não pela Robinhood real.
- A checagem de cotação (idade, spread, divergência) está pronta e testada, mas o paper não a usa: ele confere o preço pela abertura do pregão.
- 4h e 1h têm só a montagem das barras; não participam da decisão. Trailing stop não foi implementado.
- O calendário macro vai até 31/03/2027 e cobre FOMC, CPI e emprego. Fora disso, o sistema não opera.
- Os feriados de 2027 foram preenchidos pela regra usual; confira com a NYSE.

## Revogar acesso
Desconecte a Robinhood em claude.ai → Configurações → Conectores e, no app da Robinhood, remova o agente. Ordens que já estejam na corretora não somem com isso: confira e cancele no app.

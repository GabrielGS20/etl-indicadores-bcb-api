# Guia do projeto — para estudar e defender em entrevista

## 1. O que é este projeto (em 30 segundos)

"É um pipeline ETL que baixa indicadores econômicos (dólar, IPCA, Selic e
desemprego) da API pública do Banco Central, organiza tudo num banco SQLite
normalizado e, a partir dele, faz análises em SQL e gera um relatório visual.
Ele mostra o ciclo completo de uma integração: consumir API, transformar,
carregar, analisar e entregar."

## 2. O que é ETL

- **Extract** — buscar o dado na fonte (aqui, a API REST do BCB);
- **Transform** — limpar e padronizar (tipos certos, datas ordenadas, sem duplicatas);
- **Load** — gravar no destino de forma organizada (aqui, o SQLite).

É o mesmo conceito usado em integrações corporativas (inclusive em plataformas
como Oracle Integration Cloud): a diferença é a ferramenta, não o raciocínio.

## 3. Como a API SGS funciona

- É uma API REST pública do Banco Central, **sem chave e sem autenticação**;
- Cada indicador é uma "série" identificada por um código numérico
  (1 = dólar PTAX, 433 = IPCA, 11 = Selic diária, 24369 = desemprego);
- A URL recebe o código e o período:
  `.../bcdata.sgs.{codigo}/dados?formato=json&dataInicial=01/01/2022&dataFinal=...`;
- A resposta é um JSON simples: lista de `{data, valor}`, com a data em
  formato brasileiro (dd/mm/aaaa) e o valor como texto — por isso a etapa de
  transformação precisa converter os dois.

## 4. Decisões de projeto (e o porquê)

**Por que duas tabelas (`series` + `valores`) e não uma tabela por indicador?**
Porque o modelo normalizado escala: adicionar uma série nova é só cadastrar o
código, sem criar tabela nem mudar código. É o padrão usado em bancos de
séries temporais. O custo é precisar de JOIN/filtro por código nas consultas —
aceitável e até didático.

**Por que `INSERT OR REPLACE` (upsert)?**
Para o ETL ser **idempotente**: rodar duas vezes gera o mesmo banco, sem
duplicar registros. Se o BCB corrigir um valor histórico, a nova carga
simplesmente sobrescreve. A chave primária `(codigo_serie, data)` é quem
garante isso.

**Por que retry com backoff no download?**
APIs públicas falham de vez em quando (timeout, instabilidade). Tentar de novo
após uma espera crescente (2s, 4s) resolve a maioria das falhas transitórias
sem sobrecarregar o servidor. Falha permanente estoura exceção e aparece no log.

**Por que a tabela `etl_execucoes`?**
Auditoria/observabilidade: cada carga registra quando rodou, quantos registros
trouxe e de que período. Em projeto real, é assim que se descobre "desde
quando o dado está errado".

**Como o IPCA acumulado de 12 meses é calculado?**
Multiplicando os fatores mensais: `(1 + i1) × (1 + i2) × ... × (1 + i12) − 1`.
Em SQL, como não existe função "produto", usa-se a identidade matemática
`produto = EXP(SOMA(LN(x)))`. Em Python, o mesmo resultado vem com
`rolling(12).apply(prod)`. O valor calculado (4,82%) bateu com o oficial —
ótima história de validação para contar.

**Como a Selic diária vira taxa anual?**
A série 11 é % **ao dia útil**. A taxa efetiva de um período é a capitalização
composta: `(1 + d1) × (1 + d2) × ... − 1`. Para 12 meses, compõem-se os
últimos 252 dias úteis (convenção do mercado brasileiro). No código, isso é
feito com soma de logaritmos (`log1p` + `rolling(252).sum()` + `exp`), que é
numericamente estável.

**Juro real (Fisher):** `(1 + Selic) / (1 + IPCA) − 1` — não é simplesmente
Selic − IPCA, embora a aproximação seja próxima.

## 5. O que cada arquivo faz

| Arquivo | Papel |
|---|---|
| `src/etl.py` | Extrai da API, transforma com Pandas e carrega no SQLite, com logs |
| `src/analise.py` | Lê o banco, calcula indicadores derivados e monta o `relatorio.html` |
| `sql/consultas.sql` | 6 consultas analíticas comentadas (média móvel, IPCA 12m em SQL, variação mensal, top altas, correlação, desemprego por ano) |
| `data/indicadores.db` | Banco gerado (não versionado — é recriado pelo ETL) |
| `output/relatorio.html` | Relatório final autocontido (abre offline, Plotly embutido) |

## 6. Perguntas prováveis de entrevista — e respostas curtas

**"Por que SQLite e não PostgreSQL?"**
Porque o volume é pequeno e o objetivo é demonstrar modelagem e SQL sem
depender de servidor. O SQL usado é portável; a troca seria só a conexão.

**"Como você garantiria qualidade dos dados?"**
Hoje: tipos forçados, deduplicação e log de contagens por carga. Próximo passo
natural: checagens de faixa (ex.: IPCA mensal entre −1% e 3%) e alerta se uma
série vier vazia ou com buraco de datas.

**"E se a API mudar o formato?"**
A transformação está isolada numa única função (`transformar`), então o ajuste
fica localizado. Em produção, eu adicionaria um teste de contrato da resposta.

**"O pipeline roda sozinho?"**
Pode rodar: é um script único, idempotente, pronto para agendamento
(cron, Task Scheduler ou Airflow). A estrutura já foi pensada para isso.

**"Qual foi o resultado mais interessante da análise?"**
O juro real de ~9% ao ano (Selic efetiva de 14,27% contra IPCA de 4,82%) e a
queda do desemprego de 11,2% para 5,1% no mesmo período — dá para discutir o
cenário macro com os próprios números do projeto.

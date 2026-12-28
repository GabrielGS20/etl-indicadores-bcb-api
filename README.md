# ETL de Indicadores Econômicos — API do Banco Central → Python → SQLite

Projeto de portfólio de **integração de dados ponta a ponta**: um pipeline ETL em
Python que consome a **API REST pública do Banco Central do Brasil (SGS)**,
transforma as séries temporais com **Pandas** e carrega tudo em um banco
**SQLite normalizado**, com consultas analíticas em **SQL** e um relatório
visual gerado com **Plotly**.

## Objetivo

Demonstrar, com dados reais, o ciclo completo de um projeto de integração:

- Consumir uma API REST pública (sem autenticação) com tratamento de erros e retry;
- Transformar e tipar dados de séries temporais (datas, valores, deduplicação);
- Modelar e carregar um banco relacional normalizado (metadados × valores);
- Analisar com SQL moderno (window functions, CTEs, correlação com agregações);
- Entregar um relatório HTML autocontido com os principais indicadores.

## Arquitetura do ETL

```mermaid
flowchart LR
    A["API SGS / BCB<br/>(REST, JSON)"] -->|requests<br/>retry + backoff| B["Extract<br/>src/etl.py"]
    B --> C["Transform (Pandas)<br/>tipos, datas, limpeza"]
    C -->|upsert idempotente| D[("SQLite<br/>series + valores")]
    D --> E["SQL analítico<br/>sql/consultas.sql"]
    D --> F["Análise (Pandas + Plotly)<br/>src/analise.py"]
    F --> G["output/relatorio.html"]
```

## Fonte dos dados

**Sistema Gerenciador de Séries Temporais (SGS) — Banco Central do Brasil**
API pública, gratuita e sem chave de acesso:
`https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados?formato=json`

| Código | Série | Unidade | Periodicidade | Registros (jan/2022 → dez/2026) |
|-------:|-------|---------|---------------|-------------------------------:|
| 1 | Dólar PTAX (venda) | R$/US$ | Diária (dias úteis) | 1.247 |
| 433 | IPCA — variação mensal | % a.m. | Mensal | 59 |
| 11 | Taxa Selic diária | % a.d. | Diária (dias úteis) | 1.246 |
| 24369 | Taxa de desocupação (PNAD Contínua) | % | Mensal (trimestre móvel) | 58 |

Total carregado: **2.610 registros**. Documentação da API:
<https://dadosabertos.bcb.gov.br/dataset/dados-abertos-sgs>

## Tecnologias

- **Python 3** — linguagem do pipeline
- **requests** — consumo da API REST (com retry e backoff)
- **Pandas** — transformação e cálculos derivados
- **SQLite (sqlite3)** — banco relacional embarcado, sem servidor
- **SQL** — consultas analíticas (window functions, CTEs, funções matemáticas)
- **Plotly** — gráficos e relatório HTML autocontido

## Modelo de dados

Duas tabelas principais (metadados separados dos valores — modelo normalizado,
que escala para centenas de séries sem criar uma tabela por indicador):

- `series` — catálogo: código, nome, unidade, periodicidade, fonte;
- `valores` — fatos: `(codigo_serie, data, valor)`, com PK composta e FK para `series`;
- `etl_execucoes` — auditoria de cada carga (quando, quantos registros, período).

## Estrutura do projeto

```
projeto-integracao-api-etl/
├── README.md
├── requirements.txt
├── data/                  # indicadores.db (gerado, fora do Git)
├── sql/
│   └── consultas.sql      # 6 consultas analíticas comentadas
├── src/
│   ├── etl.py             # Extract -> Transform -> Load
│   └── analise.py         # Indicadores derivados + relatório HTML
├── tests/
│   └── test_etl.py        # Testes unitários + smoke test (sem API ao vivo)
└── output/                # relatorio.html (gerado, fora do Git)
```

## Como rodar

Pré-requisito: Python 3.10+ e acesso à internet (para a API do BCB).

```bash
pip install -r requirements.txt

# 1. Extrair, transformar e carregar (cria data/indicadores.db)
python src/etl.py

# 2. Analisar e gerar o relatório (cria output/relatorio.html)
python src/analise.py

# 3. Abrir output/relatorio.html no navegador
```

O ETL é **idempotente**: rodar de novo atualiza os mesmos registros
(`INSERT OR REPLACE`), sem duplicar dados.

## Testes

Testes unitários das funções de transformação e um smoke test do pipeline
(Transform → Load em SQLite em memória, com amostra fixa — sem chamar a API):

```bash
python -m unittest discover -s tests -v
```

## Principais resultados (jan/2022 – dez/2026)

- **Dólar quase estável nas pontas, mas com forte oscilação no caminho:**
  saiu de R$ 5,63 e fechou em R$ 5,68 (+0,8%), porém variou entre
  **R$ 4,62 (abr/2022)** e **R$ 6,21 (jan/2025)**. A maior alta mensal foi em
  **junho/2022: +10,77%**. A média anual subiu de R$ 5,17 (2022) para
  R$ 5,59 (2025).
- **Inflação sob controle no fim do período:** o IPCA acumulado em 12 meses
  (calculado pelo produto dos fatores mensais) fechou em **4,82%** —
  valor idêntico ao divulgado oficialmente pelo BCB, o que valida o cálculo.
  O pico dentro da janela foi 5,78% (dez/2022) e o mínimo, 3,16% (jun/2023).
- **Juro real elevado:** a Selic efetiva dos últimos 12 meses ficou em
  **14,27% a.a.**, contra IPCA de 4,82% — juro real aproximado de **9,0% a.a.**
  A correlação contemporânea entre Selic mensal e IPCA mensal foi de
  **-0,30**, compatível com o fato de a política monetária reagir à inflação
  com defasagem (a Selic sobe *depois* que a inflação acelera).
- **Mercado de trabalho em melhora contínua:** a desocupação caiu de
  **11,2% para 5,1%** no período; a média anual recuou de 9,51% (2022) para
  6,92% (2024), mantendo a trajetória de queda.

## Consultas SQL disponíveis

`sql/consultas.sql` traz 6 consultas comentadas, todas executáveis no banco gerado:

1. Dólar com média móvel de 30 dias úteis (window function);
2. IPCA acumulado em 12 meses calculado em SQL (`EXP(SOMA(LN))`);
3. Variação mensal do dólar (fim de mês, com `LAG`);
4. Top 10 meses de maior alta do dólar;
5. Selic × IPCA mensal, juro real de Fisher e correlação de Pearson só com agregações;
6. Desemprego: média, mínima e máxima por ano.

## Próximos passos

- Agendar a execução (cron/Airflow) para atualização incremental diária;
- Adicionar testes de qualidade de dados (faixas esperadas, ausência de buracos);
- Migrar a camada de carga para PostgreSQL mantendo o mesmo SQL analítico;
- Incluir novas séries (PIB, crédito, câmbio euro) só cadastrando o código no ETL.

---

*Projeto desenvolvido para fins de estudo e portfólio, com dados públicos do
Banco Central do Brasil.*

# Resumo para o currículo

**Título sugerido do projeto:**
ETL de Indicadores Econômicos — Integração via API REST do Banco Central (Python + SQL)

**Bullets (copiar/adaptar para o currículo e o LinkedIn):**

- Desenvolvi pipeline ETL completo em Python (requests + Pandas) que consome a API REST pública do Banco Central (SGS), extraindo 4 séries econômicas (dólar PTAX, IPCA, Selic e desemprego) — 2.610 registros de 2022 a 2026 — com tratamento de erros, retry com backoff e carga idempotente.
- Modelei banco SQLite normalizado (catálogo de séries × tabela de valores, com chaves primárias/estrangeiras e tabela de auditoria de cargas) e escrevi consultas analíticas em SQL com window functions, CTEs e cálculo de correlação de Pearson apenas com agregações.
- Implementei cálculos financeiros derivados — IPCA acumulado em 12 meses, Selic efetiva capitalizada em 252 dias úteis e juro real pela fórmula de Fisher — validando o IPCA calculado contra o valor oficial divulgado (4,82%).
- Gerei relatório HTML autocontido com Plotly (KPIs e 4 gráficos) a partir do banco, documentando arquitetura, decisões e resultados em README técnico no GitHub.

**Competências evidenciadas:** Integração de sistemas via API REST · Python (requests, Pandas) · ETL · SQL avançado · Modelagem de dados · SQLite · Visualização de dados (Plotly) · Documentação técnica

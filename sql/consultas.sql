-- ========================================================================== --
-- Consultas analíticas sobre o banco indicadores.db (SQLite)
-- Gerado por src/etl.py a partir da API SGS do Banco Central do Brasil.
--
-- Códigos das séries: 1 = Dólar PTAX | 433 = IPCA mensal
--                     11 = Selic diária | 24369 = Desocupação (PNAD)
-- ========================================================================== --


-- -------------------------------------------------------------------------- --
-- Consulta 1: Dólar com média móvel de 30 dias úteis (window function)
-- Suaviza a série diária e evidencia a tendência da taxa de câmbio.
-- -------------------------------------------------------------------------- --
SELECT
    data,
    valor AS dolar,
    ROUND(AVG(valor) OVER (
        ORDER BY data
        ROWS BETWEEN 29 PRECEDING AND CURRENT ROW
    ), 4) AS media_movel_30d
FROM valores
WHERE codigo_serie = 1
ORDER BY data DESC
LIMIT 30;


-- -------------------------------------------------------------------------- --
-- Consulta 2: IPCA acumulado em 12 meses, CALCULADO a partir do IPCA mensal
-- O acumulado é o produto de (1 + i) dos últimos 12 meses. Como o SQLite não
-- tem PRODUCT(), usa-se a identidade: produto = EXP(SOMA(LN(x))).
-- -------------------------------------------------------------------------- --
SELECT
    data,
    valor AS ipca_mes,
    ROUND((
        EXP(SUM(LN(1 + valor / 100.0)) OVER (
            ORDER BY data
            ROWS BETWEEN 11 PRECEDING AND CURRENT ROW
        )) - 1
    ) * 100, 2) AS ipca_acumulado_12m
FROM valores
WHERE codigo_serie = 433
ORDER BY data DESC
LIMIT 24;


-- -------------------------------------------------------------------------- --
-- Consulta 3: Variação mensal do dólar (última cotação de cada mês, com LAG)
-- -------------------------------------------------------------------------- --
WITH dolar_fim_mes AS (
    SELECT
        substr(data, 1, 7) AS mes,
        MAX(data) AS ultimo_dia,
        (SELECT valor FROM valores v2
          WHERE v2.codigo_serie = 1
            AND substr(v2.data, 1, 7) = substr(v.data, 1, 7)
          ORDER BY v2.data DESC LIMIT 1) AS dolar_fim_mes
    FROM valores v
    WHERE codigo_serie = 1
    GROUP BY mes
)
SELECT
    mes,
    dolar_fim_mes,
    ROUND(
        (dolar_fim_mes / LAG(dolar_fim_mes) OVER (ORDER BY mes) - 1) * 100,
        2
    ) AS variacao_mensal_pct
FROM dolar_fim_mes
ORDER BY mes DESC
LIMIT 24;


-- -------------------------------------------------------------------------- --
-- Consulta 4: Os 10 meses de maior ALTA do dólar no período
-- (mesma base da Consulta 3, ordenada pela variação)
-- -------------------------------------------------------------------------- --
WITH dolar_fim_mes AS (
    SELECT
        substr(data, 1, 7) AS mes,
        (SELECT valor FROM valores v2
          WHERE v2.codigo_serie = 1
            AND substr(v2.data, 1, 7) = substr(v.data, 1, 7)
          ORDER BY v2.data DESC LIMIT 1) AS dolar_fim_mes
    FROM valores v
    WHERE codigo_serie = 1
    GROUP BY mes
),
com_variacao AS (
    SELECT
        mes,
        dolar_fim_mes,
        (dolar_fim_mes / LAG(dolar_fim_mes) OVER (ORDER BY mes) - 1) * 100
            AS variacao_mensal_pct
    FROM dolar_fim_mes
)
SELECT mes, dolar_fim_mes, ROUND(variacao_mensal_pct, 2) AS variacao_pct
FROM com_variacao
WHERE variacao_mensal_pct IS NOT NULL
ORDER BY variacao_mensal_pct DESC
LIMIT 10;


-- -------------------------------------------------------------------------- --
-- Consulta 5: Selic x IPCA (mensal) e correlação de Pearson entre as séries
-- A Selic diária (% a.d.) é capitalizada dentro do mês:
--   selic_mes = EXP(SOMA(LN(1 + taxa_dia))) - 1
-- O juro real mensal usa a fórmula de Fisher: (1 + selic) / (1 + ipca) - 1.
-- A correlação é calculada só com agregações (somas e contagem).
-- -------------------------------------------------------------------------- --
WITH selic_mensal AS (
    SELECT
        substr(data, 1, 7) AS mes,
        (EXP(SUM(LN(1 + valor / 100.0))) - 1) * 100 AS selic_mes_pct
    FROM valores
    WHERE codigo_serie = 11
    GROUP BY mes
),
ipca_mensal AS (
    SELECT substr(data, 1, 7) AS mes, valor AS ipca_mes_pct
    FROM valores
    WHERE codigo_serie = 433
),
pares AS (
    SELECT s.mes, s.selic_mes_pct, i.ipca_mes_pct
    FROM selic_mensal s
    JOIN ipca_mensal i ON i.mes = s.mes
)
SELECT
    COUNT(*) AS meses_comparados,
    ROUND(AVG(selic_mes_pct), 3) AS selic_media_mensal_pct,
    ROUND(AVG(ipca_mes_pct), 3) AS ipca_medio_mensal_pct,
    ROUND(AVG((1 + selic_mes_pct / 100.0) / (1 + ipca_mes_pct / 100.0) - 1) * 100, 3)
        AS juro_real_medio_mensal_pct,
    ROUND(
        (COUNT(*) * SUM(selic_mes_pct * ipca_mes_pct)
            - SUM(selic_mes_pct) * SUM(ipca_mes_pct))
        / (SQRT(COUNT(*) * SUM(selic_mes_pct * selic_mes_pct)
                - SUM(selic_mes_pct) * SUM(selic_mes_pct))
           * SQRT(COUNT(*) * SUM(ipca_mes_pct * ipca_mes_pct)
                - SUM(ipca_mes_pct) * SUM(ipca_mes_pct))),
        3
    ) AS correlacao_pearson_selic_ipca
FROM pares;


-- -------------------------------------------------------------------------- --
-- Consulta 6: Desemprego (PNAD) — média anual e variação no período
-- -------------------------------------------------------------------------- --
SELECT
    substr(data, 1, 4) AS ano,
    COUNT(*) AS observacoes,
    ROUND(AVG(valor), 2) AS taxa_media_pct,
    ROUND(MIN(valor), 1) AS minima_pct,
    ROUND(MAX(valor), 1) AS maxima_pct
FROM valores
WHERE codigo_serie = 24369
GROUP BY ano
ORDER BY ano;

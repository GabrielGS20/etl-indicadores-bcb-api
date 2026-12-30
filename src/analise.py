"""
Análise dos indicadores econômicos e geração do relatório HTML.

Lê o banco SQLite criado por src/etl.py, calcula indicadores derivados
(IPCA acumulado em 12 meses, Selic efetiva em 12 meses, médias móveis)
e gera um relatório autocontido em output/relatorio.html usando Plotly.

Uso:
    python src/analise.py
"""

import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

BASE_DIR = Path(__file__).resolve().parents[1]
DB_PATH = BASE_DIR / "data" / "indicadores.db"
SAIDA = BASE_DIR / "output" / "relatorio.html"

COD_DOLAR, COD_IPCA, COD_SELIC, COD_DESEMPREGO = 1, 433, 11, 24369


def carregar_serie(conn: sqlite3.Connection, codigo: int) -> pd.DataFrame:
    df = pd.read_sql_query(
        "SELECT data, valor FROM valores WHERE codigo_serie = ? ORDER BY data",
        conn,
        params=(codigo,),
        parse_dates=["data"],
    )
    return df


def main() -> None:
    if not DB_PATH.exists():
        raise SystemExit("Banco não encontrado. Rode antes: python src/etl.py")

    with sqlite3.connect(DB_PATH) as conn:
        dolar = carregar_serie(conn, COD_DOLAR)
        ipca = carregar_serie(conn, COD_IPCA)
        selic = carregar_serie(conn, COD_SELIC)
        desemprego = carregar_serie(conn, COD_DESEMPREGO)

    # ------------------------------------------------------------------ #
    # Indicadores derivados
    # ------------------------------------------------------------------ #
    dolar["mm30"] = dolar["valor"].rolling(30).mean()

    # IPCA acumulado em 12 meses: produto de (1 + i) dos últimos 12 meses
    ipca["acum_12m"] = (
        (1 + ipca["valor"] / 100).rolling(12).apply(np.prod, raw=True) - 1
    ) * 100

    # Selic efetiva em 12 meses: capitalização composta dos últimos
    # 252 dias úteis da taxa diária (EXP(SOMA(LN)) via soma de logs)
    selic["fator_log"] = np.log1p(selic["valor"] / 100)
    selic["efetiva_12m"] = (
        np.exp(selic["fator_log"].rolling(252).sum()) - 1
    ) * 100
    selic_mensal = (
        selic.set_index("data")["efetiva_12m"]
        .resample("ME")  # último valor de cada mês (alias "M" removido no pandas 3)
        .last()
        .dropna()
        .reset_index()
    )

    # ------------------------------------------------------------------ #
    # KPIs do relatório
    # ------------------------------------------------------------------ #
    dolar_atual = dolar["valor"].iloc[-1]
    dolar_inicio = dolar["valor"].iloc[0]
    var_dolar = (dolar_atual / dolar_inicio - 1) * 100
    ipca_12m_atual = ipca["acum_12m"].iloc[-1]
    selic_atual = selic["efetiva_12m"].iloc[-1]
    desemp_atual = desemprego["valor"].iloc[-1]
    desemp_inicio = desemprego["valor"].iloc[0]

    print("=== Resumo da análise ===")
    print(f"Dólar: R$ {dolar_inicio:.4f} -> R$ {dolar_atual:.4f} "
          f"({var_dolar:+.1f}% no período)")
    print(f"IPCA acumulado 12m (último): {ipca_12m_atual:.2f}%")
    print(f"Selic efetiva 12m (última): {selic_atual:.2f}% a.a.")
    print(f"Juro real aprox. (Selic 12m x IPCA 12m): "
          f"{((1 + selic_atual / 100) / (1 + ipca_12m_atual / 100) - 1) * 100:.2f}%")
    print(f"Desemprego: {desemp_inicio:.1f}% -> {desemp_atual:.1f}%")

    # ------------------------------------------------------------------ #
    # Gráficos
    # ------------------------------------------------------------------ #
    fig = make_subplots(
        rows=2, cols=2,
        subplot_titles=(
            "Dólar PTAX (R$/US$) e média móvel de 30 dias",
            "IPCA acumulado em 12 meses (%)",
            "Selic efetiva 12m x IPCA 12m (% a.a.)",
            "Taxa de desocupação - PNAD Contínua (%)",
        ),
        vertical_spacing=0.14,
        horizontal_spacing=0.08,
    )

    fig.add_trace(go.Scatter(x=dolar["data"], y=dolar["valor"], name="Dólar",
                             line=dict(color="#8ab4f8", width=1)), row=1, col=1)
    fig.add_trace(go.Scatter(x=dolar["data"], y=dolar["mm30"],
                             name="Média móvel 30d",
                             line=dict(color="#174EA6", width=2)), row=1, col=1)

    fig.add_trace(go.Scatter(x=ipca["data"], y=ipca["acum_12m"], name="IPCA 12m",
                             line=dict(color="#D93025", width=2),
                             fill="tozeroy"), row=1, col=2)

    fig.add_trace(go.Scatter(x=selic_mensal["data"], y=selic_mensal["efetiva_12m"],
                             name="Selic efetiva 12m",
                             line=dict(color="#188038", width=2)), row=2, col=1)
    fig.add_trace(go.Scatter(x=ipca["data"], y=ipca["acum_12m"], name="IPCA 12m",
                             line=dict(color="#D93025", width=2)), row=2, col=1)

    fig.add_trace(go.Scatter(x=desemprego["data"], y=desemprego["valor"],
                             name="Desocupação",
                             line=dict(color="#9334E6", width=2),
                             fill="tozeroy"), row=2, col=2)

    fig.update_layout(
        height=820,
        showlegend=False,
        template="plotly_white",
        margin=dict(l=50, r=30, t=70, b=40),
    )

    kpis = f"""
    <div style="display:flex;gap:12px;flex-wrap:wrap;margin:18px 0;">
      {_card("Dólar PTAX (atual)", f"R$ {dolar_atual:.2f}",
             f"{var_dolar:+.1f}% desde jan/2022")}
      {_card("IPCA acumulado 12m", f"{ipca_12m_atual:.2f}%",
             "calculado do IPCA mensal")}
      {_card("Selic efetiva 12m", f"{selic_atual:.2f}% a.a.",
             "capitalização de 252 dias úteis")}
      {_card("Desocupação (PNAD)", f"{desemp_atual:.1f}%",
             f"era {desemp_inicio:.1f}% em jan/2022")}
    </div>
    """

    html = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<title>Relatório de Indicadores Econômicos - BCB</title>
<style>
  body {{ font-family: Arial, Helvetica, sans-serif; margin: 32px auto;
         max-width: 1080px; color: #202124; padding: 0 16px; }}
  h1 {{ font-size: 24px; margin-bottom: 4px; }}
  p.sub {{ color: #5f6368; margin-top: 0; }}
</style>
</head>
<body>
<h1>Indicadores Econômicos do Brasil (2022-2026)</h1>
<p class="sub">Fonte: API SGS do Banco Central do Brasil &middot;
Pipeline ETL em Python (requests + Pandas) &rarr; SQLite &rarr; Plotly.
Período: janeiro/2022 até o dado mais recente de cada série.</p>
{kpis}
{fig.to_html(full_html=False, include_plotlyjs=True)}
<p class="sub">Notas: IPCA acumulado em 12 meses calculado pelo produto dos
fatores mensais. Selic efetiva em 12 meses calculada pela capitalização
composta da taxa diária sobre 252 dias úteis. Desocupação é a taxa do
trimestre móvel encerrado no mês de referência (PNAD Contínua/IBGE,
distribuída pelo BCB).</p>
</body>
</html>
"""

    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    SAIDA.write_text(html, encoding="utf-8")
    print(f"\nRelatório gerado em: {SAIDA} ({SAIDA.stat().st_size / 1e6:.1f} MB)")


def _card(titulo: str, valor: str, detalhe: str) -> str:
    return (
        '<div style="border:1px solid #dadce0;border-radius:10px;'
        'padding:12px 18px;min-width:180px;">'
        f'<div style="font-size:12px;color:#5f6368;">{titulo}</div>'
        f'<div style="font-size:24px;font-weight:bold;">{valor}</div>'
        f'<div style="font-size:12px;color:#5f6368;">{detalhe}</div></div>'
    )


if __name__ == "__main__":
    main()

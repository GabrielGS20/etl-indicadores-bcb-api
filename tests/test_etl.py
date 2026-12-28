"""
Testes unitários e smoke test do ETL de indicadores do BCB.

Cobrem as funções puras de transformação (`transformar`) e um smoke
test do pipeline Transform -> Load usando um banco SQLite em memória
e uma amostra pequena e fixa — sem depender da API SGS ao vivo.

Como rodar (a partir da raiz do projeto):
    python -m unittest discover -s tests -v
"""

import sqlite3
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import etl  # noqa: E402


# Amostra no formato bruto da API SGS: data dd/mm/aaaa e valor como texto.
AMOSTRA_IPCA = [
    {"data": "01/03/2022", "valor": "1.01"},
    {"data": "01/01/2022", "valor": "0.54"},
    {"data": "01/02/2022", "valor": "1.01"},
]


class TestTransformar(unittest.TestCase):
    def test_converte_tipos_e_ordena_por_data(self):
        df = etl.transformar(433, AMOSTRA_IPCA)
        self.assertEqual(list(df["codigo_serie"]), [433, 433, 433])
        self.assertEqual(
            list(df["data"]),
            [date(2022, 1, 1), date(2022, 2, 1), date(2022, 3, 1)],
        )
        self.assertEqual(list(df["valor"]), [0.54, 1.01, 1.01])
        self.assertTrue(all(isinstance(v, float) for v in df["valor"]))

    def test_remove_duplicatas_pela_data(self):
        registros = AMOSTRA_IPCA + [{"data": "01/02/2022", "valor": "9.99"}]
        df = etl.transformar(433, registros)
        self.assertEqual(len(df), 3)
        # drop_duplicates mantém a primeira ocorrência da data
        fev = df[df["data"] == date(2022, 2, 1)]["valor"].iloc[0]
        self.assertEqual(fev, 1.01)

    def test_descarta_valor_nao_numerico(self):
        registros = AMOSTRA_IPCA + [{"data": "01/04/2022", "valor": ""}]
        df = etl.transformar(433, registros)
        self.assertEqual(len(df), 3)
        self.assertFalse(df["valor"].isna().any())


class TestPipelineSmoke(unittest.TestCase):
    """Smoke test: transforma a amostra e carrega num SQLite em memória."""

    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.executescript(etl.SCHEMA)
        self.df = etl.transformar(433, AMOSTRA_IPCA)

    def tearDown(self):
        self.conn.close()

    def test_carregar_grava_series_e_valores(self):
        n = etl.carregar(self.conn, 433, self.df)
        self.assertEqual(n, 3)

        series = self.conn.execute(
            "SELECT nome, unidade FROM series WHERE codigo = 433"
        ).fetchone()
        self.assertEqual(series, ("IPCA - variação mensal", "% a.m."))

        total, soma = self.conn.execute(
            "SELECT COUNT(*), ROUND(SUM(valor), 2) FROM valores"
            " WHERE codigo_serie = 433"
        ).fetchone()
        self.assertEqual(total, 3)
        self.assertEqual(soma, 2.56)

        execucoes = self.conn.execute(
            "SELECT registros, periodo_inicio, periodo_fim"
            " FROM etl_execucoes WHERE codigo_serie = 433"
        ).fetchall()
        self.assertEqual(execucoes, [(3, "2022-01-01", "2022-03-01")])

    def test_carregar_e_idempotente_nos_valores(self):
        etl.carregar(self.conn, 433, self.df)
        etl.carregar(self.conn, 433, self.df)
        total = self.conn.execute(
            "SELECT COUNT(*) FROM valores WHERE codigo_serie = 433"
        ).fetchone()[0]
        # Upsert pela PK (codigo_serie, data): recarregar não duplica.
        self.assertEqual(total, 3)


if __name__ == "__main__":
    unittest.main()

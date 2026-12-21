"""
ETL de indicadores econômicos do Banco Central do Brasil.

Extrai séries temporais da API pública SGS/BCB (sem autenticação),
transforma os dados com Pandas e carrega em um banco SQLite normalizado.

Uso:
    python src/etl.py

O período extraído é configurável pelas variáveis DATA_INICIAL / DATA_FINAL
abaixo. Por padrão, baixa do início de 2022 até hoje.
"""

import logging
import sqlite3
import time
from datetime import date
from pathlib import Path

import pandas as pd
import requests

# --------------------------------------------------------------------------- #
# Configuração
# --------------------------------------------------------------------------- #

BASE_DIR = Path(__file__).resolve().parents[1]
DB_PATH = BASE_DIR / "data" / "indicadores.db"

API_URL = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados"

DATA_INICIAL = date(2022, 1, 1)
DATA_FINAL = date.today()

# Séries do Sistema Gerenciador de Séries Temporais (SGS) do BCB.
# codigo -> metadados da série
SERIES = {
    1: {
        "nome": "Dólar PTAX (venda)",
        "unidade": "R$/US$",
        "periodicidade": "Diária (dias úteis)",
    },
    433: {
        "nome": "IPCA - variação mensal",
        "unidade": "% a.m.",
        "periodicidade": "Mensal",
    },
    11: {
        "nome": "Taxa Selic diária",
        "unidade": "% a.d.",
        "periodicidade": "Diária (dias úteis)",
    },
    24369: {
        "nome": "Taxa de desocupação (PNAD Contínua)",
        "unidade": "%",
        "periodicidade": "Mensal (trimestre móvel)",
    },
}

MAX_TENTATIVAS = 3
TIMEOUT = 60  # segundos

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("etl")


# --------------------------------------------------------------------------- #
# Extract
# --------------------------------------------------------------------------- #

def extrair_serie(codigo: int, data_inicial: date, data_final: date) -> list[dict]:
    """Baixa uma série da API SGS com retry simples e backoff."""
    url = API_URL.format(codigo=codigo)
    params = {
        "formato": "json",
        "dataInicial": data_inicial.strftime("%d/%m/%Y"),
        "dataFinal": data_final.strftime("%d/%m/%Y"),
    }
    for tentativa in range(1, MAX_TENTATIVAS + 1):
        try:
            resp = requests.get(url, params=params, timeout=TIMEOUT)
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as exc:
            log.warning(
                "Série %s: tentativa %d/%d falhou (%s)",
                codigo, tentativa, MAX_TENTATIVAS, exc,
            )
            if tentativa == MAX_TENTATIVAS:
                raise
            time.sleep(2 * tentativa)  # backoff: 2s, 4s
    return []


# --------------------------------------------------------------------------- #
# Transform
# --------------------------------------------------------------------------- #

def transformar(codigo: int, registros: list[dict]) -> pd.DataFrame:
    """Converte o JSON da API em DataFrame limpo: data (date) e valor (float)."""
    df = pd.DataFrame(registros)
    df["data"] = pd.to_datetime(df["data"], format="%d/%m/%Y").dt.date
    df["valor"] = pd.to_numeric(df["valor"], errors="coerce")
    df = (
        df.dropna(subset=["valor"])
        .drop_duplicates(subset=["data"])
        .sort_values("data")
        .reset_index(drop=True)
    )
    df.insert(0, "codigo_serie", codigo)
    return df[["codigo_serie", "data", "valor"]]


# --------------------------------------------------------------------------- #
# Load
# --------------------------------------------------------------------------- #

SCHEMA = """
CREATE TABLE IF NOT EXISTS series (
    codigo        INTEGER PRIMARY KEY,
    nome          TEXT NOT NULL,
    unidade       TEXT NOT NULL,
    periodicidade TEXT NOT NULL,
    fonte         TEXT NOT NULL DEFAULT 'API SGS - Banco Central do Brasil'
);

CREATE TABLE IF NOT EXISTS valores (
    codigo_serie INTEGER NOT NULL REFERENCES series (codigo),
    data         TEXT NOT NULL,          -- ISO 8601 (AAAA-MM-DD)
    valor        REAL NOT NULL,
    PRIMARY KEY (codigo_serie, data)
);

CREATE TABLE IF NOT EXISTS etl_execucoes (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    executado_em   TEXT NOT NULL,        -- ISO 8601 com hora
    codigo_serie   INTEGER NOT NULL,
    registros      INTEGER NOT NULL,
    periodo_inicio TEXT NOT NULL,
    periodo_fim    TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_valores_data ON valores (data);
"""


def carregar(conn: sqlite3.Connection, codigo: int, df: pd.DataFrame) -> int:
    """Insere os valores com upsert (idempotente) e registra a execução."""
    meta = SERIES[codigo]
    conn.execute(
        "INSERT OR REPLACE INTO series (codigo, nome, unidade, periodicidade)"
        " VALUES (?, ?, ?, ?)",
        (codigo, meta["nome"], meta["unidade"], meta["periodicidade"]),
    )
    registros = [
        (int(row.codigo_serie), row.data.isoformat(), float(row.valor))
        for row in df.itertuples()
    ]
    conn.executemany(
        "INSERT OR REPLACE INTO valores (codigo_serie, data, valor)"
        " VALUES (?, ?, ?)",
        registros,
    )
    conn.execute(
        "INSERT INTO etl_execucoes"
        " (executado_em, codigo_serie, registros, periodo_inicio, periodo_fim)"
        " VALUES (datetime('now', 'localtime'), ?, ?, ?, ?)",
        (
            codigo,
            len(registros),
            df["data"].min().isoformat(),
            df["data"].max().isoformat(),
        ),
    )
    return len(registros)


# --------------------------------------------------------------------------- #
# Pipeline
# --------------------------------------------------------------------------- #

def main() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    log.info("Iniciando ETL | período: %s a %s", DATA_INICIAL, DATA_FINAL)
    log.info("Banco de destino: %s", DB_PATH)

    total = 0
    with sqlite3.connect(DB_PATH) as conn:
        conn.executescript(SCHEMA)
        for codigo in SERIES:
            bruto = extrair_serie(codigo, DATA_INICIAL, DATA_FINAL)
            df = transformar(codigo, bruto)
            n = carregar(conn, codigo, df)
            total += n
            log.info(
                "Série %s (%s): %d registros carregados (%s a %s)",
                codigo, SERIES[codigo]["nome"], n, df["data"].min(), df["data"].max(),
            )
        conn.commit()

    log.info("ETL concluído: %d registros no total.", total)


if __name__ == "__main__":
    main()

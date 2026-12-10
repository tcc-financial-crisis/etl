"""Data de publicação e último mês de referência de cada série no FRED.

Usa a API JSON (`api.stlouisfed.org`), não o HTML: o host
`fred.stlouisfed.org` não responde de dentro da AWS (testado em 10/12/2026 —
timeout em 20 s, enquanto `example.com` responde em 0,4 s).

`/fred/series` devolve, numa chamada só, os dois campos que o corte precisa:
  last_updated     -> data de publicação
  observation_end  -> fim do período observado (último mês publicado)

O corte da pipeline é o menor mês de referência entre as séries: se uma delas
estiver atrasada, incluir os meses seguintes produziria linhas nulas no fim.
"""

from __future__ import annotations

import os
import time
from datetime import date
from pathlib import Path

import requests

API = "https://api.stlouisfed.org/fred/series"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; tcc-crisis-etl)"}
ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


def ler_env(caminho: Path = ENV_FILE) -> dict:
    """Leitura minima de KEY=VALUE; evita python-dotenv no layer da Lambda."""
    valores = {}
    if not caminho.exists():
        return valores
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        chave, _, valor = linha.partition("=")
        valores[chave.strip()] = valor.strip().strip("'\"")
    return valores


def api_key() -> str:
    chave = os.getenv("FRED_API_KEY") or ler_env().get("FRED_API_KEY")
    if not chave:
        raise RuntimeError(
            "FRED_API_KEY nao definida: use a variavel de ambiente ou etl/.env"
        )
    return chave


def parse_series(payload: dict, series: str) -> dict:
    """Extrai release e último mês de referência do JSON de /fred/series."""
    try:
        item = payload["seriess"][0]
        publicado = item["last_updated"][:10]
        observado = item["observation_end"][:10]
    except (KeyError, IndexError, TypeError) as erro:
        raise ValueError(
            f"{series}: resposta inesperada da API do FRED ({erro}). "
            "O corte nao pode ser inferido."
        ) from erro
    return {
        "series": series,
        "released": date.fromisoformat(publicado),
        "last_observation": date.fromisoformat(observado),
    }


def fetch_series(series: str, timeout: int = 30, tentativas: int = 2) -> dict:
    for i in range(tentativas):
        try:
            res = requests.get(
                API,
                params={"series_id": series, "api_key": api_key(), "file_type": "json"},
                headers=HEADERS,
                timeout=timeout,
            )
            res.raise_for_status()
            return parse_series(res.json(), series)
        except requests.RequestException:
            if i == tentativas - 1:
                raise
            time.sleep(1)


def smallest_month(infos: list) -> date:
    """Primeiro dia do menor ultimo mes de referencia entre as series."""
    return min(i["last_observation"].replace(day=1) for i in infos)


def cutoff(series_ids) -> tuple[date, list]:
    """Corte da pipeline e a evidencia de cada serie (release e referencia)."""
    infos = [fetch_series(s) for s in series_ids]
    return smallest_month(infos), infos

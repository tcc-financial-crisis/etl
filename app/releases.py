"""Data de publicacao e ultimo mes de referencia de cada serie no FRED.

O CSV (`fredgraph.csv`) traz so `observation_date,value`; a data de publicacao
nao esta nele. A pagina da serie traz os dois campos que faltam, em metadata:

    <meta name="citation_date" content="2026-11-10">    # publicacao
    <input type="hidden" id="coed" value="2026-10-01">  # fim do periodo observado

O corte da pipeline e o menor mes de referencia entre as series: se uma delas
estiver atrasada, incluir os meses seguintes produziria linhas nulas no fim.
Se o HTML mudar de layout, o parse falha alto em vez de adivinhar o mes.
"""

from __future__ import annotations

import re
from datetime import date

import requests

PAGE = "https://fred.stlouisfed.org/series/{}"
RELEASE_RE = re.compile(r'citation_date"\s+content="(\d{4}-\d{2}-\d{2})"')
OBSERVATION_RE = re.compile(r'id="coed"\s+value="(\d{4}-\d{2}-\d{2})"')
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; tcc-crisis-etl)"}


def parse_page(html: str, series: str) -> dict:
    release = RELEASE_RE.search(html)
    observed = OBSERVATION_RE.search(html)
    if not release or not observed:
        raise ValueError(
            f"{series}: citation_date/coed ausentes na pagina do FRED "
            "(layout mudou?). O corte nao pode ser inferido."
        )
    return {
        "series": series,
        "released": date.fromisoformat(release.group(1)),
        "last_observation": date.fromisoformat(observed.group(1)),
    }


def fetch_series(series: str, timeout: int = 30) -> dict:
    res = requests.get(PAGE.format(series), headers=HEADERS, timeout=timeout)
    res.raise_for_status()
    return parse_page(res.text, series)


def smallest_month(infos: list) -> date:
    """Primeiro dia do menor ultimo mes de referencia entre as series."""
    return min(i["last_observation"].replace(day=1) for i in infos)


def cutoff(series_ids) -> tuple[date, list]:
    """Corte da pipeline e a evidencia de cada serie (release e referencia)."""
    infos = [fetch_series(s) for s in series_ids]
    return smallest_month(infos), infos

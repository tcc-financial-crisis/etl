from datetime import date

import pytest

from app.releases import parse_page, smallest_month

PAGINA = """
        <meta name="citation_date" content="2026-11-10">
        <input type="hidden" id="coed" value="2026-10-01">
"""


def test_parse_page():
    assert parse_page(PAGINA, "CPIAUCSL") == {
        "series": "CPIAUCSL",
        "released": date(2026, 11, 10),
        "last_observation": date(2026, 10, 1),
    }


def test_parse_page_sem_campo_falha():
    with pytest.raises(ValueError, match="coed"):
        parse_page('<meta name="citation_date" content="2026-11-10">', "X")
    with pytest.raises(ValueError, match="citation_date"):
        parse_page('<input type="hidden" id="coed" value="2026-10-01">', "X")


def test_corte_e_o_menor_mes_de_referencia():
    infos = [
        {"series": "AAA10Y", "released": date(2026, 11, 3), "last_observation": date(2026, 11, 16)},
        {"series": "CPIAUCSL", "released": date(2026, 11, 10), "last_observation": date(2026, 10, 1)},
        {"series": "REAINTRATREARAT10Y", "released": date(2026, 10, 30), "last_observation": date(2026, 11, 1)},
    ]
    # AAA10Y e REAINTRAT ja tem novembro; CPIAUCSL para em outubro -> corte 2026-10.
    assert smallest_month(infos) == date(2026, 10, 1)

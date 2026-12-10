from datetime import date

import pytest

from app.releases import api_key, ler_env, parse_series, smallest_month

RESPOSTA = {
    "realtimes": {},
    "seriess": [
        {
            "id": "CPIAUCSL",
            "observation_start": "1947-01-01",
            "observation_end": "2026-10-01",
            "last_updated": "2026-11-10 08:12:05-06",
        }
    ],
}


def test_parse_series():
    assert parse_series(RESPOSTA, "CPIAUCSL") == {
        "series": "CPIAUCSL",
        "released": date(2026, 11, 10),
        "last_observation": date(2026, 10, 1),
    }


def test_parse_series_resposta_invalida():
    with pytest.raises(ValueError, match="CPIAUCSL"):
        parse_series({"seriess": []}, "CPIAUCSL")


def test_api_key_ausente(monkeypatch):
    monkeypatch.delenv("FRED_API_KEY", raising=False)
    monkeypatch.setattr("app.releases.ler_env", lambda *a, **k: {})
    with pytest.raises(RuntimeError, match="FRED_API_KEY"):
        api_key()


def test_corte_e_o_menor_mes_de_referencia():
    infos = [
        {"series": "AAA10Y", "released": date(2026, 11, 3), "last_observation": date(2026, 11, 16)},
        {"series": "CPIAUCSL", "released": date(2026, 11, 10), "last_observation": date(2026, 10, 1)},
        {"series": "REAINTRATREARAT10Y", "released": date(2026, 10, 30), "last_observation": date(2026, 11, 1)},
    ]
    # AAA10Y e REAINTRAT já têm novembro; CPIAUCSL para em outubro -> corte 2026-10.
    assert smallest_month(infos) == date(2026, 10, 1)


def test_ler_env(tmp_path):
    arquivo = tmp_path / ".env"
    arquivo.write_text("FRED_API_KEY=abc123\n# comentario\nOUTRA=1\n", encoding="utf-8")
    assert ler_env(arquivo) == {"FRED_API_KEY": "abc123", "OUTRA": "1"}


def test_ler_env_ausente(tmp_path):
    assert ler_env(tmp_path / "nao-existe") == {}

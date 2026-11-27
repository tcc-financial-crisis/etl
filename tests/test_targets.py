import pandas as pd
import pytest

from app.targets import EVENTS_PATH, FEATURES, build_monthly, build_dataset, build_targets


@pytest.fixture(scope="module")
def events():
    return pd.read_csv(EVENTS_PATH)


@pytest.fixture(scope="module")
def features():
    dates = pd.date_range("1990-02-01", periods=24, freq="MS")
    df = pd.DataFrame({"date": dates})
    for col in FEATURES:
        df[col] = 1.0
    return df


@pytest.fixture(scope="module")
def sintetico(features, events):
    return build_dataset(features, events)


def test_episodios_declarados(events):
    monthly = build_monthly(events)
    inc = monthly["crisis_class"] > 0
    onset = inc & ~inc.shift(1, fill_value=False)
    assert monthly.loc[onset, "date"].dt.strftime("%Y-%m-%d").tolist() == [
        "1990-07-01",
        "1997-07-01",
        "2000-03-01",
        "2007-08-01",
        "2010-04-01",
        "2020-02-01",
        "2022-03-01",
    ]
    assert int(inc.sum()) == 129


def test_targets_onset_local():
    df = pd.DataFrame(
        {
            "date": pd.date_range("2000-01-01", periods=5, freq="MS"),
            "crisis_class": [0, 0, 1, 1, 0],
        }
    )
    out = build_targets(df, 3)
    assert out["target_3m"].tolist() == [1, 1, 0, 0, 0]


def test_nenhum_mes_em_crise_no_usable(sintetico):
    _, full, _ = sintetico
    usable = sintetico[0]
    crise = full.set_index("date").loc[usable["date"], "crisis_class"]
    assert (crise == 0).all()


def test_target_recalculado_linha_a_linha(sintetico):
    _, full, _ = sintetico
    inc = full["crisis_class"] > 0
    onset = inc & ~inc.shift(1, fill_value=False)
    for h in (3, 6, 12):
        esperado = [
            int(
                onset[
                    (full["date"] > t)
                    & (full["date"] <= t + pd.DateOffset(months=h))
                ].any()
            )
            for t in full["date"]
        ]
        assert full[f"target_{h}m"].tolist() == esperado


def test_toda_linha_usable_tem_janela_observavel(features, events):
    eventos = events[pd.to_datetime(events["date"]) <= "1991-04-01"]
    usable, _, _ = build_dataset(features, eventos)
    coberto = pd.to_datetime(eventos["date"]).max()
    assert (usable["date"] + pd.DateOffset(months=12) <= coberto).all()
    # cobertura 1991-04: última linha rotulável é 1990-04
    assert usable["date"].max() == pd.Timestamp("1990-04-01")


def test_meta_tem_sete_episodios(sintetico):
    meta = sintetico[2]
    assert len(meta["episodios"]) == 7
    assert meta["versao"] == "v2-onset"
    assert meta["linhas_usable"] == len(sintetico[0])


def test_coverage_estende_a_cobertura(events):
    # Sem coverage, a cobertura para no ultimo evento; com coverage, o mes novo
    # entra no full (serving) mas continua fora do usable por 12 meses.
    features = pd.DataFrame({"date": pd.date_range("2026-03-01", periods=8, freq="MS")})
    for col in FEATURES:
        features[col] = 1.0

    _, full_sem, _ = build_dataset(features, events)
    assert full_sem["date"].max() == pd.Timestamp("2026-09-01")

    usable, full, _ = build_dataset(features, events, coverage="2026-10-01")
    assert full["date"].max() == pd.Timestamp("2026-10-01")
    assert usable.empty
    assert (full.loc[full["date"] > "2026-09-01", "crisis_class"] == 0).all()

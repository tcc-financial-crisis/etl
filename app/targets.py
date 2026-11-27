"""Regra do alvo de onset e montagem do dataset de modelagem.

in_crisis(t) = crisis_class(t) > 0
onset(t)     = in_crisis(t) e não in_crisis(t-1)
target_h(t)  = 1 se existe onset em (t, t+h]
usable(t)    = não in_crisis(t) e t + h meses <= última data coberta
"""

import hashlib
import json
from pathlib import Path

import pandas as pd

FEATURES = [
    "credit_spread",
    "credit_spread_diff",
    "industrial_production",
    "industrial_production_mom",
    "industrial_production_yoy",
    "price_index",
    "inflation_mom",
    "inflation_yoy",
    "real_interest",
    "real_interest_diff",
    "volatility_index",
    "volatility_index_mom",
    "yield_curve_slope",
    "yield_curve_slope_diff",
]

HORIZONS = (3, 6, 12)
VERSAO = "v2-onset"
REGRA = (
    "target_h(t)=1 se existe onset em (t, t+h]; "
    "usable(t)=nao in_crisis(t) e t+h<=ultima data coberta"
)

EVENTS_PATH = Path(__file__).resolve().parents[1] / "data" / "crisis_events.csv"
DEFAULT_OUT = Path(__file__).resolve().parents[1] / "build" / "data"


def build_monthly(events):
    """Índice mensal (MS) entre o primeiro e o último evento, com ffill e 0 no início."""
    events = events.copy()
    events["date"] = pd.to_datetime(events["date"])
    events = events.sort_values("date")
    idx = pd.date_range(events["date"].min(), events["date"].max(), freq="MS")
    crisis = (
        events.set_index("date")["crisis_class"]
        .reindex(idx, method="ffill")
        .fillna(0)
        .astype(int)
    )
    return crisis.rename_axis("date").rename("crisis_class").reset_index()


def build_targets(df, horizon):
    """Adiciona target_{h}m ao DataFrame mensal contíguo."""
    df = df.sort_values("date").reset_index(drop=True)
    inc = (df["crisis_class"] > 0).astype(int)
    onset = ((inc == 1) & (inc.shift(1, fill_value=0) == 0)).astype(int)
    # índice mensal sem buracos: shift(-k) alcança exatamente t+k
    future = sum(onset.shift(-k, fill_value=0) for k in range(1, horizon + 1))
    df[f"target_{horizon}m"] = (future > 0).astype(int)
    return df


def _episodios(monthly):
    in_run = monthly["crisis_class"] > 0
    grupos = (in_run != in_run.shift(fill_value=False)).cumsum()
    episodios = []
    for _, run in monthly[in_run].groupby(grupos[in_run]):
        episodios.append(
            {
                "inicio": run["date"].iloc[0].strftime("%Y-%m-%d"),
                "fim": run["date"].iloc[-1].strftime("%Y-%m-%d"),
                "duracao_meses": int(len(run)),
                "classe": int(run["crisis_class"].iloc[0]),
            }
        )
    return episodios


def build_dataset(features, events, horizons=HORIZONS, coverage=None):
    features = features.copy()
    features["date"] = pd.to_datetime(features["date"])
    monthly = build_monthly(events)
    coberto = monthly["date"].max()
    if coverage is not None:
        # Sem evento posterior a `coverage`, os meses alem do ultimo evento sao
        # nao-crise por definicao; so a janela observavel (t+h <= coberto) muda.
        coberto = max(coberto, pd.Timestamp(coverage))

    df = features.merge(monthly, on="date", how="left", validate="one_to_one")
    df["crisis_class"] = df["crisis_class"].fillna(0).astype(int)
    df = df[df["date"] <= coberto].sort_values("date").reset_index(drop=True)

    inc = df["crisis_class"] > 0
    df["in_crisis"] = inc.astype(int)
    df["onset"] = (inc & ~inc.shift(1, fill_value=False)).astype(int)
    for h in horizons:
        df = build_targets(df, h)

    h_max = max(horizons)
    usable_mask = (df["in_crisis"] == 0) & (
        df["date"] + pd.DateOffset(months=h_max) <= coberto
    )
    targets = [f"target_{h}m" for h in horizons]
    dataset_usable = df.loc[usable_mask, ["date"] + FEATURES + targets].reset_index(
        drop=True
    )
    dataset_full = df[["date"] + FEATURES + ["crisis_class", "in_crisis", "onset"] + targets]

    sha = hashlib.sha256(dataset_usable.to_csv(index=False).encode()).hexdigest()
    inicio = dataset_usable["date"].min()
    fim = dataset_usable["date"].max()
    meta = {
        "regra": REGRA,
        "versao": VERSAO,
        "data_inicio": inicio.strftime("%Y-%m-%d") if pd.notna(inicio) else None,
        "data_fim": fim.strftime("%Y-%m-%d") if pd.notna(fim) else None,
        "linhas_usable": int(len(dataset_usable)),
        "linhas_total": int(len(df)),
        "meses_em_crise": int(df["in_crisis"].sum()),
        "positivos_por_horizonte": {
            t: int(dataset_usable[t].sum()) for t in targets
        },
        "episodios": _episodios(monthly),
        "sha256": sha,
    }
    return dataset_usable, dataset_full, meta


def check(out=DEFAULT_OUT):
    """Regenera o dataset a partir da camada processed e valida a regra do alvo."""
    out = Path(out)
    full_path = out / "processed" / "dataset_full.csv"
    if not full_path.exists():
        raise SystemExit(f"{full_path} nao existe; rode python -m app.etl --no-upload")

    full = pd.read_csv(full_path, parse_dates=["date"], float_precision="round_trip")
    events = pd.read_csv(EVENTS_PATH)
    coberto = max(build_monthly(events)["date"].max(), full["date"].max())
    usable, regenerated, meta = build_dataset(
        full[["date"] + FEATURES], events, coverage=coberto
    )

    # 1. nenhum mês em crise no conjunto de modelagem
    crisis = regenerated.set_index("date").loc[usable["date"], "crisis_class"]
    assert (crisis == 0).all(), f"{int((crisis > 0).sum())} linhas usable em crise"

    # 2. target_h só é 1 se existe onset na janela (recalculado linha a linha)
    inc = regenerated["crisis_class"] > 0
    onset = inc & ~inc.shift(1, fill_value=False)
    for h in HORIZONS:
        esperado = [
            int(onset[(regenerated["date"] > t) & (regenerated["date"] <= t + pd.DateOffset(months=h))].any())
            for t in regenerated["date"]
        ]
        assert (
            regenerated[f"target_{h}m"].tolist() == esperado
        ), f"target_{h}m diverge do onset recalculado"

    # 3. nenhuma linha usable sem janela observável
    assert (
        usable["date"] + pd.DateOffset(months=max(HORIZONS)) <= coberto
    ).all()

    # 4. episódios declarados
    assert len(meta["episodios"]) == 7, meta["episodios"]

    # 5. hash do dataset gravado confere com o registrado
    registrado = json.loads((out / "processed" / "latest.json").read_text())
    dados = (out / "processed" / "dataset_v2.csv").read_bytes()
    assert hashlib.sha256(dados).hexdigest() == registrado["sha256"], (
        "dataset_v2.csv divergiu do hash registrado em latest.json"
    )
    assert registrado["linhas_usable"] == meta["linhas_usable"]
    assert registrado["positivos_por_horizonte"] == meta["positivos_por_horizonte"]

    print(json.dumps(meta, indent=2, ensure_ascii=False))
    print(
        f"OK: {meta['linhas_usable']} linhas usable, "
        f"{meta['positivos_por_horizonte']}, "
        f"{meta['meses_em_crise']} meses em crise, "
        f"{len(meta['episodios'])} episodios"
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", required=True)
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    args = parser.parse_args()
    check(args.out)

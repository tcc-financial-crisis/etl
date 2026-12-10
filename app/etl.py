"""Pipeline mensal: FRED -> raw/trusted/processed, particionado por mes.

Dois modos, com o mesmo codigo de corte:

    python -m app.etl --backfill   # historico completo ate o corte - 1
    python -m app.etl              # rotina mensal: so o mes do corte

O corte nao e o mes corrente: e o menor ultimo mes de referencia entre as seis
series (app/releases.py). Rotina com o corte ja particionado e no-op.

Layout do destino (build/data local, e o mesmo no S3):

    raw/<AAAA-MM>/<serie>.csv            bruto do mes
    trusted/<AAAA-MM>/<serie>.csv        tratado do mes
    processed/<AAAA-MM>/dataset_full.csv
    processed/<AAAA-MM>/dataset_v2.csv   pode ser so o cabecalho: alvo nao observavel
    processed/<AAAA-MM>/manifest.json    corte, release por serie, contagens
    processed/dataset_full.csv           consolidado (serving)
    processed/dataset_v2.csv             consolidado (treino)
    processed/latest.json                meta global do consolidado
"""

import argparse
import hashlib
import json
import os
from io import StringIO
from pathlib import Path

import pandas as pd
import requests as req

from app.releases import api_key
from app.releases import cutoff as release_cutoff
from app.targets import EVENTS_PATH, FEATURES, build_dataset

SERIES = {
    "credit_spread": "AAA10Y",
    "industrial_production": "INDPRO",
    "price_index": "CPIAUCSL",
    "real_interest": "REAINTRATREARAT10Y",
    "volatility_index": "VIXCLS",
    "yield_curve_slope": "T10Y2Y",
}
# API JSON: o host fred.stlouisfed.org (HTML e fredgraph.csv) não responde de
# dentro da AWS. A API devolve as mesmas observações, com a mesma defasagem.
OBSERVATIONS = "https://api.stlouisfed.org/fred/series/observations"

daily_series = [
    "credit_spread",
    "volatility_index",
    "yield_curve_slope",
]

monthly_series = [
    "industrial_production",
    "price_index",
    "real_interest",
]

# Janela da rotina: 12 meses de pct_change + 1 de diff/shift + folga.
WINDOW_MONTHS = 15

DEFAULT_OUT = Path(
    os.getenv("OUT_DIR", Path(__file__).resolve().parents[1] / "build" / "data")
)


class Sink:
    """Grava no espelho local e, se houver bucket, no S3."""

    def __init__(self, out, bucket=None):
        self.out = Path(out)
        self.bucket = bucket
        self.s3 = None
        if bucket:
            import boto3

            self.s3 = boto3.client("s3")

    def write(self, key, text):
        path = self.out / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        if self.s3:
            self.s3.put_object(Bucket=self.bucket, Key=key, Body=text.encode("utf-8"))

    def meses_no_destino(self):
        """Meses que já têm pasta em processed/ (o manifest é o último arquivo do mês)."""
        if not self.s3:
            return {p.parent.name for p in (self.out / "processed").glob("*/manifest.json")}
        meses = set()
        paginador = self.s3.get_paginator("list_objects_v2")
        for pagina in paginador.paginate(Bucket=self.bucket, Prefix="processed/", Delimiter="/"):
            for prefixo in pagina.get("CommonPrefixes", []):
                partes = prefixo["Prefix"].split("/")
                if len(partes) == 3 and len(partes[1]) == 7 and partes[1][4] == "-":
                    meses.add(partes[1])
        return meses

    def sha_do_manifest(self, mes):
        """sha256 gravado no manifest do mês, ou None se ele não existe."""
        texto = self.read(f"processed/{mes}/manifest.json")
        return json.loads(texto)["sha256"] if texto else None

    def _ler_s3(self, key):
        from botocore.exceptions import ClientError

        try:
            obj = self.s3.get_object(Bucket=self.bucket, Key=key)
        except ClientError as error:
            if error.response["Error"]["Code"] in {"NoSuchKey", "404", "NotFound"}:
                return None
            raise
        return obj["Body"].read().decode("utf-8")

    def exists(self, key):
        # Com bucket, o S3 e a verdade: o espelho local vive em /tmp e sobrevive
        # entre invocacoes da mesma Lambda, entao um objeto apagado do bucket
        # continuaria "existindo" e a rotina pularia o mes.
        if self.s3:
            return self._ler_s3(key) is not None
        return (self.out / key).exists()

    def read(self, key):
        if self.s3:
            return self._ler_s3(key)
        if (self.out / key).exists():
            return (self.out / key).read_text(encoding="utf-8")
        return None


def observations_to_csv(series_id, payload):
    """Observações da API no mesmo formato do antigo fredgraph.csv.

    Mantém o layout da camada raw (`observation_date,<serie>`) e o "." de valor
    ausente como campo vazio, que o `transform` já converte em NaN.
    """
    linhas = [f"observation_date,{series_id}"]
    for obs in payload.get("observations", []):
        valor = obs.get("value", ".")
        linhas.append(f"{obs['date']},{'' if valor in ('.', '') else valor}")
    return "\n".join(linhas) + "\n"


def fetch(dataset, start=None, end=None):
    params = {"series_id": SERIES[dataset], "api_key": api_key(), "file_type": "json"}
    if start:
        params["observation_start"] = start
    if end:
        params["observation_end"] = end
    res = req.get(OBSERVATIONS, params=params, timeout=60)
    res.raise_for_status()
    return observations_to_csv(SERIES[dataset], res.json())


def transform(dataset, raw_csv):
    df = pd.read_csv(StringIO(raw_csv), sep=",", float_precision="round_trip")
    df.columns = ["date", dataset]

    df["date"] = pd.to_datetime(df["date"])
    df[dataset] = pd.to_numeric(df[dataset], errors="coerce")
    df = df.sort_values("date")
    df[dataset] = df[dataset].ffill()

    if dataset in daily_series:
        df = df.set_index("date").resample("MS").mean().reset_index()

    if dataset == "yield_curve_slope":
        df["yield_curve_slope_diff"] = df[dataset].diff(1)
    elif dataset == "volatility_index":
        df["volatility_index_mom"] = df[dataset].pct_change(1)
    elif dataset == "credit_spread":
        df["credit_spread_diff"] = df[dataset].diff(1)
    elif dataset == "real_interest":
        df["real_interest_diff"] = df[dataset].diff(1)
    elif dataset == "price_index":
        df["inflation_mom"] = df[dataset].pct_change(1)
        df["inflation_yoy"] = df[dataset].pct_change(12)
    elif dataset == "industrial_production":
        df["industrial_production_mom"] = df[dataset].pct_change(1)
        df["industrial_production_yoy"] = df[dataset].pct_change(12)

    if dataset in monthly_series:
        cols_to_shift = [c for c in df.columns if c != "date"]
        df[cols_to_shift] = df[cols_to_shift].shift(1)

    return df.dropna().reset_index(drop=True)


def fetch_all(start=None, end=None):
    raw = {name: fetch(name, start, end) for name in SERIES}
    trusted = {name: transform(name, csv) for name, csv in raw.items()}
    features = (
        pd.concat([df.set_index("date") for df in trusted.values()], axis=1, sort=True)
        .dropna()
        .reset_index()
    )
    return raw, trusted, features


def month_key(value):
    return pd.Timestamp(value).strftime("%Y-%m")


def month_slices(df):
    """Um DataFrame por mes (AAAA-MM); todas as linhas aparecem em exatamente um."""
    if df.empty:
        return {}
    grupos = df.groupby(pd.to_datetime(df["date"]).dt.strftime("%Y-%m"))
    return {mes: grupo.reset_index(drop=True) for mes, grupo in grupos}


def raw_slices(dataset, raw_csv):
    """Fatiamento do CSV cru do FRED por mes de observacao."""
    df = pd.read_csv(StringIO(raw_csv))
    datas = pd.to_datetime(df[df.columns[0]])
    return {mes: g.to_csv(index=False) for mes, g in df.groupby(datas.dt.strftime("%Y-%m"))}


def manifest(month, full_month, usable_month, release):
    return {
        "mes": month,
        "linhas_full": int(len(full_month)),
        "linhas_usable": int(len(usable_month)),
        "motivo_usable": (
            None if len(usable_month) else "janela de 12 meses nao observavel"
        ),
        "sha256": hashlib.sha256(full_month.to_csv(index=False).encode()).hexdigest(),
        "release": release,
    }


def write_month(sink, month, raw, trusted, full_month, usable_month, release):
    for dataset, text in raw.items():
        if text is not None:
            sink.write(f"raw/{month}/{dataset}.csv", text)
    for dataset, df in trusted.items():
        sink.write(f"trusted/{month}/{dataset}.csv", df.to_csv(index=False))
    sink.write(f"processed/{month}/dataset_full.csv", full_month.to_csv(index=False))
    sink.write(f"processed/{month}/dataset_v2.csv", usable_month.to_csv(index=False))
    sink.write(
        f"processed/{month}/manifest.json",
        json.dumps(manifest(month, full_month, usable_month, release), indent=2, ensure_ascii=False),
    )


def _sink(upload, out):
    bucket = os.getenv("DATA_BUCKET")
    if upload and not bucket:
        raise RuntimeError("upload exige a variavel de ambiente DATA_BUCKET")
    return Sink(out, bucket if upload else None)


def _release_json(info):
    return [
        {
            **item,
            "released": item["released"].isoformat(),
            "last_observation": item["last_observation"].isoformat(),
        }
        for item in info
    ]


def _consolidate(sink, month, full_month, usable_month, events):
    """Anexa o mes ao consolidado, recomputa a meta e valida a continuidade."""
    texto = sink.read("processed/dataset_full.csv")
    if texto is None:
        raise RuntimeError(
            "processed/dataset_full.csv nao existe no destino: rode "
            "`python -m app.etl --backfill` antes da rotina"
        )
    corte = pd.Timestamp(f"{month}-01")
    full = pd.read_csv(StringIO(texto), parse_dates=["date"], float_precision="round_trip")
    full = pd.concat([full[full["date"] < corte], full_month], ignore_index=True)
    usable = pd.read_csv(
        StringIO(sink.read("processed/dataset_v2.csv")),
        parse_dates=["date"],
        float_precision="round_trip",
    )
    usable = pd.concat([usable[usable["date"] < corte], usable_month], ignore_index=True)

    if not full["date"].is_unique or not usable["date"].is_unique:
        raise RuntimeError(f"mes {month} duplicado no consolidado")
    if not full["date"].is_monotonic_increasing:
        raise RuntimeError("consolidado fora de ordem cronologica")

    _, _, meta = build_dataset(
        full[["date"] + FEATURES], events, coverage=full["date"].max()
    )
    if meta["linhas_usable"] != len(usable):
        raise RuntimeError(
            f"consolidado divergiu do dataset reconstruido "
            f"({len(usable)} usable gravadas, {meta['linhas_usable']} reconstruidas)"
        )

    sink.write("processed/dataset_full.csv", full.to_csv(index=False))
    sink.write("processed/dataset_v2.csv", usable.to_csv(index=False))
    sink.write("processed/latest.json", json.dumps(meta, indent=2, ensure_ascii=False))
    return meta


def run(upload=False, out=DEFAULT_OUT):
    """Rotina mensal: grava apenas o mes do corte. Idempotente."""
    sink = _sink(upload, out)
    corte, info = release_cutoff([SERIES[name] for name in SERIES])
    month = month_key(corte)
    release = {"corte": month, "series": _release_json(info)}

    if sink.exists(f"processed/{month}/dataset_full.csv"):
        return {"status": "sem novidade", "corte": month, "release": release}

    start = (pd.Timestamp(corte) - pd.DateOffset(months=WINDOW_MONTHS)).strftime("%Y-%m-%d")
    raw, trusted, features = fetch_all(start, corte.isoformat())
    events = pd.read_csv(EVENTS_PATH)
    usable, full, _ = build_dataset(features, events, coverage=pd.Timestamp(corte))

    ts = pd.Timestamp(corte)
    full_month = full[full["date"] == ts]
    usable_month = usable[usable["date"] == ts]
    if full_month.empty:
        raise RuntimeError(f"o corte {month} nao apareceu nos dados baixados")

    write_month(
        sink,
        month,
        {name: raw_slices(name, csv).get(month) for name, csv in raw.items()},
        {name: month_slices(df).get(month, df.iloc[0:0]) for name, df in trusted.items()},
        full_month,
        usable_month,
        release,
    )
    meta = _consolidate(sink, month, full_month, usable_month, events)

    return {
        "status": "gravado",
        "corte": month,
        "release": release,
        "linhas_full": int(len(full_month)),
        "linhas_usable": int(len(usable_month)),
        "sha256": meta["sha256"],
        "bucket": sink.bucket,
    }


def backfill(upload=False, out=DEFAULT_OUT, refazer=False):
    """Historico completo ate o corte - 1, particionado por mes.

    Mes que já está no destino com o mesmo sha256 é pulado (retoma de onde parou
    sem perder revisões do FRED em mês antigo); `refazer=True` regrava tudo.
    """
    sink = _sink(upload, out)
    corte, info = release_cutoff([SERIES[name] for name in SERIES])
    month = month_key(corte)

    raw, trusted, features = fetch_all()
    events = pd.read_csv(EVENTS_PATH)
    usable, full, meta = build_dataset(features, events, coverage=pd.Timestamp(corte))

    raw_by_month = {name: raw_slices(name, csv) for name, csv in raw.items()}
    trusted_by_month = {name: month_slices(df) for name, df in trusted.items()}
    full_by_month = month_slices(full)
    usable_by_month = month_slices(usable)
    meses = [m for m in sorted(full_by_month) if m < month]
    existentes = set() if refazer else sink.meses_no_destino()
    print(
        f"Backfill ate {month}: {len(meses)} meses, {len(existentes)} ja no destino "
        f"({'regravando tudo' if refazer else 'os inalterados sao pulados'})",
        flush=True,
    )

    for i, mes in enumerate(meses, 1):
        full_mes = full_by_month[mes]
        usable_mes = usable_by_month.get(mes, usable.iloc[0:0])
        sha_mes = hashlib.sha256(full_mes.to_csv(index=False).encode()).hexdigest()
        if mes in existentes and sink.sha_do_manifest(mes) == sha_mes:
            print(f"  [{i:>3}/{len(meses)}] {mes}  inalterado", flush=True)
            continue
        try:
            write_month(
                sink,
                mes,
                {name: slices.get(mes) for name, slices in raw_by_month.items()},
                {
                    name: slices.get(mes, trusted[name].iloc[0:0])
                    for name, slices in trusted_by_month.items()
                },
                full_mes,
                usable_mes,
                {"corte": month, "series": None,
                 "fonte": "backfill: data de publicacao historica nao esta na pagina do FRED"},
            )
        except Exception as erro:
            raise SystemExit(
                f"\nFalhou em {mes} ({i}/{len(meses)}): {erro}\n"
                f"O backfill retoma sozinho: rode o mesmo comando de novo e os meses "
                f"ja gravados sao pulados."
            )
        print(
            f"  [{i:>3}/{len(meses)}] {mes}  full={len(full_mes)} usable={len(usable_mes)}",
            flush=True,
        )

    # o consolidado vai sempre por ultimo e sempre inteiro
    sink.write("processed/dataset_full.csv", full.to_csv(index=False))
    sink.write("processed/dataset_v2.csv", usable.to_csv(index=False))
    sink.write("processed/latest.json", json.dumps(meta, indent=2, ensure_ascii=False))

    return {
        "status": "backfill",
        "corte": month,
        "release": {"corte": month, "series": _release_json(info)},
        "meses_gravados": len(meses),
        "primeiro": meses[0] if meses else None,
        "ultimo": meses[-1] if meses else None,
        "linhas_usable": meta["linhas_usable"],
        "sha256": meta["sha256"],
        "bucket": sink.bucket,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    grupo = parser.add_mutually_exclusive_group()
    grupo.add_argument("--upload", action="store_true")
    grupo.add_argument("--no-upload", action="store_true")
    parser.add_argument("--backfill", action="store_true", help="historico ate o corte - 1")
    parser.add_argument(
        "--refazer",
        action="store_true",
        help="regrava tudo (por padrao, mes ja gravado com o mesmo sha256 e pulado)",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="aceito por compatibilidade; retomar de onde parou ja e o padrao",
    )
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    args = parser.parse_args()

    if args.backfill:
        resumo = backfill(upload=args.upload, out=args.out, refazer=args.refazer)
    else:
        resumo = run(upload=args.upload, out=args.out)
    print(json.dumps(resumo, indent=2, ensure_ascii=False))

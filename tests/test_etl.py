import pandas as pd

from app.etl import Sink, month_key, month_slices, observations_to_csv, raw_slices


def test_month_key():
    assert month_key("2026-10-01") == "2026-10"
    assert month_key(pd.Timestamp("2026-11-16")) == "2026-11"


def test_month_slices_cobrem_cada_linha_uma_vez():
    df = pd.DataFrame(
        {"date": pd.date_range("2026-08-01", periods=4, freq="MS"), "x": [1, 2, 3, 4]}
    )
    slices = month_slices(df)
    assert list(slices) == ["2026-08", "2026-09", "2026-10", "2026-11"]
    assert sum(len(g) for g in slices.values()) == len(df)


def test_month_slices_vazio():
    assert month_slices(pd.DataFrame({"date": [], "x": []})) == {}


def test_raw_slices_agrupa_por_mes_de_observacao():
    csv = (
        "observation_date,VIXCLS\n"
        "2026-10-30,18.1\n"
        "2026-11-02,19.3\n"
        "2026-11-03,20.0\n"
    )
    slices = raw_slices("volatility_index", csv)
    assert list(slices) == ["2026-10", "2026-11"]
    assert slices["2026-11"].strip().splitlines() == [
        "observation_date,VIXCLS",
        "2026-11-02,19.3",
        "2026-11-03,20.0",
    ]


def test_observations_to_csv_mantem_o_layout_do_raw():
    payload = {
        "observations": [
            {"date": "2026-09-01", "value": "336.298"},
            {"date": "2026-10-01", "value": "337.476"},
            {"date": "2026-11-01", "value": "."},
        ]
    }
    assert observations_to_csv("CPIAUCSL", payload).splitlines() == [
        "observation_date,CPIAUCSL",
        "2026-09-01,336.298",
        "2026-10-01,337.476",
        "2026-11-01,",
    ]


class _S3Falso:
    def __init__(self, store):
        self.store = store

    def get_object(self, Bucket, Key):
        if Key not in self.store:
            from botocore.exceptions import ClientError

            raise ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")
        return {"Body": __import__("io").BytesIO(self.store[Key].encode())}


def test_com_bucket_a_verdade_e_o_s3(tmp_path, monkeypatch):
    import boto3

    chave = "processed/2026-10/dataset_full.csv"
    (tmp_path / "processed/2026-10").mkdir(parents=True)
    (tmp_path / chave).write_text("espelho velho", encoding="utf-8")

    falso = _S3Falso({})
    monkeypatch.setattr(boto3, "client", lambda *a, **k: falso)
    sink = Sink(tmp_path, "bucket")

    assert sink.exists(chave) is False          # local existe, S3 não
    falso.store[chave] = "novo"
    assert sink.exists(chave) is True
    assert sink.read(chave) == "novo"           # não lê o espelho velho

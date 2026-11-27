import json
import os

from app.etl import run


def lambda_handler(event, context):
    summary = run(upload=True)
    summary["treino"] = _treinar(summary)
    return {"statusCode": 200, "body": json.dumps(summary)}


def _treinar(summary):
    """Dispara a Lambda de treino (assíncrona) quando um mês novo foi gravado."""
    nome = os.getenv("TRAIN_FUNCTION")
    if not nome:
        return None
    if summary.get("status") != "gravado":
        return "nao invocado: sem novidade"
    try:
        import boto3  # so no runtime da Lambda

        boto3.client("lambda").invoke(
            FunctionName=nome, InvocationType="Event", Payload=b"{}"
        )
    except Exception as erro:  # o ETL já gravou; o treino é etapa seguinte
        return f"erro ao invocar {nome}: {erro}"
    return f"invocado: {nome}"

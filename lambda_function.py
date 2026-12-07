import json
import os

from app.etl import run


def lambda_handler(event, context):
    summary = run(upload=True)
    summary["treino"] = _treinar(summary, event)
    return {"statusCode": 200, "body": json.dumps(summary)}


def _deve_treinar(summary, event):
    """Treina quando gravou um mês novo, ou quando o evento pede (`{"treinar": true}`)."""
    return summary.get("status") == "gravado" or bool((event or {}).get("treinar"))


def _treinar(summary, event):
    """Dispara a Lambda de modelo (assíncrona): treina e publica o painel."""
    nome = os.getenv("TRAIN_FUNCTION")
    if not nome:
        return None
    if not _deve_treinar(summary, event):
        return "nao invocado: sem novidade"
    try:
        import boto3  # so no runtime da Lambda

        payload = json.dumps({"run_id": (event or {}).get("run_id")}).encode()
        boto3.client("lambda").invoke(
            FunctionName=nome, InvocationType="Event", Payload=payload
        )
    except Exception as erro:  # o ETL já gravou; o modelo é etapa seguinte
        return f"erro ao invocar {nome}: {erro}"
    return f"invocado: {nome}"

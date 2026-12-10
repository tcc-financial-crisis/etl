# ETL em nuvem: S3 + layer pandas/numpy/requests + Lambda python3.12 + EventBridge.
# AWS Academy Learner Lab: não dá para criar IAM — usa a role existente LabRole.
#
# O bucket NÃO está no state (criado via CLI, ver terraform_data.s3), então
# `terraform destroy` não o remove. Para apagar à mão:
#   aws s3 rb s3://<bucket> --force

data "aws_caller_identity" "current" {}

data "aws_iam_role" "lab" {
  name = "LabRole"
}

locals {
  bucket = "${var.project}-data-${data.aws_caller_identity.current.account_id}"
}

# ============================================================
# S3 — um bucket só para raw/ trusted/ processed/ artifacts/ serving/
#
# NÃO usamos `aws_s3_bucket`: o provider lê ~14 APIs de config do
# bucket e o SCP do Learner Lab nega com AccessDenied. Criamos via
# AWS CLI, que só usa operações permitidas.
# ============================================================

resource "terraform_data" "s3" {
  triggers_replace = [local.bucket, var.aws_region]

  provisioner "local-exec" {
    command = <<-EOT
      set -e
      if ! aws s3api head-bucket --bucket "${local.bucket}" 2>/dev/null; then
        if [ "${var.aws_region}" = "us-east-1" ]; then
          aws s3api create-bucket --bucket "${local.bucket}" --region "${var.aws_region}"
        else
          aws s3api create-bucket --bucket "${local.bucket}" --region "${var.aws_region}" \
            --create-bucket-configuration LocationConstraint="${var.aws_region}"
        fi
      fi
    EOT
  }
}

# ============================================================
# Layer — pandas + numpy + requests (build.sh instala em build/python)
# ============================================================

# A Lambda espera a pasta `python/` na raiz do layer. Empacotar o conteúdo de
# build/python direto extrai os pacotes em /opt/pandas — fora do sys.path — e o
# import falha em runtime. source_dir=build preserva a pasta python/ (build.sh
# já gera o zip assim); os zips de build são excluídos para não entrarem no layer.
data "archive_file" "layer" {
  type        = "zip"
  source_dir  = "${path.module}/build"
  output_path = "${path.module}/layer.zip"
  excludes    = ["*.zip"]
}

resource "aws_lambda_layer_version" "pandas" {
  layer_name          = "${var.project}-pandas"
  filename            = data.archive_file.layer.output_path
  source_code_hash    = data.archive_file.layer.output_base64sha256
  compatible_runtimes = ["python3.12"]
}

# ============================================================
# Lambda — código é a própria pasta etl/ (app/ + lambda_function.py)
# ============================================================

data "archive_file" "lambda" {
  type        = "zip"
  source_dir  = "${path.module}/.."
  output_path = "${path.module}/build/lambda.zip"

  excludes = [
    ".git",
    ".env",
    "env",
    "build",
    "infra",
    "lixo",
    "tests",
    "__pycache__",
    "**/__pycache__",
    ".pytest_cache",
    "**/.pytest_cache",
    "app/data",
    "**/app/data",
  ]
}

resource "aws_cloudwatch_log_group" "etl" {
  name              = "/aws/lambda/${var.project}-etl"
  retention_in_days = 14
}

resource "aws_lambda_function" "etl" {
  function_name    = "${var.project}-etl"
  role             = data.aws_iam_role.lab.arn
  handler          = "lambda_function.lambda_handler"
  runtime          = "python3.12"
  memory_size      = var.lambda_memory
  timeout          = var.lambda_timeout
  filename         = data.archive_file.lambda.output_path
  source_code_hash = data.archive_file.lambda.output_base64sha256
  layers           = [aws_lambda_layer_version.pandas.arn]

  environment {
    variables = {
      DATA_BUCKET    = local.bucket
      OUT_DIR        = "/tmp/etl"
      FRED_API_KEY   = var.fred_api_key
      TRAIN_FUNCTION = "${var.project}-treino"
    }
  }

  # O bucket é criado por local-exec; garanta que existe antes do primeiro invoke.
  depends_on = [aws_cloudwatch_log_group.etl, terraform_data.s3]
}

# ============================================================
# EventBridge — invoca a Lambda no schedule
# ============================================================

resource "aws_cloudwatch_event_rule" "etl" {
  name                = "${var.project}-etl-schedule"
  schedule_expression = var.schedule_expression
}

resource "aws_cloudwatch_event_target" "etl" {
  rule      = aws_cloudwatch_event_rule.etl.name
  target_id = "etl-lambda"
  arn       = aws_lambda_function.etl.arn
}

resource "aws_lambda_permission" "events" {
  statement_id  = "AllowEventBridgeInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.etl.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.etl.arn
}

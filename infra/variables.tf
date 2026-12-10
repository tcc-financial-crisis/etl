variable "aws_region" {
  description = "Região AWS."
  type        = string
  default     = "us-east-1"
}

variable "project" {
  description = "Prefixo de nomes dos recursos."
  type        = string
  default     = "crisis-tcc"
}

variable "lambda_memory" {
  description = "Memória da Lambda ETL em MB."
  type        = number
  default     = 512
}

variable "lambda_timeout" {
  description = "Timeout da Lambda ETL em segundos."
  type        = number
  default     = 300
}

variable "schedule_expression" {
  description = "Agenda EventBridge. Padrão: dia 1, 06:00 UTC."
  type        = string
  default     = "cron(0 6 1 * ? *)"
}

variable "fred_api_key" {
  description = "Chave da API do FRED (gratuita). Obrigatoria: a Lambda nao alcanca fred.stlouisfed.org."
  type        = string
  sensitive   = true
}

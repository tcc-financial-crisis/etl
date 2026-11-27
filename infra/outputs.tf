output "bucket_name" {
  value = local.bucket
}

output "function_name" {
  value = aws_lambda_function.etl.function_name
}

output "invoke_command" {
  value = "aws lambda invoke --function-name ${aws_lambda_function.etl.function_name} --payload '{}' /tmp/etl.json && cat /tmp/etl.json"
}

output "log_tail_command" {
  value = "aws logs tail /aws/lambda/${aws_lambda_function.etl.function_name} --follow --since 15m"
}

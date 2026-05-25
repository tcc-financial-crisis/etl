import json
import pandas as pd
from app import etl

def lambda_handler(event, context):
    etl.etl()
    etl.merge()
    
    return {
        'statusCode': 200,
        'body': json.dumps('Hello from Lambda!')
    }

if __name__ == "__main__":
    lambda_handler(None, None)
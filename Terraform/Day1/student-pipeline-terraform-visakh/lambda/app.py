import json
import os
import boto3
from datetime import datetime
from urllib.request import urlopen, Request

s3 = boto3.client('s3')
BUCKET = os.environ.get('S3_BUCKET')

def lambda_handler(event, context):
    api_url = os.environ.get('API_BASE_URL')

    # Call the API
    url = f'{api_url}/students'
    response = urlopen(Request(url), timeout=10)
    students = json.loads(response.read())

    # Write to S3 with date partition
    dt = datetime.utcnow().strftime('%Y-%m-%d')
    ts = datetime.utcnow().strftime('%H%M%S')
    key = f'bronze/students/dt={dt}/students_{ts}.json'

    s3.put_object(
        Bucket=BUCKET,
        Key=key,
        Body=json.dumps(students, indent=2),
        ContentType='application/json'
    )

    return {
        'statusCode': 200,
        'body': json.dumps({
            'message': f'Saved {len(students)} students',
            'key': key,
            'partition': f'dt={dt}'
        })
    }
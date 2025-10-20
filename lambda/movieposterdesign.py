import json
#1. import boto3
import boto3
import base64
import datetime
import os
import traceback
import re

#2. Create client connection with Bedrock and S3 Services – Link
client_bedrock = boto3.client('bedrock-runtime')
client_s3 = boto3.client('s3')

def lambda_handler(event, context):
    try:
        # Try to read prompt from query string (GET ?prompt=...) or from event body/key
        qs = event.get('queryStringParameters') or {}
        input_prompt = qs.get('prompt') or event.get('prompt')

        # If API Gateway proxy and JSON body is provided, parse it
        if not input_prompt and event.get('body'):
            try:
                body_json = json.loads(event['body']) if isinstance(event['body'], str) else event['body']
                input_prompt = body_json.get('prompt') or input_prompt
            except Exception:
                pass

        if not input_prompt:
            return {
                'statusCode': 400,
                'body': 'Missing "prompt" parameter'
            }

        print('Prompt:', input_prompt)

        # Build Titan image generator request body (matches your CLI example)
        model_id = os.environ.get('MODEL_ID', 'amazon.titan-image-generator-v1')
        body = {
            "textToImageParams": {"text": input_prompt},
            "taskType": "TEXT_IMAGE",
            "imageGenerationConfig": {
                "cfgScale": 8,
                "seed": 0,
                "width": 1024,
                "height": 1024,
                "numberOfImages": 1
            }
        }

        response_bedrock = client_bedrock.invoke_model(
            contentType='application/json',
            accept='application/json',
            modelId=model_id,
            body=json.dumps(body)
        )

        # Read response body (stream) and parse
        response_bedrock_byte = json.loads(response_bedrock['body'].read())
        print('Bedrock response parsed JSON:', response_bedrock_byte)

        # Try several known shapes, then fall back to scanning for a base64-like string
        response_bedrock_base64 = None
        # 1) artifacts list with base64 field
        if isinstance(response_bedrock_byte, dict) and 'artifacts' in response_bedrock_byte:
            try:
                artifacts = response_bedrock_byte.get('artifacts')
                if isinstance(artifacts, list) and len(artifacts) > 0 and isinstance(artifacts[0], dict):
                    response_bedrock_base64 = artifacts[0].get('base64')
            except Exception:
                response_bedrock_base64 = None

        # 2) outputs or results style
        if not response_bedrock_base64 and isinstance(response_bedrock_byte, dict):
            for key in ('outputs', 'results', 'data'):
                if key in response_bedrock_byte:
                    val = response_bedrock_byte.get(key)
                    if isinstance(val, list) and len(val) > 0:
                        first = val[0]
                        # common nested keys
                        if isinstance(first, dict):
                            for candidate_key in ('content', 'body', 'base64', 'image', 'b64'):
                                if candidate_key in first:
                                    candidate = first.get(candidate_key)
                                    if isinstance(candidate, str):
                                        response_bedrock_base64 = candidate
                                        break
                            if response_bedrock_base64:
                                break

        # 3) fallback: scan recursively for a long base64-like string
        def find_base64(obj):
            if isinstance(obj, str):
                s = obj.strip()
                # heuristic: long string composed of base64 chars (allow newlines)
                if len(s) > 200 and re.fullmatch(r'[A-Za-z0-9+/=\n\r]+', s):
                    return s
                return None
            if isinstance(obj, dict):
                for v in obj.values():
                    r = find_base64(v)
                    if r:
                        return r
            if isinstance(obj, list):
                for v in obj:
                    r = find_base64(v)
                    if r:
                        return r
            return None

        if not response_bedrock_base64:
            response_bedrock_base64 = find_base64(response_bedrock_byte)

        if not response_bedrock_base64:
            # nothing found — surface the model response to logs and error back
            raise Exception('No base64 image found in model response')
        response_bedrock_finalimage = base64.b64decode(response_bedrock_base64)
        print('Image bytes length:', len(response_bedrock_finalimage))

        # Upload to S3
        poster_name = 'posterName' + datetime.datetime.today().strftime('%Y-%m-%d-%H-%M-%S')
        bucket_name = os.environ.get('BUCKET_NAME', 'movieposterdesignbucket001')
        response_s3 = client_s3.put_object(
            Bucket=bucket_name,
            Body=response_bedrock_finalimage,
            Key=poster_name
        )

        # Generate Pre-Signed URL
        generate_presigned_url = client_s3.generate_presigned_url('get_object', Params={'Bucket': bucket_name, 'Key': poster_name}, ExpiresIn=3600)
        print(generate_presigned_url)
        return {
            'statusCode': 200,
            'body': generate_presigned_url
        }
    except Exception as e:
        tb = traceback.format_exc()
        print('Error during processing:', tb)
        return {
            'statusCode': 500,
            'body': json.dumps({'error': str(e), 'trace': tb})
        }
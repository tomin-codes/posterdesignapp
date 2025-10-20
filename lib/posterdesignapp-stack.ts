import * as cdk from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import path from 'path';
import * as api from 'aws-cdk-lib/aws-apigateway';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as iam from 'aws-cdk-lib/aws-iam';

export class PosterdesignappStack extends cdk.Stack {
  constructor(scope: Construct, id: string, props?: cdk.StackProps) {
    super(scope, id, props);

     //Lambda Function
    const lambda_function = new lambda.Function(this, 'MoviePosterDesignFunction', {
      runtime: lambda.Runtime.PYTHON_3_9,
      handler: 'movieposterdesign.lambda_handler',
      code: lambda.Code.fromAsset(path.join(__dirname, '..', 'lambda')),
      timeout: cdk.Duration.seconds(25)
      });

    // Give the Lambda permission to invoke Bedrock models
    lambda_function.addToRolePolicy(new iam.PolicyStatement({
      actions: [
        'bedrock:InvokeModel',
        'bedrock:Invoke*',
        'bedrock-runtime:InvokeModel'
      ],
      resources: ['*']
    }));

    //API Gateway (enable proxy integration so query params are forwarded to Lambda)
    const restApi = new api.LambdaRestApi(this, 'MyPosterDesignAPI', {
      handler: lambda_function,
      restApiName: 'posterdesignAPI',
      deploy: true,
      proxy: true
    });

    // With proxy=true, API Gateway will forward queryStringParameters to Lambda
    // You may still add resources if you want custom routes, but it's not required.

    //S3 bucket
    const movieposterdesignbucket = new s3.Bucket(this, 'movieposterdesignbucket', {
      bucketName:'movieposterdesignbucket001',
      removalPolicy:  cdk.RemovalPolicy.DESTROY,
      autoDeleteObjects: true
    })

    // Give the Lambda function permission to put and get objects from the bucket
    movieposterdesignbucket.grantReadWrite(lambda_function);

    // Provide the bucket name to the Lambda via environment variable
  lambda_function.addEnvironment('BUCKET_NAME', movieposterdesignbucket.bucketName);
  // Provide the Bedrock model id to the Lambda so it can be changed without code edits
  lambda_function.addEnvironment('MODEL_ID', 'amazon.titan-image-generator-v1');

  }
}

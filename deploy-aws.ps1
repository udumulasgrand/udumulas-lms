# AWS Deployment Script for Udumula's LMS
# This script will configure AWS credentials and deploy infrastructure

param(
    [Parameter(Mandatory=$true)]
    [string]$AwsAccessKeyId,
    
    [Parameter(Mandatory=$true)]
    [string]$AwsSecretAccessKey,
    
    [Parameter(Mandatory=$true)]
    [string]$DbPassword,
    
    [Parameter(Mandatory=$true)]
    [string]$JwtSecret,
    
    [Parameter(Mandatory=$false)]
    [string]$AdminPassword = "Admin@1234"
)

Write-Host "=== Udumula's LMS AWS Deployment ===" -ForegroundColor Green

# Set up AWS profile
Write-Host "Configuring AWS credentials..." -ForegroundColor Yellow
aws configure set profile.lms-deploy.aws_access_key_id $AwsAccessKeyId
aws configure set profile.lms-deploy.aws_secret_access_key $AwsSecretAccessKey
aws configure set profile.lms-deploy.region ap-south-1

# Verify AWS identity
Write-Host "Verifying AWS identity..." -ForegroundColor Yellow
$accountId = aws sts get-caller-identity --profile lms-deploy --query Account --output text
Write-Host "AWS Account ID: $accountId" -ForegroundColor Cyan

if ($accountId -ne "825187894930") {
    Write-Warning "Current account ($accountId) doesn't match expected account (825187894930)"
    $continue = Read-Host "Do you want to continue? (y/n)"
    if ($continue -ne "y") {
        Write-Host "Deployment cancelled." -ForegroundColor Red
        exit 1
    }
}

# Deploy CloudFormation stack
Write-Host "Deploying CloudFormation infrastructure..." -ForegroundColor Yellow
$stackName = "udumulas-lms"
$region = "ap-south-1"

# Check if stack exists
$stackExists = aws cloudformation describe-stacks --stack-name $stackName --region $region --profile lms-deploy 2>$null

if ($stackExists) {
    Write-Host "Stack exists, updating..." -ForegroundColor Cyan
    $action = "update-stack"
} else {
    Write-Host "Creating new stack..." -ForegroundColor Cyan
    $action = "create-stack"
}

# Deploy stack
aws cloudformation $action `
    --stack-name $stackName `
    --region $region `
    --profile lms-deploy `
    --template-body file://infra/cloudformation.yml `
    --parameters `
        ParameterKey=DBPassword,ParameterValue=$DbPassword `
        ParameterKey=JwtSecretKey,ParameterValue=$JwtSecret `
        ParameterKey=DefaultAdminPassword,ParameterValue=$AdminPassword `
    --capabilities CAPABILITY_NAMED_IAM `
    --on-failure ROLLBACK

Write-Host "Waiting for stack deployment to complete..." -ForegroundColor Yellow
$waitAction = $action.Replace("-stack","")
aws cloudformation wait stack-$waitAction-complete --stack-name $stackName --region $region --profile lms-deploy

# Get outputs
Write-Host "Retrieving deployment outputs..." -ForegroundColor Yellow
$cloudFrontUrl = aws cloudformation describe-stacks --stack-name $stackName --region $region --profile lms-deploy --query "Stacks[0].Outputs[?OutputKey=='CloudFrontURL'].OutputValue" --output text
$ecrUri = aws cloudformation describe-stacks --stack-name $stackName --region $region --profile lms-deploy --query "Stacks[0].Outputs[?OutputKey=='ECRRepositoryURI'].OutputValue" --output text
$rdsEndpoint = aws cloudformation describe-stacks --stack-name $stackName --region $region --profile lms-deploy --query "Stacks[0].Outputs[?OutputKey=='RDSEndpoint'].OutputValue" --output text
$ecrRole = aws cloudformation describe-stacks --stack-name $stackName --region $region --profile lms-deploy --query "Stacks[0].Outputs[?OutputKey=='AppRunnerECRRoleArn'].OutputValue" --output text
$ghKeyId = aws cloudformation describe-stacks --stack-name $stackName --region $region --profile lms-deploy --query "Stacks[0].Outputs[?OutputKey=='GitHubActionsAccessKeyId'].OutputValue" --output text
$ghSecret = aws cloudformation describe-stacks --stack-name $stackName --region $region --profile lms-deploy --query "Stacks[0].Outputs[?OutputKey=='GitHubActionsSecretAccessKey'].OutputValue" --output text
$bucket = aws cloudformation describe-stacks --stack-name $stackName --region $region --profile lms-deploy --query "Stacks[0].Outputs[?OutputKey=='FrontendBucketName'].OutputValue" --output text

Write-Host "`n=== Deployment Complete ===" -ForegroundColor Green
Write-Host "Frontend URL: $cloudFrontUrl" -ForegroundColor Cyan
Write-Host "Backend ECR: $ecrUri" -ForegroundColor Cyan
Write-Host "RDS Endpoint: $rdsEndpoint" -ForegroundColor Cyan

Write-Host "`n=== GitHub Secrets Required ===" -ForegroundColor Yellow
Write-Host "Add these secrets to: https://github.com/rameshreddygovindu5-bit/udumulas-lms/settings/secrets/actions"
Write-Host "AWS_ACCESS_KEY_ID = $ghKeyId"
Write-Host "AWS_SECRET_ACCESS_KEY = $ghSecret"
Write-Host "DATABASE_URL = postgresql://lms_user:***@$rdsEndpoint`:5432/udumulas_lms"
Write-Host "JWT_SECRET_KEY = $JwtSecret"
Write-Host "APP_RUNNER_ECR_ROLE_ARN = $ecrRole"
Write-Host "FRONTEND_URL = $cloudFrontUrl"
Write-Host "CLOUDFRONT_DISTRIBUTION_ID = [Get from AWS Console]"

Write-Host "`nNext: Push to main branch to trigger automatic deployment!" -ForegroundColor Green

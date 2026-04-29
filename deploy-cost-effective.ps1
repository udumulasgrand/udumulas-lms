# Cost-Effective AWS Deployment Script for Udumula's LMS
# Uses EC2 for PostgreSQL instead of RDS to reduce costs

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

Write-Host "=== Cost-Effective Udumula's LMS AWS Deployment ===" -ForegroundColor Green
Write-Host "Architecture: EC2 PostgreSQL + App Runner + S3 + CloudFront" -ForegroundColor Cyan
Write-Host "Estimated Cost: ~\$15-25/month" -ForegroundColor Yellow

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
Write-Host "Deploying cost-effective CloudFormation infrastructure..." -ForegroundColor Yellow
$stackName = "udumulas-lms-cost-effective"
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
    --template-body file://infra/cost-effective-cloudformation.yml `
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
$databaseIP = aws cloudformation describe-stacks --stack-name $stackName --region $region --profile lms-deploy --query "Stacks[0].Outputs[?OutputKey=='DatabaseInstanceIP'].OutputValue" --output text
$databaseUrl = aws cloudformation describe-stacks --stack-name $stackName --region $region --profile lms-deploy --query "Stacks[0].Outputs[?OutputKey=='DatabaseURL'].OutputValue" --output text
$ecrUri = aws cloudformation describe-stacks --stack-name $stackName --region $region --profile lms-deploy --query "Stacks[0].Outputs[?OutputKey=='ECRRepositoryURI'].OutputValue" --output text
$bucket = aws cloudformation describe-stacks --stack-name $stackName --region $region --profile lms-deploy --query "Stacks[0].Outputs[?OutputKey=='FrontendBucketName'].OutputValue" --output text
$cloudFrontUrl = aws cloudformation describe-stacks --stack-name $stackName --region $region --profile lms-deploy --query "Stacks[0].Outputs[?OutputKey=='CloudFrontURL'].OutputValue" --output text
$appRunnerUrl = aws cloudformation describe-stacks --stack-name $stackName --region $region --profile lms-deploy --query "Stacks[0].Outputs[?OutputKey=='AppRunnerServiceURL'].OutputValue" --output text
$ecrRole = aws cloudformation describe-stacks --stack-name $stackName --region $region --profile lms-deploy --query "Stacks[0].Outputs[?OutputKey=='AppRunnerECRRoleArn'].OutputValue" --output text
$ghKeyId = aws cloudformation describe-stacks --stack-name $stackName --region $region --profile lms-deploy --query "Stacks[0].Outputs[?OutputKey=='GitHubActionsAccessKeyId'].OutputValue" --output text
$ghSecret = aws cloudformation describe-stacks --stack-name $stackName --region $region --profile lms-deploy --query "Stacks[0].Outputs[?OutputKey=='GitHubActionsSecretAccessKey'].OutputValue" --output text

Write-Host "`n=== Cost-Effective Deployment Complete ===" -ForegroundColor Green
Write-Host "Database IP: $databaseIP" -ForegroundColor Cyan
Write-Host "Frontend URL: $cloudFrontUrl" -ForegroundColor Cyan
Write-Host "Backend ECR: $ecrUri" -ForegroundColor Cyan
Write-Host "App Runner URL: $appRunnerUrl" -ForegroundColor Cyan

Write-Host "`n=== Cost Breakdown ===" -ForegroundColor Yellow
Write-Host "EC2 t3.micro (Database): ~\$8/month" -ForegroundColor White
Write-Host "App Runner (Backend): ~\$10-15/month" -ForegroundColor White
Write-Host "S3 + CloudFront (Frontend): ~\$2/month" -ForegroundColor White
Write-Host "Total: ~\$20-25/month (vs \$35-50 for RDS version)" -ForegroundColor Green

Write-Host "`n=== GitHub Secrets Required ===" -ForegroundColor Yellow
Write-Host "Add these secrets to: https://github.com/rameshreddygovindu5-bit/udumulas-lms/settings/secrets/actions"
Write-Host "AWS_ACCESS_KEY_ID = $ghKeyId"
Write-Host "AWS_SECRET_ACCESS_KEY = $ghSecret"
Write-Host "DATABASE_URL = $databaseUrl"
Write-Host "JWT_SECRET_KEY = $JwtSecret"
Write-Host "APP_RUNNER_ECR_ROLE_ARN = $ecrRole"
Write-Host "FRONTEND_URL = $cloudFrontUrl"
Write-Host "CLOUDFRONT_DISTRIBUTION_ID = [Get from AWS Console]"

Write-Host "`n=== Database Management ===" -ForegroundColor Yellow
Write-Host "Connect to database via SSH:" -ForegroundColor White
Write-Host "ssh -i your-key.pem ec2-user@$(aws ec2 describe-instances --filters Name=tag:Name,Values=udumulas-lms-database --query 'Reservations[0].Instances[0].PublicIpAddress' --output text --profile lms-deploy)" -ForegroundColor Gray
Write-Host "sudo -u postgres psql -d udumulas_lms" -ForegroundColor Gray

Write-Host "`nNext: Push to main branch to trigger automatic deployment!" -ForegroundColor Green

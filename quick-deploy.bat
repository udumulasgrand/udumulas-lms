@echo off
echo === Quick Cost-Effective AWS Deployment ===
echo.

REM Check if AWS CLI is configured
aws sts get-caller-identity --query Account --output text > temp_account.txt
set /p CURRENT_ACCOUNT=<temp_account.txt
del temp_account.txt

echo Current AWS Account: %CURRENT_ACCOUNT%
echo Required Account: 825187894930
echo.

if "%CURRENT_ACCOUNT%"=="825187894930" (
    echo [OK] Using correct AWS account
    goto :deploy
) else (
    echo [ERROR] Wrong AWS account configured
    echo.
    echo Please run: aws configure
    echo And provide credentials for account 825187894930
    echo.
    pause
    exit /b 1
)

:deploy
echo.
echo Deploying cost-effective infrastructure (EC2 + App Runner)...
echo Estimated cost: ~$20-25/month
echo.

aws cloudformation create-stack ^
    --stack-name udumulas-lms-cost-effective ^
    --region ap-south-1 ^
    --template-body file://infra/cost-effective-cloudformation.yml ^
    --parameters ^
        ParameterKey=DBPassword,ParameterValue=TempPassword123! ^
        ParameterKey=JwtSecretKey,ParameterValue=32CharacterRandomSecretKeyForJWTSigning! ^
        ParameterKey=DefaultAdminPassword,ParameterValue=Admin@1234 ^
    --capabilities CAPABILITY_NAMED_IAM ^
    --on-failure ROLLBACK

echo.
echo Waiting for deployment to complete...
aws cloudformation wait stack-create-complete --stack-name udumulas-lms-cost-effective --region ap-south-1

echo.
echo === Deployment Complete ===
echo.
echo Getting deployment outputs...
aws cloudformation describe-stacks --stack-name udumulas-lms-cost-effective --region ap-south-1 --query "Stacks[0].Outputs[?contains(OutputKey,'URL') || contains(OutputKey,'Database') || contains(OutputKey,'ECR') || contains(OutputKey,'Key')].{Key:OutputKey,Value:OutputValue}" --output table

echo.
echo === Next Steps ===
echo 1. Add GitHub secrets using the outputs above
echo 2. Push to main branch to trigger deployment
echo 3. Monitor at: https://github.com/rameshreddygovindu5-bit/udumulas-lms/actions
echo.

pause

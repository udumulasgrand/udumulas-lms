@echo off
echo === Udumula's LMS AWS Deployment Setup ===
echo.

REM Check if AWS CLI is configured
aws sts get-caller-identity --query Account --output text > temp_account.txt
set /p CURRENT_ACCOUNT=<temp_account.txt
del temp_account.txt

echo Current AWS Account: %CURRENT_ACCOUNT%
echo Expected Account: 825187894930
echo.

if "%CURRENT_ACCOUNT%"=="825187894930" (
    echo [OK] Using correct AWS account
    goto :deploy
) else (
    echo [ERROR] Wrong AWS account configured
    echo.
    echo Please configure AWS CLI with the correct credentials:
    echo aws configure
    echo.
    echo Or set environment variables:
    echo set AWS_ACCESS_KEY_ID=your_access_key
    echo set AWS_SECRET_ACCESS_KEY=your_secret_key
    echo set AWS_DEFAULT_REGION=ap-south-1
    echo.
    pause
    exit /b 1
)

:deploy
echo.
echo Deploying infrastructure...
aws cloudformation create-stack ^
    --stack-name udumulas-lms ^
    --region ap-south-1 ^
    --template-body file://infra/cloudformation.yml ^
    --parameters ^
        ParameterKey=DBPassword,ParameterValue=TempPassword123! ^
        ParameterKey=JwtSecretKey,ParameterValue=32CharacterRandomSecretKeyForJWTSigning! ^
        ParameterKey=DefaultAdminPassword,ParameterValue=Admin@1234 ^
    --capabilities CAPABILITY_NAMED_IAM ^
    --on-failure ROLLBACK

echo.
echo Waiting for deployment to complete...
aws cloudformation wait stack-create-complete --stack-name udumulas-lms --region ap-south-1

echo.
echo === Deployment Complete ===
aws cloudformation describe-stacks --stack-name udumulas-lms --region ap-south-1 --query "Stacks[0].Outputs" --output table

pause

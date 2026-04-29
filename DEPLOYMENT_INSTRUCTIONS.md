# Cost-Effective AWS Deployment Instructions for Udumula's LMS

## Prerequisites
1. AWS CLI installed and configured
2. Account ID: 825187894930 (ap-south-1 region)
3. Proper IAM permissions for CloudFormation, EC2, ECR, App Runner, S3, CloudFront

## Architecture Overview
- **Database**: EC2 t3.micro with PostgreSQL (~$8/month)
- **Backend**: App Runner with FastAPI (~$10-15/month)
- **Frontend**: S3 + CloudFront (~$2/month)
- **Total Cost**: ~$20-25/month (vs $35-50 for RDS version)

## Step 1: Configure AWS Credentials

Replace the placeholder values with your actual AWS credentials for account 825187894930:

```bash
aws configure
# AWS Access Key ID: YOUR_ACCESS_KEY_FOR_825187894930
# AWS Secret Access Key: YOUR_SECRET_KEY_FOR_825187894930
# Default region name: ap-south-1
# Default output format: json
```

Or set environment variables:
```bash
set AWS_ACCESS_KEY_ID=YOUR_ACCESS_KEY_FOR_825187894930
set AWS_SECRET_ACCESS_KEY=YOUR_SECRET_KEY_FOR_825187894930
set AWS_DEFAULT_REGION=ap-south-1
```

## Step 2: Deploy Cost-Effective Infrastructure

Run the cost-effective deployment script:
```bash
# Using PowerShell
.\deploy-cost-effective.ps1 -AwsAccessKeyId "YOUR_ACCESS_KEY" -AwsSecretAccessKey "YOUR_SECRET_KEY" -DbPassword "YourSecurePassword123!" -JwtSecret "32CharacterRandomSecretKeyForJWTSigning!"
```

This creates:
- VPC with public/private subnets
- EC2 instance with PostgreSQL (automatically configured)
- App Runner service for backend
- S3 bucket + CloudFront for frontend
- IAM roles and security groups

## Step 3: Configure GitHub Secrets

After deployment, add these secrets to your GitHub repository:
- URL: https://github.com/rameshreddygovindu5-bit/udumulas-lms/settings/secrets/actions

Required secrets:
- `AWS_ACCESS_KEY_ID` (from deployment output)
- `AWS_SECRET_ACCESS_KEY` (from deployment output)
- `DATABASE_URL` (from deployment output)
- `JWT_SECRET_KEY` (your JWT secret)
- `APP_RUNNER_ECR_ROLE_ARN` (from deployment output)
- `FRONTEND_URL` (from deployment output)
- `CLOUDFRONT_DISTRIBUTION_ID` (from AWS Console)

## Step 4: Trigger Deployment

Push to main branch to trigger automatic deployment:
```bash
git add .
git commit -m "Deploy to AWS"
git push origin main
```

## Step 5: Monitor Deployment

Check GitHub Actions: https://github.com/rameshreddygovindu5-bit/udumulas-lms/actions

## Expected Architecture
- **Backend**: FastAPI on App Runner (~$10-15/month)
- **Database**: PostgreSQL on EC2 t3.micro (~$8/month)
- **Frontend**: React on S3 + CloudFront (~$2/month)
- **Total Cost**: ~$20-25/month

## Database Management
The PostgreSQL database runs on EC2. To connect for management:
```bash
# Get EC2 public IP
aws ec2 describe-instances --filters Name=tag:Name,Values=udumulas-lms-database --query 'Reservations[0].Instances[0].PublicIpAddress' --output text

# SSH to the database instance
ssh -i your-key.pem ec2-user@<EC2_PUBLIC_IP>

# Connect to PostgreSQL
sudo -u postgres psql -d udumulas_lms
```

## Cost Optimization Tips
- Use EC2 t3.micro (eligible for Free Tier for first 12 months)
- Monitor EC2 CPU usage and consider t3.nano if usage is low
- Use CloudFront Price Class 100 (US, Canada, Europe) instead of global
- Enable S3 Intelligent-Tiering for storage optimization
- Set up CloudWatch alarms to monitor costs

## Troubleshooting
- Ensure AWS credentials are for account 825187894930
- Verify IAM permissions include CloudFormation, EC2, ECR, App Runner, S3, CloudFront
- Check GitHub Actions logs for deployment errors
- Verify security groups allow proper communication between App Runner and EC2
- If database connection fails, check EC2 security group and PostgreSQL configuration
- Monitor EC2 instance health and PostgreSQL service status

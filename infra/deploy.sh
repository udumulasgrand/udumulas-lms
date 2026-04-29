#!/bin/bash
# ─────────────────────────────────────────────────────────────────────────────
#  Udumula's Grand LMS — One-Click AWS Infrastructure Deploy
#  Usage: ./infra/deploy.sh
# ─────────────────────────────────────────────────────────────────────────────
set -e
RED='\033[0;31m'; GREEN='\033[0;32m'; CYAN='\033[0;36m'; YELLOW='\033[1;33m'; NC='\033[0m'; BOLD='\033[1m'
info() { echo -e "${CYAN}[INFO]${NC} $1"; }
success() { echo -e "${GREEN}[OK]${NC}   $1"; }
warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }

echo ""
echo -e "${BOLD}╔═══════════════════════════════════════════════════════╗${NC}"
echo -e "${BOLD}║  Udumula's Grand LMS — AWS Infrastructure Deployer   ║${NC}"
echo -e "${BOLD}╚═══════════════════════════════════════════════════════╝${NC}"
echo ""

# Check AWS CLI
command -v aws >/dev/null 2>&1 || { echo -e "${RED}AWS CLI not found. Install from https://aws.amazon.com/cli/${NC}"; exit 1; }

AWS_ACCOUNT=$(aws sts get-caller-identity --query Account --output text 2>/dev/null) || {
    echo -e "${RED}Not logged in to AWS. Run: aws configure${NC}"; exit 1; }
info "AWS Account: $AWS_ACCOUNT"

STACK_NAME="udumulas-lms"
REGION="ap-south-1"

echo ""
echo -e "${BOLD}Enter deployment parameters:${NC}"
read -s -p "DB Password (min 12 chars): " DB_PASS; echo
read -s -p "JWT Secret (min 32 chars, random): " JWT_SECRET; echo
read -s -p "Default Admin Password [Admin@1234]: " ADMIN_PASS; echo
ADMIN_PASS=${ADMIN_PASS:-Admin@1234}

# Validate
[ ${#DB_PASS} -ge 12 ] || { echo -e "${RED}DB password too short${NC}"; exit 1; }
[ ${#JWT_SECRET} -ge 32 ] || { echo -e "${RED}JWT secret too short${NC}"; exit 1; }

info "Deploying CloudFormation stack: $STACK_NAME"

# Deploy or update the stack
if aws cloudformation describe-stacks --stack-name "$STACK_NAME" --region "$REGION" >/dev/null 2>&1; then
    ACTION="update-stack"
    info "Stack exists — updating..."
else
    ACTION="create-stack"
    info "Creating new stack..."
fi

aws cloudformation $ACTION \
    --stack-name "$STACK_NAME" \
    --region "$REGION" \
    --template-body file://infra/cloudformation.yml \
    --parameters \
        ParameterKey=DBPassword,ParameterValue="$DB_PASS" \
        ParameterKey=JwtSecretKey,ParameterValue="$JWT_SECRET" \
        ParameterKey=DefaultAdminPassword,ParameterValue="$ADMIN_PASS" \
    --capabilities CAPABILITY_NAMED_IAM \
    --on-failure ROLLBACK 2>/dev/null || true

info "Waiting for stack to complete..."
aws cloudformation wait stack-${ACTION//-stack/}-complete --stack-name "$STACK_NAME" --region "$REGION"

# Get outputs
echo ""
echo -e "${GREEN}${BOLD}═══════════════════════════════════════════════════════${NC}"
echo -e "${GREEN}${BOLD}  ✅ Infrastructure deployed successfully!              ${NC}"
echo -e "${GREEN}${BOLD}═══════════════════════════════════════════════════════${NC}"
echo ""

get_output() {
    aws cloudformation describe-stacks --stack-name "$STACK_NAME" --region "$REGION" \
        --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text 2>/dev/null
}

CF_URL=$(get_output "CloudFrontURL")
ECR_URI=$(get_output "ECRRepositoryURI")
RDS_ENDPOINT=$(get_output "RDSEndpoint")
DB_URL=$(get_output "DatabaseURL")
ECR_ROLE=$(get_output "AppRunnerECRRoleArn")
GH_KEY_ID=$(get_output "GitHubActionsAccessKeyId")
GH_SECRET=$(get_output "GitHubActionsSecretAccessKey")
BUCKET=$(get_output "FrontendBucketName")
CF_ID=$(aws cloudformation describe-stacks --stack-name "$STACK_NAME" --region "$REGION" \
    --query "Stacks[0].Outputs[?contains(OutputKey,'CloudFront')].OutputValue" --output text 2>/dev/null | head -1)

echo -e "  ${CYAN}Frontend URL:${NC}   $CF_URL"
echo -e "  ${CYAN}Backend ECR:${NC}    $ECR_URI"
echo -e "  ${CYAN}RDS Endpoint:${NC}   $RDS_ENDPOINT"
echo ""
echo -e "${BOLD}Next: Add these GitHub Secrets to your repo:${NC}"
echo -e "  ${YELLOW}https://github.com/rameshreddygovindu5-bit/udumulas-lms/settings/secrets/actions${NC}"
echo ""
echo -e "  AWS_ACCESS_KEY_ID         = $GH_KEY_ID"
echo -e "  AWS_SECRET_ACCESS_KEY     = $GH_SECRET"
echo -e "  DATABASE_URL              = postgresql://lms_user:***@${RDS_ENDPOINT}:5432/udumulas_lms"
echo -e "  JWT_SECRET_KEY            = [your jwt secret]"
echo -e "  APP_RUNNER_ECR_ROLE_ARN   = $ECR_ROLE"
echo -e "  BACKEND_URL               = [App Runner URL after first deploy]"
echo -e "  FRONTEND_URL              = $CF_URL"
echo -e "  CLOUDFRONT_DISTRIBUTION_ID = [Get from AWS Console]"
echo ""
echo -e "${GREEN}Push to main branch to trigger first deployment!${NC}"

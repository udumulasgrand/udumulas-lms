#!/usr/bin/env bash
# Udumula's Grand LMS — AWS EC2 Provisioning Script
# This script uses the AWS CLI to create a t3.micro instance with the necessary security groups.

REGION="ap-south-1" # Mumbai
KEY_NAME="udumulas-lms-key"
SG_NAME="udumulas-lms-sg"

echo "Checking if Key Pair $KEY_NAME exists..."
if ! aws ec2 describe-key-pairs --key-names $KEY_NAME --region $REGION >/dev/null 2>&1; then
  echo "Key Pair $KEY_NAME not found. Creating it..."
  aws ec2 create-key-pair --key-name $KEY_NAME --region $REGION --query 'KeyMaterial' --output text > ../$KEY_NAME.pem
  echo "Key Pair created and saved as $KEY_NAME.pem in the root directory."
  # Set permissions (important for SSH)
  chmod 400 ../$KEY_NAME.pem 2>/dev/null || true
else
  echo "Key Pair $KEY_NAME already exists."
fi

echo "Creating Security Group: $SG_NAME..."
SG_ID=$(aws ec2 create-security-group --group-name $SG_NAME --description "Security Group for Udumula LMS" --region $REGION --query 'GroupId' --output text)

if [ $? -eq 0 ]; then
  echo "Security Group created with ID: $SG_ID"
else
  echo "Security Group might already exist, trying to fetch its ID..."
  SG_ID=$(aws ec2 describe-security-groups --group-names $SG_NAME --region $REGION --query 'SecurityGroups[0].GroupId' --output text)
fi

echo "Authorizing ingress rules (22, 80, 443)..."
aws ec2 authorize-security-group-ingress --group-id $SG_ID --protocol tcp --port 22 --cidr 0.0.0.0/0 --region $REGION 2>/dev/null
aws ec2 authorize-security-group-ingress --group-id $SG_ID --protocol tcp --port 80 --cidr 0.0.0.0/0 --region $REGION 2>/dev/null
aws ec2 authorize-security-group-ingress --group-id $SG_ID --protocol tcp --port 443 --cidr 0.0.0.0/0 --region $REGION 2>/dev/null

echo "Fetching latest Ubuntu 22.04 AMI..."
AMI_ID=$(aws ec2 describe-images --owners 099720109477 --filters "Name=name,Values=ubuntu/images/hvm-ssd/ubuntu-jammy-22.04-amd64-server-*" "Name=state,Values=available" --query 'sort_by(Images, &CreationDate)[-1].ImageId' --region $REGION --output text)

echo "Using AMI: $AMI_ID"

echo "Launching EC2 Instance (t3.micro)..."
INSTANCE_ID=$(aws ec2 run-instances \
    --image-id $AMI_ID \
    --count 1 \
    --instance-type t3.micro \
    --key-name $KEY_NAME \
    --security-group-ids $SG_ID \
    --tag-specifications "ResourceType=instance,Tags=[{Key=Name,Value=udumulas-lms-prod}]" \
    --region $REGION \
    --query 'Instances[0].InstanceId' \
    --output text)

echo "------------------------------------------------------------"
echo "Instance Launched: $INSTANCE_ID"
echo "Waiting for Public IP..."
sleep 10
PUBLIC_IP=$(aws ec2 describe-instances --instance-ids $INSTANCE_ID --region $REGION --query 'Reservations[0].Instances[0].PublicIpAddress' --output text)

echo "Public IP: $PUBLIC_IP"
echo "------------------------------------------------------------"
echo "Next Steps:"
echo "1. Run: ssh -i your-key.pem ubuntu@$PUBLIC_IP"
echo "2. Run the bootstrap script: curl -fsSL https://raw.githubusercontent.com/<repo>/master/ec2-bootstrap.sh | bash"
echo "3. Update your GitHub Secrets with EC2_HOST=$PUBLIC_IP"
echo "------------------------------------------------------------"

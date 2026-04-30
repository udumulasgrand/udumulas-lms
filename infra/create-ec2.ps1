# Udumula's Grand LMS — AWS EC2 Provisioning Script (PowerShell)
# This script uses the AWS CLI to create a t3.micro instance.

$Region = "ap-south-1" # Mumbai
$KeyName = "udumulas-lms-key"
$SgName = "udumulas-lms-sg"

Write-Host "Checking if Key Pair $KeyName exists..." -ForegroundColor Cyan
$KeyPair = aws ec2 describe-key-pairs --key-names $KeyName --region $Region 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Key Pair $KeyName not found. Creating it..." -ForegroundColor Yellow
    $KeyMaterial = aws ec2 create-key-pair --key-name $KeyName --region $Region --query 'KeyMaterial' --output text
    $KeyMaterial | Out-File -FilePath "..\\$KeyName.pem" -Encoding ascii
    Write-Host "Key Pair created and saved as $KeyName.pem in the root directory." -ForegroundColor Green
} else {
    Write-Host "Key Pair $KeyName already exists." -ForegroundColor Green
}

Write-Host "Creating Security Group: $SgName..." -ForegroundColor Cyan
$SgId = aws ec2 create-security-group --group-name $SgName --description "Security Group for Udumula LMS" --region $Region --query 'GroupId' --output text 2>$null

if ($LASTEXITCODE -ne 0) {
    Write-Host "Security Group might already exist, fetching its ID..." -ForegroundColor Yellow
    $SgId = aws ec2 describe-security-groups --group-names $SgName --region $Region --query 'SecurityGroups[0].GroupId' --output text
}
Write-Host "Security Group ID: $SgId" -ForegroundColor Green

Write-Host "Authorizing ingress rules (22, 80, 443)..." -ForegroundColor Cyan
aws ec2 authorize-security-group-ingress --group-id $SgId --protocol tcp --port 22 --cidr 0.0.0.0/0 --region $Region 2>$null
aws ec2 authorize-security-group-ingress --group-id $SgId --protocol tcp --port 80 --cidr 0.0.0.0/0 --region $Region 2>$null
aws ec2 authorize-security-group-ingress --group-id $SgId --protocol tcp --port 443 --cidr 0.0.0.0/0 --region $Region 2>$null

Write-Host "Fetching latest Ubuntu 22.04 AMI..." -ForegroundColor Cyan
$AmiId = aws ec2 describe-images --owners 099720109477 --filters "Name=name,Values=ubuntu/images/hvm-ssd/ubuntu-jammy-22.04-amd64-server-*" "Name=state,Values=available" --query 'sort_by(Images, &CreationDate)[-1].ImageId' --region $Region --output text

Write-Host "Using AMI: $AmiId" -ForegroundColor Green

Write-Host "Launching EC2 Instance (t3.micro)..." -ForegroundColor Cyan
$InstanceId = aws ec2 run-instances `
    --image-id $AmiId `
    --count 1 `
    --instance-type t3.micro `
    --key-name $KeyName `
    --security-group-ids $SgId `
    --tag-specifications "ResourceType=instance,Tags=[{Key=Name,Value=udumulas-lms-prod}]" `
    --region $Region `
    --query 'Instances[0].InstanceId' `
    --output text

Write-Host "------------------------------------------------------------" -ForegroundColor White
Write-Host "Instance Launched: $InstanceId" -ForegroundColor Green
Write-Host "Waiting for Public IP..." -ForegroundColor White
Start-Sleep -Seconds 15
$PublicIp = aws ec2 describe-instances --instance-ids $InstanceId --region $Region --query 'Reservations[0].Instances[0].PublicIpAddress' --output text

Write-Host "Public IP: $PublicIp" -ForegroundColor Yellow
Write-Host "------------------------------------------------------------" -ForegroundColor White
Write-Host "Next Steps:" -ForegroundColor Cyan
Write-Host "1. Update your GitHub Secrets with EC2_HOST=$PublicIp"
Write-Host "2. Use the private key to SSH: ssh -i $KeyName.pem ubuntu@$PublicIp"
Write-Host "3. Run the bootstrap script on the server."
Write-Host "------------------------------------------------------------" -ForegroundColor White

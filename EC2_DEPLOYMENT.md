# Simple EC2 Deployment - Udumula's LMS

## 🚀 Cost-Effective EC2 Deployment

**Architecture**: Single EC2 instance with PostgreSQL + Application
**Cost**: ~$10-15/month (vs $35-50 for App Runner)
**Setup**: Manual EC2 instance + GitHub Actions auto-deploy

## 🔧 Step 1: Create EC2 Instance

### 1.1 Go to AWS Console
- Navigate to: https://console.aws.amazon.com/ec2/
- Region: **ap-south-1 (Mumbai)**

### 1.2 Launch Instance
1. Click **"Launch Instances"**
2. **Name**: `udumulas-lms-server`
3. **AMI**: 
   - Click "Browse more AMIs"
   - Search: `Amazon Linux 2`
   - Select **"Amazon Linux 2 AMI"** (free tier eligible)
4. **Instance Type**: `t3.micro`
5. **Key Pair**:
   - Click "Create new key pair"
   - **Name**: `udumulas-lms-key`
   - Download the `.pem` file
6. **Security Group**:
   - Click "Edit"
   - **Name**: `udumulas-lms-sg`
   - Add rules:
     - SSH (port 22) from 0.0.0.0/0
     - HTTP (port 80) from 0.0.0.0/0
7. **Storage**: 8 GB (default)
8. Click **"Launch Instance"**

## 🔧 Step 2: Setup EC2 Instance

### 2.1 Connect to EC2
```bash
ssh -i udumulas-lms-key.pem ec2-user@<PUBLIC_IP>
```

### 2.2 Install Dependencies
```bash
# Update system
sudo yum update -y

# Install Docker
sudo yum install -y docker
sudo systemctl start docker
sudo systemctl enable docker
sudo usermod -a -G docker ec2-user

# Install Git
sudo yum install -y git

# Create app directory
mkdir -p /opt/udumulas-lms
```

### 2.3 Create Deployment Script
```bash
# Create deployment script
cat > /opt/udumulas-lms/deploy.sh << 'EOF'
#!/bin/bash
cd /opt/udumulas-lms

# Pull latest code
git pull origin main

# Stop existing containers
docker-compose down

# Start new containers
docker-compose up --build -d

# Wait for services to start
sleep 30

# Show status
docker-compose ps
EOF

chmod +x /opt/udumulas-lms/deploy.sh
```

## 🔧 Step 3: Set GitHub Secrets

Go to your GitHub Repository: https://github.com/rameshreddygovindu5-bit/udumulas-lms/settings/secrets/actions

Add these secrets:
- `EC2_HOST`: Your EC2 Public IP
- `EC2_USERNAME`: `ec2-user`
- `EC2_SSH_KEY`: The content of your `udumulas-lms-key.pem` file

## 🔧 Step 4: Final Push

```bash
git add .
git commit -m "Finalize cost-effective EC2 deployment"
git push origin main
```

## 🌐 Application Access

- **URL**: http://<PUBLIC_IP>
- **Login**: admin / Admin@1234
- **Cost**: ~$10-15/month

## 💰 Cost Savings

- **Previous**: $35-50/month (App Runner + RDS + CloudFront)
- **Current**: $10-15/month (Single EC2)
- **Savings**: $25-40/month

## 🔧 Management

```bash
# Check status
ssh -i udumulas-lms-key.pem ec2-user@<PUBLIC_IP> "cd /opt/udumulas-lms && docker-compose ps"

# View logs
ssh -i udumulas-lms-key.pem ec2-user@<PUBLIC_IP> "cd /opt/udumulas-lms && docker-compose logs -f"

# Manual deploy
ssh -i udumulas-lms-key.pem ec2-user@<PUBLIC_IP> "/opt/udumulas-lms/deploy.sh"
```

## 🚨 Notes

- GitHub Actions will automatically deploy on every push
- All services run on single EC2 instance
- Database is PostgreSQL in Docker container
- Data persisted in Docker volume
- Simple and cost-effective setup

# Udumula's Grand LMS — Infrastructure
# Provisions a single EC2 instance (t3.micro) on Ubuntu 22.04
# with Security Groups for Web (80, 443) and SSH (22).

terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

variable "aws_region" {
  default = "ap-south-1" # Mumbai
}

variable "instance_name" {
  default = "udumulas-lms-prod"
}

variable "key_name" {
  description = "Name of the existing AWS Key Pair to use for SSH"
  type        = string
}

# 1. Security Group
resource "aws_security_group" "lms_sg" {
  name        = "udumulas-lms-sg"
  description = "Allow Web and SSH traffic"

  ingress {
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"] # Consider restricting to your IP
  }

  ingress {
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

# 2. Get latest Ubuntu 22.04 AMI
data "aws_ami" "ubuntu" {
  most_recent = true
  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd/ubuntu-jammy-22.04-amd64-server-*"]
  }
  filter {
    name   = "virtualization-type"
    values = ["hvm"]
  }
  owners = ["099720109477"] # Canonical
}

# 3. EC2 Instance
resource "aws_instance" "lms_server" {
  ami           = data.aws_ami.ubuntu.id
  instance_type = "t3.micro"
  key_name      = var.key_name

  vpc_security_group_ids = [aws_security_group.lms_sg.id]

  root_block_device {
    volume_size = 20
    volume_type = "gp3"
  }

  tags = {
    Name = var.instance_name
  }

  # Optional: Automatically run bootstrap script? 
  # Better to do it via GitHub Action or manually first time.
}

output "instance_public_ip" {
  value = aws_instance.lms_server.public_ip
}

output "instance_public_dns" {
  value = aws_instance.lms_server.public_dns
}

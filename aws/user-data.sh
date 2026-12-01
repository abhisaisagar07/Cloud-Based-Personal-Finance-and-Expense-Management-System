#!/bin/bash
# EC2 Launch Template user-data: runs on every Auto Scaling instance at boot.
set -e
dnf update -y
dnf install -y docker
systemctl enable --now docker

# Persistent storage: attach a separate EBS volume as /dev/xvdf in the Launch
# Template (Block devices) - it survives instance replacement by the ASG.
# For the single-instance demo, a named Docker volume is used instead.
mkdir -p /data
mount /dev/xvdf /data 2>/dev/null || echo "no EBS volume attached - using local /data"

# Pull the image built by CI / pushed to ECR (replace with your ECR URI),
# or build from the repo cloned below for the college demo.
dnf install -y git
git clone https://github.com/<your-username>/project10-finance-tracker.git /opt/app || true
cd /opt/app
docker build -t finance-tracker .
docker run -d --name finance --restart always -p 5000:5000 \
  -v /data:/data -e DATABASE_PATH=/data/finance.db \
  -e SECRET_KEY=REPLACE_WITH_A_RANDOM_SECRET finance-tracker

# CloudWatch agent: ships /var/log + docker logs and CPU/memory metrics.
dnf install -y amazon-cloudwatch-agent
cp aws/cloudwatch-agent-config.json /opt/aws/amazon-cloudwatch-agent/etc/config.json
/opt/aws/amazon-cloudwatch-agent/bin/amazon-cloudwatch-agent-ctl -a fetch-config -m ec2 -s -c file:/opt/aws/amazon-cloudwatch-agent/etc/config.json

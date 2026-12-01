# AWS Deployment Guide — Project 10

Every line of the problem statement, and where it is satisfied:

| Requirement | How it is done |
|---|---|
| Record income & expenditure, categorise, budgets, summaries | Flask app (`app.py`): `/transactions`, `/budgets`, `/summary`, `/export.csv` |
| Multiple concurrent users | Per-user accounts + data isolation; Gunicorn 4 workers; stateless app behind an ALB + Auto Scaling Group |
| Containerized EC2 deployment | `Dockerfile` + `aws/user-data.sh` runs the container on EC2 |
| Auto Scaling and load balancing | ALB (public subnets) → Target Group (`/health` check) → ASG (private subnets, min 2 / max 4, scale on CPU > 60%) |
| Secure network, address planning | VPC plan below; least-privilege Security Groups |
| Database access restrictions | App instances only: DB/data volume is in the private subnet, no public IP, SG allows port 5000/app traffic only from the ALB SG. For RDS upgrade: RDS in private subnets, SG inbound 5432 **only** from the app SG |
| Persistent storage | Separate EBS volume mounted at `/data` (SQLite file lives there); survives container restarts. RDS = managed persistent option |
| CloudWatch monitoring | App logs one line per request with `response_ms` + logs every 500/login failure; CloudWatch Agent ships logs + CPU/mem/disk; alarms below |

## 1. VPC address planning (CIDR)

| Block | CIDR | Use |
|---|---|---|
| VPC | `10.0.0.0/16` | Whole project network (65,536 addresses) |
| Public subnet AZ-a | `10.0.1.0/24` | ALB, NAT Gateway |
| Public subnet AZ-b | `10.0.2.0/24` | ALB (2nd AZ) |
| Private subnet AZ-a | `10.0.11.0/24` | EC2 app instances, data |
| Private subnet AZ-b | `10.0.12.0/24` | EC2 app instances, data |
| Route tables | public → IGW `0.0.0.0/0`; private → NAT Gateway | Private instances reach ECR/updates but are **not** reachable from the internet |

## 2. Security Groups (database / app access restriction)

| SG | Inbound | Outbound |
|---|---|---|
| `alb-sg` | 80, 443 from `0.0.0.0/0` | 5000 to `app-sg` only |
| `app-sg` | 5000 **only from `alb-sg`** | 443 (updates/ECR), 5432 to `db-sg` if RDS |
| `db-sg` (RDS option) | 5432 **only from `app-sg`** | none |

No SSH from the internet — manage instances with SSM Session Manager.

## 3. Deploy (console order)

1. Create VPC + 4 subnets + IGW + NAT + route tables as above.
2. Build & push image: `docker build -t finance-tracker .` → tag & push to ECR.
3. Create Target Group: HTTP 5000, health check path **`/health`**.
4. Create ALB in the 2 public subnets with `alb-sg`, listener 80 → Target Group.
5. Create Launch Template: Amazon Linux 2023, t3.micro, `app-sg`, user-data = `aws/user-data.sh`, attach an EBS volume for `/data`.
6. Create Auto Scaling Group in the 2 private subnets: min 2, desired 2, max 4, attach to the Target Group, scaling policy: target CPU 60%.
7. Open the ALB DNS name in a browser → Register → use the app. Add a transaction on one instance, refresh — the summary is identical because data is on persistent storage / shared DB.

## 4. CloudWatch — what to show in the demo

- **Log group** `/finance-tracker/app` — every request line contains `status=` and `response_ms=`; errors log `server_error` / `login_failed`.
- **Metric filter → alarm (errors):** filter pattern `server_error`, alarm if ≥ 5 in 5 min.
- **Metric filter → alarm (response time):** use `response_ms` values, alarm if average response time is high.
- **Built-in alarms:** ASG `CPUUtilization > 60%` (scaling) and `> 80%` (alarm), ALB `HTTPCode_Target_5XX_Count`, `TargetResponseTime`, `UnHealthyHostCount ≥ 1`.
- **Dashboard** `FinanceTracker-Health`: ALB requests, target response time, 5XX count, ASG CPU, instance memory (`mem_used_percent` from the CloudWatch Agent in `aws/cloudwatch-agent-config.json`).
- **Operational health:** `/health` returns 200 only if the DB answers; the ALB removes unhealthy instances and the ASG replaces them automatically.

## 5. Local run (before AWS)

```bash
pip install -r requirements.txt
python app.py            # http://localhost:5000
# or
docker compose up --build
python -m unittest test_app -v
```

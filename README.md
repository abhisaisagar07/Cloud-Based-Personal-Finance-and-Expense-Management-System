# Cloud-Based Personal Finance and Expense Management System

**Project 10 · Cloud Infrastructure and Services (25CS2206E) · Team 9, Section 11 · KL University Hyderabad · A.Y. 2026–2027**

A cloud-hosted app that helps people track income and expenses, set budgets, and see where their money goes — built to run for many users at once on AWS.

## What it does

- Register and log in securely; every user's data is fully isolated from other users
- Add income / expense entries by category (Food, Travel, Bills, Shopping, Rent, Health, Entertainment, Salary, Business, Other)
- Set a monthly budget per category — overspending is flagged
- Dashboard, category-wise and month-wise summaries, with CSV export
- Per-request logging (response time, errors) for CloudWatch monitoring

## Demo — verified maths

```
Income   50,000
Expense   2,000   (Food 1,200 + Travel 800)
Balance  48,000
```

## Verified results

Re-verified from a fresh unzip on **23 Nov 2026** (this machine, Python 3.12, Flask 3.0.3):

| Check | Result |
|---|---|
| Automated tests (`python -m unittest test_app -v`) | **8 passed, 0 failed** |
| Summary maths | income 50000 − expense 2000 = balance 48000 ✓ |
| Login required / wrong password rejected / users isolated | all passing |

See [`verified-run-2026-11-23.txt`](verified-run-2026-11-23.txt) for the full run log, and [`output.txt`](output.txt) for the recorded run.

## How to run (locally)

```bash
pip install -r requirements.txt
python app.py            # http://localhost:5000
python -m unittest test_app -v   # 8 tests, all passing
```

Or with Docker:

```bash
docker compose up --build
```

## Cloud architecture (deployment stage)

- **VPC** `10.0.0.0/16` with public / private subnets
- **ECR** → container image → **EC2** instances in private subnets
- **Application Load Balancer** + **Auto Scaling Group** (min 2 / desired 2 / max 4)
- **EBS** volume for persistent storage at `/data`
- **Security groups**: database / data tier reachable only from the app tier
- **CloudWatch**: logs, metrics, alarms and dashboard (agent config in `aws/`)
- Gunicorn, 4 workers, for concurrent users

Full plan: [`docs/AWS_DEPLOYMENT.md`](docs/AWS_DEPLOYMENT.md) · EC2 boot script: [`aws/user-data.sh`](aws/user-data.sh)

> The live AWS deployment is the next stage and has **not** been run yet — the app, Docker pack and deployment plan are ready; the live setup, CloudWatch wiring and load test are still pending.

## Tech

Python · Flask 3.0.3 · SQLite · Gunicorn · Docker · AWS (VPC, EC2, ALB, ASG, ECR, EBS, CloudWatch, IAM)

## Project structure

```
app.py / test_app.py        Flask app + tests
requirements.txt            Flask, gunicorn
Dockerfile, docker-compose.yml
docs/AWS_DEPLOYMENT.md      VPC, security groups, ALB + ASG, CloudWatch alarms
aws/                        user-data.sh, cloudwatch-agent-config.json
CDIS-Project-10-Abstract.pdf/.docx
CDIS-Project-10-Review1-Presentation.pptx/.pdf
SYNOPSIS.md
```

## Team

| Member | Roll No. |
|---|---|
| Mekonda Abhi Sai Sagar | 2520090173 |
| M. Naman | 2520090194 |

**Guide:** Divya Priya Degala, CS&IT · **Team:** 9 · **Section:** 11

## Status

- [x] Flask app built and tested 8/8 (Review 1)
- [x] Abstract, 10-slide presentation, README, Docker/AWS pack ready
- [ ] Live AWS deployment + CloudWatch setup + load test + final report
- [ ] Upload the 3 PDFs (Abstract, Presentation, README) to the GitHub portal and print the abstract hardcopy — confirm whether done

## Licence

MIT — see [LICENSE](LICENSE).

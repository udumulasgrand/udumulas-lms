# 🏨 Udumula's Grand LMS — Deployment Information

This application is now configured for a **Single EC2 Instance** deployment using Docker Compose.

## 🚀 How it Works
1.  **Automatic Deployment**: Every time you push to the `master` branch, GitHub Actions will SSH into your EC2 instance and run `docker-compose up --build -d`.
2.  **Architecture**:
    *   **PostgreSQL**: Running as a Docker container (persisted in `pg_data` volume).
    *   **Backend**: FastAPI running on port 8000.
    *   **Frontend**: React + Nginx running on port 80.
    *   **Nginx Proxy**: The frontend container acts as a reverse proxy for the backend (`/api` -> `backend:8000`).

## 🔑 Required GitHub Secrets
Ensure these are set in your GitHub Repository settings:
*   `EC2_HOST`: The Public IP of your EC2 instance.
*   `EC2_USERNAME`: Usually `ec2-user`.
*   `EC2_SSH_KEY`: Your private `.pem` key content.

## 🛠️ Management Commands (Run on EC2)
```bash
cd /opt/udumulas-lms
docker-compose ps         # Check status
docker-compose logs -f    # View logs
docker-compose restart    # Restart services
```

## 💰 Cost
*   **EC2 Instance**: Only charge (~$8/month for t3.micro).
*   **No RDS charges**.
*   **No App Runner charges**.

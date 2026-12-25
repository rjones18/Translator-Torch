# 🔥 Translator Torch

Translate text into **18 languages** and hear it read aloud by a **native neural voice**. Runs on **Amazon ECS (Fargate)** behind an HTTPS load balancer, with **Amazon Translate** and **Amazon Polly**, deployed by **Terraform** from **GitHub Actions** with keyless OIDC auth.

🌐 https://translator-app.reggiestestdomain.com · 🎥 [Original demo](https://youtu.be/qey70KKCWTg)

## Features

- **Translate as you type**, or press <kbd>Ctrl</kbd>/<kbd>⌘</kbd> + <kbd>Enter</kbd>. The source language is **detected automatically** (or pick it)
- **18 target languages**, each read aloud by its own native Polly neural voice: Arabic, Chinese, Czech, Danish, Dutch, English, Finnish, French, German, Italian, Japanese, Korean, Norwegian, Polish, Portuguese, Spanish, Swedish, Turkish
- **Listen to both sides**: the translation and the original's pronunciation, at 0.75× / 1× / 1.25×, with an MP3 download
- **Swap** languages, **copy**, and **share a link** that reopens the same translation
- **Recent translations** and one-tap chips for the languages you use most (kept in your browser only)
- Light, dark or system theme; mobile-first; keyboard and screen-reader accessible

## Architecture

```mermaid
flowchart LR
  U[Browser] -->|HTTPS| R53[Route 53<br/>translator-app.reggiestestdomain.com]
  R53 --> ALB[Application Load Balancer<br/>HTTPS · ACM · HTTP→HTTPS redirect]
  ALB --> AR[ECS Fargate: translator-app-dev<br/>Flask · gunicorn · non-root]
  AR -->|TranslateText, source=auto| T[Amazon Translate]
  T -.->|language detection| C[Amazon Comprehend]
  AR -->|SynthesizeSpeech, neural voice| P[Amazon Polly]
  subgraph GA [GitHub Actions: push to main]
    TS[tests + pip-audit + Snyk] --> B[build image] --> S[smoke-test container] --> E[push to ECR :sha] --> TF[terraform apply image_tag=sha] --> V[verify live]
  end
  E -.-> ECR[(ECR)]
  TF -.-> AR
```

The page is plain HTML, CSS and ES modules served by Flask: no frameworks, CDNs or third-party scripts. The server exposes two JSON endpoints (`/api/translate`, `/api/speech`) and `/healthz`, which the load balancer health-checks.

Infrastructure comes from the reusable [AWS-ECS-TERRAFORM-MODULE](https://github.com/rjones18/AWS-ECS-TERRAFORM-MODULE) (pinned to `v1.1.0`): cluster, Fargate service, task definition, load balancer, security groups, logs and the task's IAM roles. One task (0.25 vCPU, 512 MB) runs in the default VPC's public subnets with a public IP, which avoids a NAT gateway; its security group only accepts traffic from the load balancer.

## Security and reliability

| Control | Implementation |
|---|---|
| Keyless deploys | GitHub's OIDC token is exchanged for the `github-actions-Translator-Torch` role. No AWS keys exist. The role trusts only `main` of this repo and can only manage this app's resources: its state file, ECR repo, `translator-app-*` ECS cluster, service and load balancer, security groups in the default VPC only, its IAM roles and DNS records under `translator-app.` |
| Least-privilege runtime | The ECS task role can call exactly `translate:TranslateText`, `comprehend:DetectDominantLanguage` (used by auto-detect) and `polly:SynthesizeSpeech` |
| Strict CSP | `default-src 'self'`, no inline scripts or styles, plus `frame-ancestors 'none'`, HSTS and `nosniff` |
| Input validation | Text is capped at 1,000 characters; languages must come from an allow-list; the DOM is only written through `textContent` |
| Cost protection | A single Fargate task with no autoscaling caps compute spend. Per-visitor rate limits (60 translations, 20 speech clips per minute; 429 with `Retry-After`) bound Translate/Polly usage; they're exact because gunicorn runs one worker process (threads handle concurrency). Repeat translations and audio are cached |
| Privacy | Share links carry the text in the URL fragment, which browsers never send to the server. History stays in the visitor's browser |
| Robustness | 3 s connect / 10 s read timeouts with standard retries. AWS errors become friendly messages (e.g. "Couldn't tell which language that is") while details go to the logs |
| Hardened container | `python:3.13-slim` pinned by digest, non-root user, only the app files copied in |
| Supply chain | Python dependencies pinned and scanned with `pip-audit`; GitHub Actions pinned to commit SHAs; Snyk IaC scan on every run |
| Observability | One JSON log line per request (`severity`, `path`, `status`, `latency_ms`) |

## Pipeline

`.github/workflows/main.yml`. Pull requests run step 1 only; pushes to `main` run everything:

1. Python tests (AWS mocked), JavaScript tests, `pip-audit` and a Snyk IaC scan
2. Build the image, stamped with the commit SHA
3. **Run the container on the runner and smoke-test it**: page, assets, headers, input validation, and a graceful JSON 502 with no AWS credentials
4. Push to ECR as `translator-app:<sha>` (no `latest`: every deploy maps to a commit)
5. `terraform plan` / `apply` with `image_tag=<sha>`, then wait for ECS to finish rolling out the new task
6. Verify the live service over HTTPS: health check, the deployed version, a real translation with auto-detect, and the HTTP→HTTPS redirect

**Roll back** by re-running the workflow for an earlier commit, or `terraform apply -var image_tag=<older-sha>`.

## Run locally

```bash
cd docker_build
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python app.py                               # http://127.0.0.1:8080 (uses your AWS credentials)
python -m unittest -v test_app              # offline: Translate and Polly are mocked
node --test tests/helpers.test.js           # history, share links, swap, counter
```

## Project history

The first version (January 2026) translated English into Spanish, French or Japanese. The 2027 rebuild:

- **Audio fixed:** "Play Audio" used to translate the translation *back into English* and read it with the English voice Joanna, so you never heard the target language. Each language now has its own native neural voice
- **App:** 3 → 18 languages, auto-detect, translate as you type, swap, share links, history, playback speed, dark mode, accessible mobile layout. Bootstrap CDN removed
- **Security:** keyless OIDC deploys with a least-privilege role (was long-lived keys with AdministratorAccess), CSP and security headers, input limits, rate limiting, a pinned non-root container (was an unpinned third-party base image)
- **Hosting:** App Runner → ECS Fargate with the reusable ECS module. App Runner stopped accepting new customers on April 30, 2026, and the account had no service running then, so it could no longer create one
- **Delivery:** immutable commit-tagged images deployed by Terraform (was `:latest` with auto-deploy), a container smoke test and a live check
- **Tests:** none → 26 Python and 8 JavaScript tests

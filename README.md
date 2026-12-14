# secondhandpost-alerts

Sends an email when secondhandpost.com lists a new item or restocks a sold-out item.

- `check.py` reads the public catalog JSON, compares it to `seen.json`, and sends one email.
- `.github/workflows/check.yml` runs the script every 5 minutes on GitHub Actions.
- `seen.json` stores the known products. The workflow updates it after each run.

## Secrets (repo Settings > Secrets and variables > Actions)

- `GMAIL_USER`: Gmail address that sends the email.
- `GMAIL_APP_PASSWORD`: Gmail app password for that account.
- `ALERT_TO`: address that receives the email.

## Local test

    python3 check.py --dry-run

The first run saves a baseline and sends no email.

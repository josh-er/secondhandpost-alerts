# secondhandpost-alerts

Project notes. Read this first before you make changes.

## Purpose

Send an email when secondhandpost.com lists a new item or restocks a sold-out item.
The site runs on Shopify.

## How it works

- `check.py` reads the public catalog JSON at `/collections/all-products/products.json?limit=250&page=N`.
- It compares the catalog to `seen.json` (product ID, title, handle, created_at, price, available).
- It sends one email that lists NEW items and BACK IN STOCK items.
- The email is sent before `seen.json` is saved. If the send fails, the next run tries again.
- `.github/workflows/check.yml` runs the script every 5 minutes on GitHub Actions.
- The "Save state" step commits `seen.json` back to main when it changes.
- Code uses only the Python standard library.

## Secrets (GitHub Actions secrets, never in the repo)

- `GMAIL_USER`: Gmail address that sends the email.
- `GMAIL_APP_PASSWORD`: Gmail app password for that account.
- `ALERT_TO`: optional. If it is not set, the email goes to `GMAIL_USER`.

## Decisions and reasons

- The script reads the whole catalog and does not use `sort_by`. The site's robots.txt blocks sort and filter URL parameters.
- The "new-additions" collection is not used. Restocked items do not always appear there.
- Back-in-stock alerts are on. An item that was sold out and is available again triggers an alert.
- An item that leaves the catalog is kept in `seen.json` as unavailable. If it comes back, it counts as a restock.
- The first run saves a baseline and sends no email.
- An empty catalog stops the run with an error. This prevents a false alert on every item.
- The repo is public because GitHub Actions is free only for public repos. A private repo gets 2,000 free minutes per month, and a 5-minute schedule needs about 8,600.
- The repo must hold no secrets and no personal data.
- Relisted items: an item already in `seen.json` whose `published_at` becomes newer, and that is available, triggers a RELISTED alert. Sold-out relists do not alert. The site's own "newest" sort probably uses the publish date, so this matches how the owner checks by hand.

## Bugs fixed

- The "Save state" step first used `git diff --quiet seen.json`. That check ignores untracked files, so the first baseline was never committed. It now uses `git status --porcelain seen.json`.

## Test method

1. Run `git pull --rebase`.
2. Delete one product entry from `seen.json` and push.
3. Run `gh workflow run check.yml` and watch it.
4. The log must show "Sent: secondhandpost: 1 new". An email must arrive.
5. The run puts the entry back in `seen.json`.

Local check without email: `python3 check.py --dry-run` (prints the email, does not write `seen.json`).

## Known limits

- GitHub's own scheduler skipped most runs (51 runs in 11 days). A cron-job.org job now starts the workflow every 5 minutes through the GitHub API (workflow_dispatch). It uses a fine-grained token with Actions write access to this repo only. The token expires about 1 year after 2026-12-25. If runs stop, check the cron-job.org failure notice and renew the token. The GitHub schedule stays as a backup.
- GitHub's Actions terms bar serverless computing and use unrelated to the software project. A website checker is a gray area. If GitHub restricts Actions, move the script to another host.
- GitHub disables scheduled workflows in a public repo after 60 days with no repo activity. `seen.json` changes often, which should prevent this. If emails stop, open the Actions tab and re-enable the workflow.
- Gmail may send alerts to spam. Check there first if an alert is missing.

## Status (2026-12-25)

Live. A cron-job.org timer starts a run every 5 minutes. Relisted-item alerts added. `actions/checkout` is at v5.

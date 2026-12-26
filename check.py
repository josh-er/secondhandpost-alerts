#!/usr/bin/env python3
"""Email an alert when secondhandpost.com lists a new item, restocks one, or relists one.

Reads the public Shopify catalog JSON, compares it to seen.json, and sends one
email that lists new products, products that changed from sold out to
available, and products that were published again while available. Uses only
the Python standard library.

Environment variables (not needed with --dry-run):
  GMAIL_USER          Gmail address that sends the email
  GMAIL_APP_PASSWORD  Gmail app password
  ALERT_TO            Address that receives the email (default: GMAIL_USER)
"""

import argparse
import json
import os
import smtplib
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from email.message import EmailMessage

SITE = "https://secondhandpost.com"
CATALOG_URL = SITE + "/collections/all-products/products.json?limit=250&page={page}"
STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "seen.json")
USER_AGENT = "secondhandpost-alerts/1.0 (personal new-item notifier)"
MAX_PAGES = 40


def http_get_json(url):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    last_error = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
            last_error = error
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"Fetch failed for {url}: {last_error}")


def fetch_catalog(source_file=None):
    """Return a list of raw product dicts for the whole catalog."""
    if source_file:
        with open(source_file, encoding="utf-8") as handle:
            return json.load(handle)["products"]
    products = []
    for page in range(1, MAX_PAGES + 1):
        data = http_get_json(CATALOG_URL.format(page=page))
        batch = data.get("products", [])
        if not batch:
            break
        products.extend(batch)
        time.sleep(1)
    return products


def normalize(raw_products):
    """Reduce each product to the fields we use. Key is the product ID as text."""
    result = {}
    for product in raw_products:
        variants = product.get("variants", [])
        prices = [float(v["price"]) for v in variants if v.get("price")]
        result[str(product["id"])] = {
            "title": product.get("title", ""),
            "handle": product.get("handle", ""),
            "created_at": product.get("created_at", ""),
            "published_at": product.get("published_at") or "",
            "price": min(prices) if prices else None,
            "available": any(v.get("available") for v in variants),
        }
    return result


def load_state():
    if not os.path.exists(STATE_FILE):
        return None
    with open(STATE_FILE, encoding="utf-8") as handle:
        data = json.load(handle)
    return data.get("products") or None


def save_state(products):
    with open(STATE_FILE, "w", encoding="utf-8") as handle:
        json.dump({"products": products}, handle, indent=1, sort_keys=True)
        handle.write("\n")


def parse_time(text):
    try:
        return datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None


def find_changes(previous, current):
    """Return (new_items, restocked_items, relisted_items), newest first."""
    new_items = []
    restocked = []
    relisted = []
    for product_id, item in current.items():
        old = previous.get(product_id)
        if old is None:
            new_items.append(item)
        elif item["available"] and not old.get("available", False):
            restocked.append(item)
        elif item["available"]:
            # Old entries from before this field existed have no time. They are skipped once.
            old_time = parse_time(old.get("published_at"))
            new_time = parse_time(item.get("published_at"))
            if old_time and new_time and new_time > old_time:
                relisted.append(item)
    newest_first = lambda item: item["created_at"]
    new_items.sort(key=newest_first, reverse=True)
    restocked.sort(key=newest_first, reverse=True)
    relisted.sort(key=lambda item: item["published_at"], reverse=True)
    return new_items, restocked, relisted


def merge_state(previous, current):
    """Keep products that left the catalog, marked unavailable.

    If one comes back later, it counts as a restock and not as an unknown item.
    """
    merged = dict(current)
    for product_id, old in previous.items():
        if product_id not in merged:
            merged[product_id] = dict(old, available=False)
    return merged


def format_line(item):
    price = f"${item['price']:.2f}" if item["price"] is not None else "price n/a"
    return f"- {item['title']} ({price})\n  {SITE}/products/{item['handle']}"


def build_email(new_items, restocked, relisted):
    sections = []
    parts = []
    if new_items:
        sections.append("NEW\n" + "\n".join(format_line(i) for i in new_items))
        parts.append(f"{len(new_items)} new")
    if restocked:
        sections.append("BACK IN STOCK\n" + "\n".join(format_line(i) for i in restocked))
        parts.append(f"{len(restocked)} back in stock")
    if relisted:
        sections.append("RELISTED\n" + "\n".join(format_line(i) for i in relisted))
        parts.append(f"{len(relisted)} relisted")
    subject = "secondhandpost: " + ", ".join(parts)
    return subject, "\n\n".join(sections) + "\n"


def send_email(subject, body):
    sender = os.environ["GMAIL_USER"]
    recipient = os.environ.get("ALERT_TO") or sender
    message = EmailMessage()
    message["From"] = sender
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as server:
        server.login(sender, os.environ["GMAIL_APP_PASSWORD"])
        server.send_message(message)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true",
                        help="Print the email. Do not send it. Do not write seen.json.")
    parser.add_argument("--source", help="Read catalog JSON from a local file (for tests).")
    args = parser.parse_args()

    current = normalize(fetch_catalog(args.source))
    if not current:
        # An empty catalog is almost surely an error. Stop before we alert on everything.
        print("Catalog is empty. Stopping without changes.", file=sys.stderr)
        return 1

    previous = load_state()
    if previous is None:
        print(f"First run. Saving {len(current)} products as the baseline. No email sent.")
        if not args.dry_run:
            save_state(current)
        return 0

    new_items, restocked, relisted = find_changes(previous, current)
    if new_items or restocked or relisted:
        subject, body = build_email(new_items, restocked, relisted)
        if args.dry_run:
            print(subject + "\n\n" + body)
        else:
            # Send first. If this fails, we do not save, so the next run tries again.
            send_email(subject, body)
            print(f"Sent: {subject}")
    else:
        print("No changes.")

    if not args.dry_run:
        save_state(merge_state(previous, current))
    return 0


if __name__ == "__main__":
    sys.exit(main())

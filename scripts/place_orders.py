#!/usr/bin/env python3
"""
Order Placement Automation Script
==================================
Reads a CSV file and places orders by calling the CDAPI POST endpoint
once per row. Logs all requests and responses to a timestamped log file.

Usage:
    python place_orders.py <path_to_csv>

Example:
    python place_orders.py sample_orders.csv
"""

import csv
import json
import logging
import os
import sys
from datetime import datetime

import requests

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

API_URL = "http://10.167.208.47:6784/api/v1/order/place"
HEALTH_URL = "http://10.167.208.47:6784/api/v1/health"

# Valid JWT token from jwt.io (HS256, secret = "secret")
JWT_TOKEN = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
    "eyJzdWIiOiIxMjM0NTY3ODkwIiwibmFtZSI6IkpvaG4gRG9lIiwiYWRtaW4iOnRydWUs"
    "ImlhdCI6MTUxNjIzOTAyMn0."
    "KMUFsIDTnFmyG3nMiGM6H9FNFUROf3wh7SmqJp-QV30"
)

HEADERS = {
    "Content-Type": "application/json",
    "Authorization": f"Bearer {JWT_TOKEN}",
}

# ---------------------------------------------------------------------------
# Hardcoded payload defaults (from sample curl)
# ---------------------------------------------------------------------------

DEFAULT_PAYLOAD = {
    "extended": {
        "ip_address": "10.167.210.33",
        "mac_or_device_id": "00:50:56:98:11:39",
    },
    "header": {
        "channel_id": 1,
        "client_id": "",          # <-- populated from CSV
        "number_of_decimals": 2,
        "source": 69,
        "timestamp": 0,
    },
    "order": {
        "algo_category": 0,
        "algo_id": 0,
        "book_type": "L",
        "buy_or_sell": "B",
        "client_code": "",        # <-- populated from CSV (same as client_id)
        "disclosed_qty": 0,
        "exchange_code": 3,
        "expiry_date": 0,
        "good_till_date": 0,
        "instrument_name": "",
        "order_initiator_id": "", # <-- populated from CSV (same as client_id)
        "order_life": "D",
        "order_no": "",
        "order_qty": 1,
        "order_type": "M",
        "pan_number": "",
        "participant_code": "",
        "participant_type": " ",
        "price": 177700,
        "product_code": 2,
        "product_flag": " ",
        "remarks": "NewOrder",
        "scrip_code": 3045,
        "series": "EQ",
        "strike_price": 0,
        "symbol": "SBIN",
        "terminal_id": "",        # <-- populated from CSV (same as client_id)
        "total_qty_remaining": 1,
        "trigger_price": 0,
        "unique_order_id": "",
        "user_ref_text": "",
    },
    "request_timestamp": 0,
    "transaction_id": "",         # <-- auto-generated per row
}


# ---------------------------------------------------------------------------
# Logging setup
# ---------------------------------------------------------------------------

def setup_logging() -> logging.Logger:
    """Create a logger that writes to both console and a timestamped log file."""
    log_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
    os.makedirs(log_dir, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = os.path.join(log_dir, f"order_run_{timestamp}.log")

    logger = logging.getLogger("order_placer")
    logger.setLevel(logging.DEBUG)

    # File handler — detailed
    fh = logging.FileHandler(log_file, encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    ))

    # Console handler — concise
    ch = logging.StreamHandler(sys.stdout)
    ch.setLevel(logging.INFO)
    ch.setFormatter(logging.Formatter("%(levelname)-8s | %(message)s"))

    logger.addHandler(fh)
    logger.addHandler(ch)

    logger.info(f"Log file: {log_file}")
    return logger


# ---------------------------------------------------------------------------
# Payload builder
# ---------------------------------------------------------------------------

def build_payload(client_id: str, row_number: int) -> dict:
    """
    Build the JSON payload for a single order placement.

    Starts from DEFAULT_PAYLOAD and overrides fields that come from the CSV.
    """
    import copy
    payload = copy.deepcopy(DEFAULT_PAYLOAD)

    # Fields populated from CSV
    payload["header"]["client_id"] = client_id
    payload["order"]["client_code"] = client_id
    payload["order"]["order_initiator_id"] = client_id
    payload["order"]["terminal_id"] = client_id

    # Auto-generate a unique transaction ID
    ts = datetime.now().strftime("%Y%m%d%H%M%S%f")
    payload["transaction_id"] = f"order-place-row{row_number}-{ts}"

    return payload


# ---------------------------------------------------------------------------
# API caller
# ---------------------------------------------------------------------------

def place_order(payload: dict, logger: logging.Logger) -> dict | None:
    """
    Send a POST request to the order placement API.

    Returns the response JSON on success, or None on failure.
    """
    logger.debug(f"REQUEST  URL: {API_URL}")
    logger.debug(f"REQUEST  HEADERS: {json.dumps(HEADERS, indent=2)}")
    logger.debug(f"REQUEST  BODY:\n{json.dumps(payload, indent=2)}")

    try:
        response = requests.post(API_URL, headers=HEADERS, json=payload, timeout=30)

        logger.debug(f"RESPONSE STATUS: {response.status_code}")
        logger.debug(f"RESPONSE BODY:\n{response.text}")

        if response.status_code >= 400:
            logger.error(
                f"API returned error status {response.status_code}: {response.text}"
            )
            return None

        try:
            return response.json()
        except ValueError:
            logger.warning("Response is not valid JSON, returning raw text.")
            return {"raw_response": response.text}

    except requests.exceptions.ConnectionError as e:
        logger.error(f"Connection error: {e}")
        return None
    except requests.exceptions.Timeout as e:
        logger.error(f"Request timed out: {e}")
        return None
    except requests.exceptions.RequestException as e:
        logger.error(f"Request failed: {e}")
        return None


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------

def check_health(logger: logging.Logger) -> bool:
    """Ping the health endpoint to verify the API is reachable."""
    logger.info(f"Checking API health at {HEALTH_URL} ...")
    try:
        resp = requests.get(HEALTH_URL, timeout=10)
        logger.info(f"Health check response: {resp.status_code} — {resp.text}")
        return resp.status_code == 200
    except requests.exceptions.RequestException as e:
        logger.error(f"Health check failed: {e}")
        return False


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    if len(sys.argv) < 2:
        print("Usage: python place_orders.py <path_to_csv>")
        sys.exit(1)

    csv_path = sys.argv[1]

    if not os.path.isfile(csv_path):
        print(f"Error: CSV file not found: {csv_path}")
        sys.exit(1)

    logger = setup_logging()
    logger.info("=" * 60)
    logger.info("Order Placement Automation — Starting")
    logger.info(f"CSV file: {os.path.abspath(csv_path)}")
    logger.info("=" * 60)

    # Optional health check
    check_health(logger)

    # Read CSV and process each row
    success_count = 0
    failure_count = 0

    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)

        # Validate that client_id column exists
        if reader.fieldnames is None or "client_id" not in reader.fieldnames:
            logger.error(
                f"CSV must contain a 'client_id' column. "
                f"Found columns: {reader.fieldnames}"
            )
            sys.exit(1)

        for row_number, row in enumerate(reader, start=1):
            client_id = row["client_id"].strip()

            logger.info("-" * 50)
            logger.info(f"ROW {row_number}: client_id = {client_id}")

            if not client_id:
                logger.warning(f"ROW {row_number}: Skipping — empty client_id")
                failure_count += 1
                continue

            payload = build_payload(client_id, row_number)
            result = place_order(payload, logger)

            if result is not None:
                logger.info(f"ROW {row_number}: ✅ Order placed successfully")
                success_count += 1
            else:
                logger.error(f"ROW {row_number}: ❌ Order placement FAILED")
                failure_count += 1

    # Summary
    total = success_count + failure_count
    logger.info("=" * 60)
    logger.info("Run Complete — Summary")
    logger.info(f"  Total rows processed : {total}")
    logger.info(f"  Successful           : {success_count}")
    logger.info(f"  Failed               : {failure_count}")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()

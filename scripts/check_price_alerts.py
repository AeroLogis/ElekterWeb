#!/usr/bin/env python3
import json
import math
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
PRICES_FILE = ROOT / "public" / "prices.json"
PROJECT_ID = "elekterweb"
SITE_URL = "https://elekterweb.web.app"
ESTONIA_TZ = ZoneInfo("Europe/Tallinn")
INTERVAL = timedelta(minutes=15)


def price_to_cents(price):
    return (price / 10.0) * 1.24


def current_price_point(prices, now):
    for item in prices:
        timestamp = item.get("timestamp")
        price = item.get("price")
        if (
            isinstance(timestamp, bool)
            or not isinstance(timestamp, (int, float))
            or not math.isfinite(timestamp)
            or isinstance(price, bool)
            or not isinstance(price, (int, float))
            or not math.isfinite(price)
        ):
            continue

        timestamp_seconds = timestamp / 1000 if timestamp >= 100_000_000_000 else timestamp
        start = datetime.fromtimestamp(timestamp_seconds, timezone.utc)
        if start <= now < start + INTERVAL:
            return {"start": start, "price_cents": price_to_cents(price)}
    return None


def should_notify(alert, price_point):
    if alert.get("armed") is not True:
        return False

    threshold = alert.get("thresholdCents")
    armed_at = alert.get("armedAt")
    if (
        isinstance(threshold, bool)
        or not isinstance(threshold, (int, float))
        or not math.isfinite(threshold)
        or not isinstance(armed_at, datetime)
    ):
        return False

    if armed_at.tzinfo is None:
        armed_at = armed_at.replace(tzinfo=timezone.utc)

    return (
        price_point["start"] >= armed_at
        and price_point["price_cents"] < threshold
    )


def format_price(value):
    return f"{value:.2f}".replace(".", ",")


def send_alert(document, alert, price_point):
    from firebase_admin import exceptions, firestore, messaging

    token = alert.get("token")
    if not isinstance(token, str) or not token:
        document.reference.update({
            "armed": False,
            "notificationStatus": "failed",
            "lastError": "missing-token",
        })
        print(f"Teavitusdokumendil {document.id} puudub seadme token; lülitasin välja.")
        return False

    start_local = price_point["start"].astimezone(ESTONIA_TZ)
    end_local = (price_point["start"] + INTERVAL).astimezone(ESTONIA_TZ)
    document.reference.update({
        "armed": False,
        "notificationStatus": "sending",
        "notifiedSlotStart": price_point["start"],
        "sendingAt": firestore.SERVER_TIMESTAMP,
        "updatedAt": firestore.SERVER_TIMESTAMP,
    })
    message = messaging.Message(
        token=token,
        notification=messaging.Notification(
            title="Elekter: hind on alla sinu piiri",
            body=(
                f"Algas periood {start_local:%H:%M}–{end_local:%H:%M}: "
                f"{format_price(price_point['price_cents'])} s/kWh."
            ),
        ),
        data={"url": SITE_URL, "slotStart": price_point["start"].isoformat()},
        webpush=messaging.WebpushConfig(
            fcm_options=messaging.WebpushFCMOptions(link=SITE_URL)
        ),
    )

    try:
        message_id = messaging.send(message)
    except messaging.UnregisteredError:
        document.reference.update({
            "notificationStatus": "failed",
            "lastError": "registration-token-not-registered",
        })
        print(f"Teavitusdokumendil {document.id} on aegunud token; lülitasin välja.")
        return False
    except exceptions.FirebaseError:
        document.reference.update({
            "notificationStatus": "failed",
            "lastError": "send-failed",
        })
        raise

    document.reference.update({
        "notificationStatus": "sent",
        "notifiedAt": firestore.SERVER_TIMESTAMP,
        "messageId": message_id,
    })
    print(f"Saadetud teavitus dokumendile {document.id}.")
    return True


def main():
    service_account_json = os.environ.get("FIREBASE_SERVICE_ACCOUNT_ELEKTERWEB")
    if not service_account_json:
        raise SystemExit("GitHubi saladus FIREBASE_SERVICE_ACCOUNT_ELEKTERWEB puudub.")

    try:
        service_account = json.loads(service_account_json)
    except json.JSONDecodeError as error:
        raise SystemExit("Firebase’i teenusekonto saladus pole korrektne JSON.") from error

    if not isinstance(service_account, dict):
        raise SystemExit("Firebase’i teenusekonto saladuse vorm on vigane.")

    now = datetime.now(timezone.utc)
    try:
        with PRICES_FILE.open(encoding="utf-8") as file:
            payload = json.load(file)
    except (OSError, json.JSONDecodeError) as error:
        raise SystemExit(f"Hinnainfo lugemine ebaõnnestus: {error}") from error

    prices = payload.get("data", {}).get("ee") if isinstance(payload, dict) else None
    price_point = current_price_point(prices, now) if isinstance(prices, list) else None
    if price_point is None:
        raise SystemExit("Eleringi vastuses ei leitud praeguse 15-minutilise perioodi hinda.")

    import firebase_admin
    from firebase_admin import credentials, firestore

    firebase_app = firebase_admin.initialize_app(
        credentials.Certificate(service_account),
        {"projectId": PROJECT_ID},
    )
    db = firestore.client(app=firebase_app)
    alerts = db.collection("alerts").where("armed", "==", True).stream()
    sent = 0

    for document in alerts:
        alert = document.to_dict() or {}
        if should_notify(alert, price_point):
            sent += send_alert(document, alert, price_point)

    print(
        "Kontrollitud perioodi hind: "
        f"{format_price(price_point['price_cents'])} s/kWh; "
        f"saadetud teavitusi: {sent}."
    )


if __name__ == "__main__":
    main()

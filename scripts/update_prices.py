#!/usr/bin/env python3
import json
import math
import os
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "public" / "prices.json"


def main():
    now = datetime.now(timezone.utc)
    start = (now - timedelta(days=1)).strftime("%Y-%m-%dT00:00:00Z")
    end = (now + timedelta(days=2)).strftime("%Y-%m-%dT23:59:59Z")
    query = urlencode({"start": start, "end": end})
    request = Request(
        f"https://dashboard.elering.ee/api/nps/price?{query}",
        headers={"User-Agent": "ElekterWeb price updater/1.0"},
    )

    try:
        with urlopen(request, timeout=30) as response:
            payload = json.load(response)
    except (URLError, TimeoutError, json.JSONDecodeError) as error:
        raise SystemExit(f"Eleringi hinnapäring ebaõnnestus: {error}") from error

    if not isinstance(payload, dict):
        raise SystemExit("Eleringi vastus polnud JSON-objekt.")

    prices = payload.get("data", {}).get("ee")
    if not payload.get("success") or not isinstance(prices, list) or len(prices) < 96:
        raise SystemExit("Eleringi vastus oli vigane või sisaldas liiga vähe Eesti hindu.")

    for item in prices:
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("timestamp"), (int, float))
            or isinstance(item.get("price"), bool)
            or not isinstance(item.get("price"), (int, float))
            or not math.isfinite(item["price"])
        ):
            raise SystemExit("Eleringi vastuses leidus vigane hinnapunkt.")

    payload["generatedAt"] = now.isoformat(timespec="seconds")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=OUTPUT.parent, delete=False
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            json.dump(payload, temporary_file, ensure_ascii=False, separators=(",", ":"))
            temporary_file.write("\n")
        os.replace(temporary_path, OUTPUT)
    finally:
        if temporary_path and temporary_path.exists():
            temporary_path.unlink()

    print(f"Salvestatud {len(prices)} hinnapunkti faili {OUTPUT.name}.")


if __name__ == "__main__":
    main()

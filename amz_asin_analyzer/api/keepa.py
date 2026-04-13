"""Keepa API — product history, offers, buy box data."""
import datetime
import requests
from ..config import get_keepa_key

KEEPA_BASE = "https://api.keepa.com"
KEEPA_EPOCH = datetime.datetime(2011, 1, 1)


def keepa_time_to_dt(keepa_minutes: int) -> datetime.datetime:
    """Convert Keepa time (minutes since 2011-01-01) to datetime."""
    return KEEPA_EPOCH + datetime.timedelta(minutes=keepa_minutes)


def get_product(asin: str, domain: int = 1) -> dict:
    """Get full product data with history, offers, buy box, and stock info."""
    resp = requests.get(f"{KEEPA_BASE}/product", params={
        "key": get_keepa_key(),
        "domain": domain,
        "asin": asin,
        "history": 1,
        "offers": 20,
        "buybox": 1,
        "stock": 1,
        "stats": 180,
    }, timeout=30)
    resp.raise_for_status()
    data = resp.json()

    tokens_left = data.get("tokensLeft", "?")
    if not data.get("products"):
        raise ValueError(f"No product data returned for {asin}. Tokens left: {tokens_left}")

    return data["products"][0], tokens_left


def parse_buy_box_price_history(product: dict, since: datetime.datetime | None = None) -> list[dict]:
    """Extract Buy Box price history. Returns [{timestamp, price}, ...]."""
    csv_data = product.get("csv", [])
    bb_prices = csv_data[18] if len(csv_data) > 18 and csv_data[18] else []

    entries = []
    for i in range(0, len(bb_prices), 2):
        if i + 1 >= len(bb_prices):
            break
        kt = bb_prices[i]
        price = bb_prices[i + 1]
        ts = keepa_time_to_dt(kt)
        if since and ts < since:
            continue
        entries.append({
            "timestamp": ts,
            "price": price / 100 if price > 0 else None,
            "raw_price": price,
        })

    return entries


def parse_buy_box_seller_history(product: dict, since: datetime.datetime | None = None) -> list[dict]:
    """Extract Buy Box winner history. Returns [{timestamp, seller_id}, ...]."""
    bb_hist = product.get("buyBoxSellerIdHistory", [])
    entries = []

    for i in range(0, len(bb_hist), 2):
        if i + 1 >= len(bb_hist):
            break
        kt_str = bb_hist[i]
        seller = bb_hist[i + 1]
        try:
            kt = int(kt_str)
        except (ValueError, TypeError):
            continue
        ts = keepa_time_to_dt(kt)
        if since and ts < since:
            continue
        entries.append({
            "timestamp": ts,
            "seller_id": seller if seller != "-1" else None,
        })

    return entries


def parse_new_3p_price_history(product: dict, since: datetime.datetime | None = None) -> list[dict]:
    """Extract New 3P lowest price history."""
    csv_data = product.get("csv", [])
    prices = csv_data[1] if len(csv_data) > 1 and csv_data[1] else []

    entries = []
    for i in range(0, len(prices), 2):
        if i + 1 >= len(prices):
            break
        kt = prices[i]
        price = prices[i + 1]
        ts = keepa_time_to_dt(kt)
        if since and ts < since:
            continue
        entries.append({
            "timestamp": ts,
            "price": price / 100 if price > 0 else None,
        })

    return entries


def parse_sales_rank_history(product: dict, since: datetime.datetime | None = None) -> list[dict]:
    """Extract sales rank history."""
    csv_data = product.get("csv", [])
    ranks = csv_data[3] if len(csv_data) > 3 and csv_data[3] else []

    entries = []
    for i in range(0, len(ranks), 2):
        if i + 1 >= len(ranks):
            break
        kt = ranks[i]
        rank = ranks[i + 1]
        ts = keepa_time_to_dt(kt)
        if since and ts < since:
            continue
        entries.append({"timestamp": ts, "rank": rank})

    return entries


def parse_offers(product: dict) -> list[dict]:
    """Extract seller offers with metadata."""
    raw_offers = product.get("offers", [])
    offers = []

    for o in raw_offers:
        last_seen_kt = o.get("lastSeen", 0)
        last_seen = keepa_time_to_dt(last_seen_kt) if last_seen_kt else None

        offers.append({
            "seller_id": o.get("sellerId", ""),
            "is_fba": o.get("isFBA", False),
            "is_prime": o.get("isPrime", False),
            "is_buy_box_winner": o.get("isBuyBoxWinner", False),
            "condition": o.get("condition", 0),
            "last_seen": last_seen,
        })

    return offers


def parse_current_stats(product: dict) -> dict:
    """Extract current pricing stats."""
    stats = product.get("stats", {})
    current = stats.get("current", [])

    result = {
        "title": product.get("title", ""),
        "brand": product.get("brand", ""),
        "category": product.get("categoryTree", []),
    }

    if current and len(current) > 10:
        result["amazon_price"] = current[0] / 100 if current[0] > 0 else None
        result["new_3p_price"] = current[1] / 100 if len(current) > 1 and current[1] > 0 else None
        result["buy_box_price"] = current[10] / 100 if current[10] > 0 else None

    return result

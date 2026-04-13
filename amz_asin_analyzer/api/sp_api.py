"""SP-API — live offers, competitive pricing, and order data."""
import csv
import gzip
import io
import time
import requests
from ..config import get_sp_api_creds
from .auth import get_access_token

SP_API_BASE = "https://sellingpartnerapi-na.amazon.com"


def _headers() -> dict:
    creds = get_sp_api_creds()
    token = get_access_token(creds["client_id"], creds["client_secret"], creds["refresh_token"])
    return {"x-amz-access-token": token, "Content-Type": "application/json"}


def _marketplace_id() -> str:
    return get_sp_api_creds()["marketplace_id"]


def _seller_id() -> str:
    return get_sp_api_creds()["seller_id"]


def get_live_offers(asin: str) -> dict:
    """Get live offers for an ASIN with full seller detail."""
    resp = requests.get(
        f"{SP_API_BASE}/products/pricing/v0/items/{asin}/offers",
        headers=_headers(),
        params={"MarketplaceId": _marketplace_id(), "ItemCondition": "New"},
        timeout=15,
    )
    resp.raise_for_status()
    payload = resp.json().get("payload", {})

    summary = payload.get("Summary", {})
    raw_offers = payload.get("Offers", [])

    offers = []
    for o in raw_offers:
        listing_price = float(o.get("ListingPrice", {}).get("Amount", 0))
        shipping = float(o.get("Shipping", {}).get("Amount", 0))
        fb = o.get("SellerFeedbackRating", {})

        offers.append({
            "listing_price": listing_price,
            "shipping": shipping,
            "landed_price": listing_price + shipping,
            "is_buy_box": o.get("IsBuyBoxWinner", False),
            "is_fba": o.get("IsFulfilledByAmazon", False),
            "is_featured": o.get("IsFeaturedMerchant", False),
            "feedback_count": fb.get("FeedbackCount", 0),
            "feedback_pct": fb.get("SellerPositiveFeedbackRating", 0),
            "ships_from_state": o.get("ShipsFrom", {}).get("State", ""),
            "ships_from_country": o.get("ShipsFrom", {}).get("Country", ""),
            "ship_min_hours": o.get("ShippingTime", {}).get("minimumHours", 0),
            "ship_max_hours": o.get("ShippingTime", {}).get("maximumHours", 0),
            "is_prime": o.get("PrimeInformation", {}).get("IsPrime", False),
        })

    # Buy Box price from summary
    bb_price = None
    for bbp in summary.get("BuyBoxPrices", []):
        if bbp.get("condition") == "New":
            bb_price = float(bbp.get("LandedPrice", {}).get("Amount", 0))
            break

    # Lowest prices
    lowest = {}
    for lp in summary.get("LowestPrices", []):
        fc = lp.get("fulfillmentChannel", "")
        landed = float(lp.get("LandedPrice", {}).get("Amount", 0))
        lowest[fc] = landed

    return {
        "total_offers": summary.get("TotalOfferCount", 0),
        "buy_box_price": bb_price,
        "lowest_amazon": lowest.get("Amazon"),
        "lowest_merchant": lowest.get("Merchant"),
        "offers": offers,
    }


def get_my_orders_for_asin(asin: str, days_back: int = 30) -> list[dict]:
    """Get your orders for a specific ASIN using the Reports API."""
    creds = get_sp_api_creds()
    headers = _headers()

    # Check for existing order report
    from datetime import datetime, timedelta, timezone
    start_date = (datetime.now(timezone.utc) - timedelta(days=days_back)).strftime("%Y-%m-%dT00:00:00Z")

    resp = requests.get(
        f"{SP_API_BASE}/reports/2021-06-30/reports",
        headers=headers,
        params={
            "reportTypes": "GET_FLAT_FILE_ALL_ORDERS_DATA_BY_ORDER_DATE_GENERAL",
            "processingStatuses": "DONE",
            "pageSize": 1,
            "createdSince": start_date,
        },
        timeout=15,
    )
    resp.raise_for_status()
    reports = resp.json().get("reports", [])

    if not reports:
        # Request a new report
        resp2 = requests.post(
            f"{SP_API_BASE}/reports/2021-06-30/reports",
            headers=headers,
            json={
                "reportType": "GET_FLAT_FILE_ALL_ORDERS_DATA_BY_ORDER_DATE_GENERAL",
                "marketplaceIds": [_marketplace_id()],
                "dataStartTime": start_date,
            },
            timeout=15,
        )
        resp2.raise_for_status()
        report_id = resp2.json()["reportId"]

        # Wait for it
        for _ in range(30):
            time.sleep(10)
            status_resp = requests.get(
                f"{SP_API_BASE}/reports/2021-06-30/reports/{report_id}",
                headers=_headers(), timeout=15,
            )
            status = status_resp.json()
            if status.get("processingStatus") == "DONE":
                doc_id = status["reportDocumentId"]
                break
        else:
            return []
    else:
        doc_id = reports[0]["reportDocumentId"]

    # Download report
    doc_resp = requests.get(
        f"{SP_API_BASE}/reports/2021-06-30/documents/{doc_id}",
        headers=_headers(), timeout=15,
    )
    doc_resp.raise_for_status()
    doc = doc_resp.json()

    content_resp = requests.get(doc["url"], timeout=60)
    compression = doc.get("compressionAlgorithm", "")
    if compression == "GZIP":
        content = gzip.decompress(content_resp.content).decode("utf-8", errors="replace")
    else:
        content = content_resp.text

    # Filter for target ASIN
    reader = csv.DictReader(io.StringIO(content), delimiter="\t")
    orders = []
    for row in reader:
        if row.get("asin") == asin:
            orders.append({
                "order_id": row.get("amazon-order-id", ""),
                "purchase_date": row.get("purchase-date", ""),
                "status": row.get("order-status", ""),
                "quantity": int(row.get("quantity", 1) or 1),
                "price": float(row.get("item-price", 0) or 0),
                "sku": row.get("sku", ""),
                "fulfillment": row.get("fulfillment-channel", ""),
                "ship_state": row.get("ship-state", ""),
            })

    orders.sort(key=lambda x: x["purchase_date"])
    return orders


def get_my_listing(asin: str) -> dict | None:
    """Find your listing for an ASIN and get current price/stock."""
    from urllib.parse import quote

    # First find the SKU via reports
    headers = _headers()
    seller_id = _seller_id()

    # Get latest listings report
    resp = requests.get(
        f"{SP_API_BASE}/reports/2021-06-30/reports",
        headers=headers,
        params={
            "reportTypes": "GET_MERCHANT_LISTINGS_ALL_DATA",
            "processingStatuses": "DONE",
            "pageSize": 1,
        },
        timeout=15,
    )
    resp.raise_for_status()
    reports = resp.json().get("reports", [])
    if not reports:
        return None

    doc_id = reports[0].get("reportDocumentId")
    doc_resp = requests.get(
        f"{SP_API_BASE}/reports/2021-06-30/documents/{doc_id}",
        headers=_headers(), timeout=15,
    )
    doc = doc_resp.json()
    content_resp = requests.get(doc["url"], timeout=60)
    content = content_resp.text

    reader = csv.DictReader(io.StringIO(content), delimiter="\t")
    for row in reader:
        if row.get("asin1") == asin:
            sku = row.get("seller-sku", "")
            # Get listing detail
            listing_resp = requests.get(
                f"{SP_API_BASE}/listings/2021-08-01/items/{seller_id}/{quote(sku, safe='')}",
                headers=_headers(),
                params={"marketplaceIds": _marketplace_id(), "includedData": "summaries,attributes,fulfillmentAvailability"},
                timeout=15,
            )
            if listing_resp.status_code != 200:
                return {"sku": sku, "price": float(row.get("price", 0) or 0), "quantity": int(row.get("quantity", 0) or 0)}

            data = listing_resp.json()
            attrs = data.get("attributes", {})
            fulfillment = attrs.get("fulfillment_availability", [])
            quantity = 0
            for fa in fulfillment:
                if fa.get("fulfillment_channel_code") == "DEFAULT":
                    quantity = fa.get("quantity", 0)

            return {
                "sku": sku,
                "price": float(row.get("price", 0) or 0),
                "quantity": quantity,
                "status": data.get("summaries", [{}])[0].get("status", []) if data.get("summaries") else [],
            }

    return None

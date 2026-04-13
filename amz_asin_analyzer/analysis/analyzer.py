"""Core ASIN analyzer — cross-references Keepa + SP-API data."""
import datetime
from collections import defaultdict

from ..api import keepa, sp_api


def analyze_asin(asin: str, days_back: int = 14) -> dict:
    """Full competitive analysis for an ASIN. Returns structured report."""
    since = datetime.datetime.now() - datetime.timedelta(days=days_back)

    report = {
        "asin": asin,
        "analyzed_at": datetime.datetime.now().isoformat(),
        "days_analyzed": days_back,
    }

    # 1. Keepa product data
    try:
        product, tokens_left = keepa.get_product(asin)
        report["keepa_tokens_left"] = tokens_left
        report["product"] = keepa.parse_current_stats(product)
        report["buy_box_prices"] = keepa.parse_buy_box_price_history(product, since)
        report["buy_box_sellers"] = keepa.parse_buy_box_seller_history(product, since)
        report["new_3p_prices"] = keepa.parse_new_3p_price_history(product, since)
        report["sales_rank"] = keepa.parse_sales_rank_history(product, since)
        report["keepa_offers"] = keepa.parse_offers(product)
    except Exception as e:
        report["keepa_error"] = str(e)

    # 2. SP-API live offers
    try:
        report["live_offers"] = sp_api.get_live_offers(asin)
    except Exception as e:
        report["live_offers_error"] = str(e)

    # 3. Your orders for this ASIN
    try:
        report["my_orders"] = sp_api.get_my_orders_for_asin(asin, days_back)
    except Exception as e:
        report["my_orders_error"] = str(e)

    # 4. Your listing
    try:
        report["my_listing"] = sp_api.get_my_listing(asin)
    except Exception as e:
        report["my_listing_error"] = str(e)

    # 5. Cross-reference analysis
    report["analysis"] = _build_analysis(report)

    return report


def _build_analysis(report: dict) -> dict:
    """Cross-reference all data sources into actionable intelligence."""
    analysis = {}

    # --- Buy Box price trend ---
    bb_prices = report.get("buy_box_prices", [])
    valid_prices = [p for p in bb_prices if p.get("price") is not None]
    if len(valid_prices) >= 2:
        first = valid_prices[0]["price"]
        last = valid_prices[-1]["price"]
        change = last - first
        change_pct = (change / first * 100) if first > 0 else 0
        analysis["price_trend"] = {
            "start_price": first,
            "current_price": last,
            "change": round(change, 2),
            "change_pct": round(change_pct, 1),
            "direction": "falling" if change < -0.5 else "rising" if change > 0.5 else "stable",
            "data_points": len(valid_prices),
        }

    # --- Buy Box war detection ---
    bb_sellers = report.get("buy_box_sellers", [])
    if bb_sellers:
        seller_wins = defaultdict(int)
        seller_timestamps = defaultdict(list)
        for entry in bb_sellers:
            sid = entry.get("seller_id")
            if sid:
                seller_wins[sid] += 1
                seller_timestamps[sid].append(entry["timestamp"])

        # Detect rapid flipping (war indicator)
        flip_count = 0
        for i in range(1, len(bb_sellers)):
            s1 = bb_sellers[i - 1].get("seller_id")
            s2 = bb_sellers[i].get("seller_id")
            if s1 and s2 and s1 != s2:
                time_diff = (bb_sellers[i]["timestamp"] - bb_sellers[i - 1]["timestamp"]).total_seconds()
                if time_diff < 86400:  # flipped within 24 hours
                    flip_count += 1

        suppression_count = sum(1 for e in bb_sellers if e.get("seller_id") is None)

        analysis["buy_box_war"] = {
            "seller_wins": dict(seller_wins),
            "total_flips": flip_count,
            "is_war": flip_count >= 5,
            "war_intensity": "high" if flip_count >= 10 else "medium" if flip_count >= 5 else "low",
            "suppression_events": suppression_count,
            "unique_sellers": len(seller_wins),
        }

        # Identify roles
        if seller_wins:
            sorted_sellers = sorted(seller_wins.items(), key=lambda x: -x[1])
            analysis["buy_box_war"]["dominant_seller"] = sorted_sellers[0][0]
            analysis["buy_box_war"]["dominant_wins"] = sorted_sellers[0][1]

            # Check who's still active vs disappeared
            keepa_offers = report.get("keepa_offers", [])
            active_cutoff = datetime.datetime.now() - datetime.timedelta(days=2)
            active_sellers = set()
            disappeared_sellers = set()
            for o in keepa_offers:
                sid = o.get("seller_id", "")
                ls = o.get("last_seen")
                if sid in seller_wins:
                    if ls and ls > active_cutoff:
                        active_sellers.add(sid)
                    elif ls:
                        disappeared_sellers.add(sid)

            analysis["buy_box_war"]["active_sellers"] = list(active_sellers)
            analysis["buy_box_war"]["disappeared_sellers"] = list(disappeared_sellers)

    # --- Aggressor identification ---
    new_3p = report.get("new_3p_prices", [])
    if new_3p and bb_sellers:
        # Find the first significant price drop
        price_drops = []
        for i in range(1, len(new_3p)):
            if new_3p[i]["price"] and new_3p[i - 1]["price"]:
                drop = new_3p[i - 1]["price"] - new_3p[i]["price"]
                drop_pct = drop / new_3p[i - 1]["price"] * 100
                if drop_pct > 5:
                    # Who won BB around this time?
                    drop_time = new_3p[i]["timestamp"]
                    closest_bb = None
                    for entry in bb_sellers:
                        if entry["timestamp"] <= drop_time and entry.get("seller_id"):
                            closest_bb = entry["seller_id"]
                    price_drops.append({
                        "timestamp": drop_time.isoformat(),
                        "from_price": new_3p[i - 1]["price"],
                        "to_price": new_3p[i]["price"],
                        "drop_pct": round(drop_pct, 1),
                        "likely_seller": closest_bb,
                    })

        if price_drops:
            analysis["aggressor"] = {
                "first_major_drop": price_drops[0],
                "total_major_drops": len(price_drops),
                "all_drops": price_drops[:10],
            }

    # --- Your sales correlated with BB wins ---
    my_orders = report.get("my_orders", [])
    my_listing = report.get("my_listing")
    seller_id = None
    try:
        from ..config import get_sp_api_creds
        seller_id = get_sp_api_creds()["seller_id"]
    except Exception:
        pass

    if my_orders:
        orders_by_day = defaultdict(lambda: {"count": 0, "qty": 0, "revenue": 0, "prices": set()})
        for o in my_orders:
            day = o["purchase_date"][:10]
            orders_by_day[day]["count"] += 1
            orders_by_day[day]["qty"] += o["quantity"]
            orders_by_day[day]["revenue"] += o["price"]
            if o["quantity"] > 0:
                orders_by_day[day]["prices"].add(round(o["price"] / o["quantity"], 2))

        # Match with BB wins
        bb_win_days = set()
        if seller_id and bb_sellers:
            for entry in bb_sellers:
                if entry.get("seller_id") == seller_id:
                    bb_win_days.add(entry["timestamp"].strftime("%Y-%m-%d"))

        daily_sales = []
        for day in sorted(orders_by_day.keys()):
            d = orders_by_day[day]
            daily_sales.append({
                "date": day,
                "orders": d["count"],
                "qty": d["qty"],
                "revenue": round(d["revenue"], 2),
                "avg_price": round(d["revenue"] / d["qty"], 2) if d["qty"] > 0 else 0,
                "had_buy_box": day in bb_win_days,
            })

        analysis["my_sales"] = {
            "total_orders": len(my_orders),
            "total_qty": sum(o["quantity"] for o in my_orders),
            "total_revenue": round(sum(o["price"] for o in my_orders), 2),
            "daily": daily_sales,
            "bb_correlation": all(d["had_buy_box"] for d in daily_sales if d["orders"] > 0) if daily_sales else None,
        }

    if my_listing:
        analysis["my_position"] = {
            "sku": my_listing.get("sku", ""),
            "current_price": my_listing.get("price"),
            "stock": my_listing.get("quantity"),
        }

    # --- Live offer landscape ---
    live = report.get("live_offers", {})
    if live and live.get("offers"):
        offers = live["offers"]
        analysis["offer_landscape"] = {
            "total_offers": live.get("total_offers", len(offers)),
            "buy_box_price": live.get("buy_box_price"),
            "lowest_fba": min((o["landed_price"] for o in offers if o["is_fba"]), default=None),
            "lowest_fbm": min((o["landed_price"] for o in offers if not o["is_fba"]), default=None),
            "fba_count": sum(1 for o in offers if o["is_fba"]),
            "fbm_count": sum(1 for o in offers if not o["is_fba"]),
            "bb_winner": next((o for o in offers if o["is_buy_box"]), None),
            "offers_detail": offers,
        }

    # --- Sales rank trend ---
    ranks = report.get("sales_rank", [])
    if ranks:
        recent = ranks[-10:]
        analysis["sales_rank_trend"] = {
            "current": recent[-1]["rank"] if recent else None,
            "recent_avg": round(sum(r["rank"] for r in recent) / len(recent)) if recent else None,
            "direction": "improving" if len(recent) >= 2 and recent[-1]["rank"] < recent[0]["rank"] else "declining" if len(recent) >= 2 and recent[-1]["rank"] > recent[0]["rank"] else "stable",
        }

    return analysis


def format_report_text(report: dict) -> str:
    """Format the analysis report as readable text for Claude Code."""
    lines = []
    asin = report["asin"]
    product = report.get("product", {})
    analysis = report.get("analysis", {})

    lines.append(f"# ASIN Analysis: {asin}")
    lines.append(f"**{product.get('title', 'Unknown')}** by {product.get('brand', '?')}")
    lines.append(f"Category: {' > '.join(c.get('name', '') for c in product.get('category', []))}")
    lines.append("")

    # Price trend
    pt = analysis.get("price_trend", {})
    if pt:
        lines.append(f"## Buy Box Price Trend")
        lines.append(f"- Direction: **{pt.get('direction', '?').upper()}**")
        lines.append(f"- Start: ${pt.get('start_price', '?'):.2f} -> Current: ${pt.get('current_price', '?'):.2f}")
        lines.append(f"- Change: ${pt.get('change', 0):.2f} ({pt.get('change_pct', 0):.1f}%)")
        lines.append("")

    # Buy Box war
    war = analysis.get("buy_box_war", {})
    if war:
        lines.append(f"## Buy Box Competition")
        lines.append(f"- War detected: **{'YES' if war.get('is_war') else 'NO'}** (intensity: {war.get('war_intensity', '?')})")
        lines.append(f"- Total BB flips: {war.get('total_flips', 0)}")
        lines.append(f"- Unique sellers in BB: {war.get('unique_sellers', 0)}")
        lines.append(f"- BB suppressions: {war.get('suppression_events', 0)}")
        lines.append(f"- Dominant seller: {war.get('dominant_seller', '?')} ({war.get('dominant_wins', 0)} wins)")
        if war.get("disappeared_sellers"):
            lines.append(f"- Sellers who disappeared: {', '.join(war['disappeared_sellers'])}")
        if war.get("active_sellers"):
            lines.append(f"- Still active: {', '.join(war['active_sellers'])}")
        lines.append("")

    # Aggressor
    agg = analysis.get("aggressor", {})
    if agg:
        first = agg.get("first_major_drop", {})
        lines.append(f"## Price War Aggressor")
        lines.append(f"- First major drop: ${first.get('from_price', '?'):.2f} -> ${first.get('to_price', '?'):.2f} ({first.get('drop_pct', '?')}%) on {first.get('timestamp', '?')[:10]}")
        lines.append(f"- Likely initiated by: {first.get('likely_seller', '?')}")
        lines.append(f"- Total major price drops: {agg.get('total_major_drops', 0)}")
        lines.append("")

    # Your sales
    sales = analysis.get("my_sales", {})
    if sales:
        lines.append(f"## Your Sales")
        lines.append(f"- Total: {sales.get('total_orders', 0)} orders, {sales.get('total_qty', 0)} units, ${sales.get('total_revenue', 0):.2f}")
        lines.append(f"- Sales only when you had Buy Box: **{'YES' if sales.get('bb_correlation') else 'NO' if sales.get('bb_correlation') is False else 'UNKNOWN'}**")
        if sales.get("daily"):
            lines.append(f"- Daily breakdown:")
            for d in sales["daily"]:
                bb = "BB" if d["had_buy_box"] else "--"
                lines.append(f"  - {d['date']}: {d['orders']} orders, {d['qty']} qty, ${d['revenue']:.2f} [{bb}]")
        lines.append("")

    # Your position
    pos = analysis.get("my_position", {})
    if pos:
        lines.append(f"## Your Position")
        lines.append(f"- SKU: {pos.get('sku', '?')}")
        lines.append(f"- Price: ${pos.get('current_price', 0):.2f}")
        lines.append(f"- Stock: {pos.get('stock', '?')} units")
        lines.append("")

    # Live offers
    landscape = analysis.get("offer_landscape", {})
    if landscape:
        lines.append(f"## Current Offer Landscape")
        lines.append(f"- Total offers: {landscape.get('total_offers', '?')}")
        lines.append(f"- Buy Box: ${landscape.get('buy_box_price', 0):.2f}")
        lines.append(f"- FBA: {landscape.get('fba_count', 0)} offers (lowest: ${landscape.get('lowest_fba', 0):.2f})" if landscape.get('lowest_fba') else f"- FBA: {landscape.get('fba_count', 0)} offers")
        lines.append(f"- FBM: {landscape.get('fbm_count', 0)} offers (lowest: ${landscape.get('lowest_fbm', 0):.2f})" if landscape.get('lowest_fbm') else f"- FBM: {landscape.get('fbm_count', 0)} offers")

        bb_winner = landscape.get("bb_winner")
        if bb_winner:
            lines.append(f"- BB winner: ${bb_winner['landed_price']:.2f} ({'FBA' if bb_winner['is_fba'] else 'FBM'}) | {bb_winner['feedback_count']} reviews, {bb_winner['feedback_pct']}% positive | Ships from {bb_winner['ships_from_state']}")
        lines.append("")

        lines.append("### All Offers:")
        for i, o in enumerate(landscape.get("offers_detail", [])):
            bb = " ** BB **" if o["is_buy_box"] else ""
            fba = "FBA" if o["is_fba"] else "FBM"
            prime = " [Prime]" if o["is_prime"] else ""
            lines.append(f"  [{i+1}] ${o['landed_price']:.2f} ({fba}){prime}{bb} | {o['feedback_count']} reviews, {o['feedback_pct']}% | {o['ships_from_state']}")
        lines.append("")

    # Sales rank
    rank = analysis.get("sales_rank_trend", {})
    if rank:
        lines.append(f"## Sales Rank")
        lines.append(f"- Current: #{rank.get('current', '?'):,}" if rank.get('current') else "- Current: ?")
        lines.append(f"- Trend: {rank.get('direction', '?')}")
        lines.append("")

    return "\n".join(lines)

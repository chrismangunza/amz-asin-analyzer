# Amz ASIN Analyzer

Competitive intelligence tool for Amazon sellers. Pulls data from Keepa + Amazon SP-API, cross-references Buy Box history, seller offers, your own sales data, and outputs a full battlefield analysis.

## What It Does

- **Buy Box price history** — tracks price movements over time
- **Buy Box war detection** — identifies when sellers are undercutting each other
- **Aggressor identification** — traces who started a price war
- **Seller tracking** — who's active, who disappeared (sold out), who retreated
- **Your sales correlation** — maps your orders to Buy Box win windows
- **Live offer landscape** — current offers ranked with feedback/shipping detail
- **Sales rank trend** — demand signals

## Requirements

- **Keepa API key** ($15/month at keepa.com)
- **Amazon SP-API credentials** (refresh token, client ID, client secret, seller ID)
- **Python 3.11+**

## Quick Start

```bash
# Clone
git clone https://github.com/yourusername/amz-asin-analyzer.git
cd amz-asin-analyzer

# Install
pip install -e .

# Setup (creates .env with your credentials)
asin-analyze setup

# Analyze an ASIN
asin-analyze analyze B0XXXXXXXXX

# With more history
asin-analyze analyze B0XXXXXXXXX --days 30

# Save report
asin-analyze analyze B0XXXXXXXXX --save report.md

# Raw JSON output
asin-analyze analyze B0XXXXXXXXX --json-output
```

## Using with Claude Code

The real power is using this with Claude Code. Instead of reading the raw output yourself, let Claude Code interpret it:

```
Analyze ASIN B0XXXXXXXXX using the asin-analyze tool.
Tell me:
1. Is there a price war happening?
2. Who started it?
3. Is the aggressor about to sell out?
4. What should I do with my price?
```

Claude Code will run the tool, read the structured data, and give you a strategic recommendation based on the full competitive picture.

## Output

The analyzer produces a structured report with:

```
# ASIN Analysis: B0XXXXXXXXX
**Product Name** by Brand

## Buy Box Price Trend
- Direction: FALLING
- Start: $27.95 -> Current: $21.99
- Change: -$5.96 (-21.3%)

## Buy Box Competition
- War detected: YES (intensity: high)
- Total BB flips: 12
- Dominant seller: AXXXXXXXXXX (7 wins)
- Sellers who disappeared: [AYYYYYYYYYYY]

## Price War Aggressor
- First major drop: $27.95 -> $22.55 on 2026-04-08
- Likely initiated by: AYYYYYYYYYYY

## Your Sales
- Total: 7 orders, 8 units, $184.50
- Sales only when you had Buy Box: YES

## Current Offer Landscape
- Total offers: 7
- Buy Box: $21.99
- [1] $21.99 (FBM) ** BB ** | 98 reviews, 40% | TX
- [2] $23.25 (FBM) | 88 reviews, 68% | MT
...
```

## How It Works

1. **Keepa API** — pulls product history, Buy Box price/seller history, offer data, sales rank
2. **SP-API Pricing** — gets live offers with feedback, shipping, Prime status
3. **SP-API Reports** — downloads your order history, filters for the target ASIN
4. **SP-API Listings** — gets your current price and stock level
5. **Cross-reference engine** — correlates your sales with BB wins, identifies aggressor from price drop timing, detects disappeared sellers

## Keepa Token Usage

Each analysis uses ~2-3 Keepa tokens (1 for product data with offers). The Keepa plan includes 50 tokens/minute refill. Monitor your balance in the output.

## License

MIT

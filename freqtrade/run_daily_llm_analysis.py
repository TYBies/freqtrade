#!/usr/bin/env python3
"""
Daily LLM Market Analysis Runner

Run this script daily (via cron or scheduler) to get fresh market analysis
from your LLM before trading starts.

Usage:
  python3 run_daily_llm_analysis.py

Cron Example (run daily at midnight):
  0 0 * * * cd /Users/toyin/Projects/bot/freqtrade && python3 run_daily_llm_analysis.py
"""

import sys
from pathlib import Path
from llm_market_agent import LLMMarketAgent
import json
from datetime import datetime
import requests

# Add freqtrade to path
sys.path.insert(0, str(Path(__file__).parent))


def get_live_market_data(pairs):
    """
    Fetch current market data from Binance for analysis
    """
    market_data = {}

    for pair in pairs:
        try:
            # Convert BTC/USDT to BTCUSDT for Binance API
            symbol = pair.replace('/', '')

            # Get 24h ticker data
            ticker_url = f"https://api.binance.com/api/v3/ticker/24hr?symbol={symbol}"
            response = requests.get(ticker_url)
            ticker = response.json()

            # Get 7-day trend (simplified - check if price is up or down from 7 days ago)
            # For production, you'd want historical kline data
            klines_url = f"https://api.binance.com/api/v3/klines?symbol={symbol}&interval=1d&limit=8"
            klines_response = requests.get(klines_url)
            klines = klines_response.json()

            price_7d_ago = float(klines[0][4])  # Close price 7 days ago
            current_price = float(ticker['lastPrice'])
            trend_7d = "UPTREND" if current_price > price_7d_ago else "DOWNTREND"

            market_data[pair] = {
                "price": float(ticker['lastPrice']),
                "change_24h": float(ticker['priceChangePercent']),
                "volume": float(ticker['quoteVolume']),
                "trend_7d": trend_7d
            }

            print(f"✓ Fetched data for {pair}: ${market_data[pair]['price']:,.2f} ({market_data[pair]['change_24h']:+.2f}%)")

        except Exception as e:
            print(f"✗ Failed to fetch {pair}: {e}")
            market_data[pair] = {
                "price": "N/A",
                "change_24h": "N/A",
                "volume": "N/A",
                "trend_7d": "N/A"
            }

    return market_data


def main():
    print("\n" + "="*60)
    print("🤖 LLM DAILY MARKET ANALYSIS")
    print("="*60)
    print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")

    # Load configuration
    config_path = Path(__file__).parent / "llm_config.json"
    with open(config_path, 'r') as f:
        config = json.load(f)

    print(f"LLM Backend: {config['llm_backend']}")
    print(f"Model: {config['model_name']}\n")

    # Initialize LLM agent
    agent = LLMMarketAgent(
        llm_backend=config["llm_backend"],
        model_name=config["model_name"]
    )

    # Get trading pairs from config
    # Load from config_1h.json to get the actual trading pairs
    trading_config_path = Path(__file__).parent / "user_data" / "config_1h.json"
    with open(trading_config_path, 'r') as f:
        trading_config = json.load(f)

    pairs = trading_config.get("exchange", {}).get("pair_whitelist", [
        "BTC/USDT", "ETH/USDT", "BNB/USDT", "SOL/USDT",
        "XRP/USDT", "ADA/USDT", "DOGE/USDT", "DOT/USDT", "AVAX/USDT"
    ])

    print(f"Analyzing {len(pairs)} trading pairs...\n")

    # Fetch live market data
    print("📊 Fetching live market data from Binance...\n")
    market_data = get_live_market_data(pairs)

    # Run LLM analysis
    print("\n🧠 Running LLM analysis...\n")
    result = agent.analyze_market(pairs, market_data)

    # Display results
    print("\n" + "="*60)
    print("📈 ANALYSIS RESULTS")
    print("="*60)
    print(f"\n💭 Sentiment: {result['sentiment']}")
    print(f"⚠️  Risk Level: {result['risk_level']}")
    print(f"🎯 Recommendation: {result['recommendation']}")
    print(f"📊 Confidence: {result['confidence']:.0%}")
    print(f"\n📝 Reasoning:\n   {result['reasoning']}")

    if result.get('coin_signals'):
        print("\n🪙 Coin-Specific Signals:")
        for pair, signal in result['coin_signals'].items():
            emoji = "✅" if signal == "BUY" else "⚠️" if signal == "NEUTRAL" else "❌"
            print(f"   {emoji} {pair}: {signal}")

    print(f"\n💾 Analysis saved to: user_data/llm_analysis/analysis_{datetime.now().strftime('%Y-%m-%d')}.json")
    print("\n" + "="*60)
    print("✅ Daily analysis complete!")
    print("="*60 + "\n")

    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n\n⚠️  Analysis interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

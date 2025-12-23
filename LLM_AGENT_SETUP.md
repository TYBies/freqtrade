# LLM Trading Agent Setup - Complete Guide

## Overview

Your trading bot now has an **LLM-powered intelligent agent** using QwQ-32B that analyzes market conditions and provides trading guidance. This system combines:

1. **QwQ-32B LLM** - Advanced reasoning model for market analysis
2. **Multi-timeframe technical analysis** - 4h + 1h trend confirmation
3. **Hybrid decision making** - Bot only trades when BOTH LLM and technical analysis approve

## Files Created

### 1. LLM Agent Core
- `llm_market_agent.py` - Flexible LLM agent supporting multiple backends
- `llm_config.json` - Configuration for easy model switching
- `run_daily_llm_analysis.py` - Daily market analysis runner

### 2. Trading Strategy
- `user_data/strategies/LLMSmartAgentEMA.py` - Hybrid LLM + technical strategy

### 3. Analysis Cache
- `user_data/llm_analysis/` - Daily analysis results (JSON files)

## Current Configuration

```json
{
  "llm_backend": "lmstudio",
  "model_name": "qwq-32b-preview"
}
```

**LM Studio running at:** http://127.0.0.1:1234

## How It Works

### Daily Analysis Workflow

1. **Fetch Live Market Data** - Gets current prices, volumes, trends from Binance
2. **LLM Analysis** - QwQ-32B analyzes market conditions and provides:
   - Overall Sentiment: BULLISH/BEARISH/NEUTRAL
   - Risk Level: LOW/MEDIUM/HIGH
   - Recommendation: AGGRESSIVE/NORMAL/CONSERVATIVE/PAUSE
   - Coin-specific signals: BUY/NEUTRAL/AVOID for each pair
   - Confidence score: 0.0 to 1.0

3. **Cache Results** - Saves analysis to `user_data/llm_analysis/analysis_YYYY-MM-DD.json`

### Trading Strategy Integration

The `LLMSmartAgentEMA` strategy implements a three-layer approval system:

**Layer 1: Higher Timeframe (4h)**
- Price above 50 EMA
- 50 EMA above 200 EMA
- ADX > 25 (strong trend)

**Layer 2: Entry Timeframe (1h)**
- Price above 50 EMA
- 9 EMA above 21 EMA
- ADX > 20
- Volatility reasonable (ATR < 5%)

**Layer 3: LLM Approval**
- Sentiment not BEARISH
- Recommendation not PAUSE
- Specific coin not marked AVOID

**Result:** Bot ONLY trades when all three layers approve = Maximum safety

## Usage

### Run Daily Analysis Manually

```bash
cd /Users/toyin/Projects/bot/freqtrade
python3 run_daily_llm_analysis.py
```

### Run Analysis Automatically (Cron)

Add to crontab to run daily at midnight:

```bash
crontab -e
```

Add this line:
```
0 0 * * * cd /Users/toyin/Projects/bot/freqtrade && /usr/bin/python3 run_daily_llm_analysis.py >> /tmp/llm_analysis.log 2>&1
```

### Switch to Different LLM Model

Edit `llm_config.json`:

```json
{
  "llm_backend": "ollama",
  "model_name": "qwq:32b"
}
```

or

```json
{
  "llm_backend": "openai",
  "model_name": "gpt-4o-mini"
}
```

### Deploy the LLM-Enhanced Strategy

```bash
cd /Users/toyin/Projects/bot/freqtrade

# Stop current bot
pkill -f "freqtrade trade"

# Start with LLM strategy
freqtrade trade --strategy LLMSmartAgentEMA -c user_data/config_1h.json
```

## Example Analysis Output

```
============================================================
📈 ANALYSIS RESULTS
============================================================

💭 Sentiment: BEARISH
⚠️  Risk Level: HIGH
🎯 Recommendation: PAUSE
📊 Confidence: 85%

📝 Reasoning:
   The overall market is showing a downtrend in most major
   cryptocurrencies, with negative 24-hour changes and high
   volatility. It's advisable to pause trading activities
   until the market stabilizes.

🪙 Coin-Specific Signals:
   ❌ BTC/USDT: AVOID
   ⚠️ ETH/USDT: NEUTRAL
   ❌ SOL/USDT: AVOID
```

In this scenario:
- LLM detected bearish market conditions
- Recommended PAUSE (bot won't enter new trades)
- Marked most coins as AVOID
- This protects your capital during unfavorable conditions!

## Supported LLM Backends

### 1. LM Studio (Current)
- **Pros:** Local, private, GUI-based, good performance on M3 Pro
- **Cons:** Requires manual model loading
- **Setup:** Already configured and running!

### 2. Ollama
- **Pros:** Local, command-line, auto-downloads models
- **Cons:** Requires separate installation
- **Setup:**
  ```bash
  brew install ollama
  ollama pull qwq:32b
  ```

### 3. OpenAI API
- **Pros:** Cloud-based, very fast, latest models
- **Cons:** Costs money, requires API key
- **Setup:**
  ```bash
  export OPENAI_API_KEY="sk-..."
  ```

### 4. Claude API (Anthropic)
- **Pros:** Excellent reasoning, good for trading analysis
- **Cons:** Costs money, requires API key
- **Setup:**
  ```bash
  export ANTHROPIC_API_KEY="sk-ant-..."
  ```

## Recommended Models

**For Local (Free):**
- QwQ-32B (current) - Best reasoning for trading
- Qwen2.5:32B - Good general performance
- Llama-3.2:8B - Lighter, faster

**For Cloud (Paid):**
- GPT-4o-mini - Fast and cheap ($0.15/M tokens)
- Claude-3.5-Sonnet - Excellent analysis
- GPT-4o - Most capable

## Monitoring

### View Latest Analysis

```bash
cat user_data/llm_analysis/analysis_$(date +%Y-%m-%d).json | python3 -m json.tool
```

### Check Analysis History

```bash
ls -lh user_data/llm_analysis/
```

### Test LLM Connection

```bash
python3 llm_market_agent.py
```

## Troubleshooting

### LLM Not Responding

1. Check LM Studio is running:
   ```bash
   curl http://127.0.0.1:1234/v1/models
   ```

2. Check model is loaded in LM Studio GUI

3. Restart LM Studio if needed

### Analysis Returns Fallback

If you see `"llm_backend": "fallback"`, it means the LLM call failed. Check:

1. Backend is running (LM Studio, Ollama, etc.)
2. Model name matches exactly in config
3. No network/firewall issues
4. Check error messages in console

### Bot Not Trading

This might be intentional! Check the latest analysis:

1. If LLM says `"recommendation": "PAUSE"` - Bot is protecting capital
2. If coins are marked `"AVOID"` - LLM detected unfavorable conditions
3. This is the agent doing its job!

## Next Steps

1. **Run daily analysis manually** to see how it performs
2. **Deploy the LLM strategy** when you're comfortable
3. **Set up cron job** for automated daily analysis
4. **Monitor performance** - does LLM improve results?
5. **Experiment with different models** if desired

## Benefits of This System

✅ **Risk Management** - LLM can say "PAUSE" during bad market conditions
✅ **Market Awareness** - Analyzes overall sentiment, not just technicals
✅ **Coin Filtering** - Identifies which specific coins to avoid
✅ **Flexible** - Easy to switch between different LLM models
✅ **Hybrid Approach** - Combines AI intelligence with proven technical analysis
✅ **Privacy** - Runs locally on your machine (with LM Studio/Ollama)
✅ **Transparent** - All analysis results saved as readable JSON

## Cost Comparison

**Local Models (LM Studio/Ollama):**
- Cost: $0
- Speed: ~10-30 seconds per analysis
- Privacy: 100% local

**Cloud APIs:**
- OpenAI GPT-4o-mini: ~$0.01 per analysis
- Claude-3.5-Sonnet: ~$0.05 per analysis
- Speed: 2-5 seconds per analysis
- Privacy: Data sent to provider

For daily analysis (once per day), even cloud APIs are very affordable!

---

**Status:** ✅ Fully functional and tested with live market data
**Last Updated:** 2025-12-23
**Author:** Claude (with your guidance)

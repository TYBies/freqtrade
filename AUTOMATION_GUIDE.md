# LLM Trading Bot - Automation Guide

## ✅ What's Automated

### 1. Daily LLM Market Analysis
- **Schedule**: Every day at midnight (00:00)
- **What it does**:
  - Fetches live market data from Binance
  - Sends to QwQ-32B for analysis
  - Saves results to `user_data/llm_analysis/analysis_YYYY-MM-DD.json`
- **Scheduler**: macOS launchd (survives reboots)
- **Log**: `/tmp/llm_analysis.log`

### 2. Trading Bot (24/7)
- **Strategy**: LLMSmartAgentEMA
- **Timeframe**: 1 hour
- **What it does**:
  - Checks market every hour for entry signals
  - Reads latest LLM analysis
  - Only trades when ALL three layers approve:
    1. 4h trend is bullish
    2. 1h entry signal triggered
    3. LLM approves (not PAUSE, not AVOID)
- **Log**: `trade_llm.log`

## 📊 Current Status

**Bot**: RUNNING (PID: 68815)
**Web UI**: http://127.0.0.1:8081
**Credentials**: TYTrader / TYbot2025!

**LLM Analysis**: ACTIVE
**Current Sentiment**: BEARISH
**Recommendation**: PAUSE (protecting capital)

## 📱 Quick Commands

### View Bot Status
```bash
ps aux | grep freqtrade
```

### View Bot Logs (Live)
```bash
cd /Users/toyin/Projects/bot/freqtrade
tail -f trade_llm.log
```

### View Latest LLM Analysis
```bash
cat user_data/llm_analysis/analysis_$(date +%Y-%m-%d).json | python3 -m json.tool
```

### Run LLM Analysis Manually
```bash
cd /Users/toyin/Projects/bot/freqtrade
python3 run_daily_llm_analysis.py
```

### Restart Bot
```bash
cd /Users/toyin/Projects/bot/freqtrade
pkill -f "freqtrade trade"
nohup freqtrade trade --strategy LLMSmartAgentEMA -c user_data/config_1h.json > trade_llm.log 2>&1 &
```

### Stop Bot
```bash
pkill -f "freqtrade trade"
```

## 🔧 Manage Scheduler

### Check Scheduler Status
```bash
launchctl list | grep freqtrade
```

### Stop Scheduler
```bash
launchctl unload /Users/toyin/Library/LaunchAgents/com.freqtrade.llm.analysis.plist
```

### Start Scheduler
```bash
launchctl load /Users/toyin/Library/LaunchAgents/com.freqtrade.llm.analysis.plist
```

### View Scheduler Logs
```bash
tail -f /tmp/llm_analysis.log
```

## 🔍 How It Works

### Daily Workflow (Midnight)
```
00:00 - Scheduler triggers
      ↓
Fetch live market data from Binance
      ↓
Send to QwQ-32B LLM for analysis
      ↓
LLM analyzes sentiment, risk, trends
      ↓
Save to user_data/llm_analysis/analysis_2025-12-23.json
```

### Hourly Trading Workflow
```
Every hour at :00 (01:00, 02:00, etc.)
      ↓
Bot checks 4h trend (bullish?)
      ↓
Bot checks 1h signals (EMA crossover?)
      ↓
Bot reads latest LLM analysis
      ↓
All 3 layers approve?
      ↓
YES → Execute trade
NO  → Wait for next hour
```

## 🛡️ Safety Features

### LLM Can Block Trading When:
- Market sentiment is BEARISH
- Risk level is HIGH
- Recommendation is PAUSE
- Specific coins are marked AVOID

### Current Protection:
Today's analysis shows BEARISH market with HIGH risk. Bot will:
- ❌ NOT enter any new trades
- ✅ Protect existing capital
- ⏸️ Wait for better market conditions

This is the agent doing its job!

## 📈 What to Expect

### When Market is Bearish (Today):
- No new trades
- Analysis updates daily
- Bot waits patiently

### When Market Turns Bullish:
- LLM detects positive sentiment
- Changes recommendation to NORMAL
- Marks coins as BUY
- Bot starts trading automatically

### Example Flow:
```
Day 1 (Today):
  Market: -2.5% (bearish)
  LLM: PAUSE
  Bot: No trades ✅

Day 2 (Tomorrow):
  Market: +1.5% (neutral)
  LLM: NORMAL
  Bot: Waits for signals

Day 3:
  Market: +3.5% (bullish)
  LLM: BUY BTC/ETH
  Bot: Executes trades when EMA crosses ✅
```

## 🔔 Notifications

The bot runs silently. To monitor:

1. **Check Web UI**: http://127.0.0.1:8081
2. **Check logs**: `tail -f trade_llm.log`
3. **Check analysis**: View latest JSON file

### Optional: Set up Telegram notifications
Edit `user_data/config_1h.json`:
```json
"telegram": {
  "enabled": true,
  "token": "YOUR_BOT_TOKEN",
  "chat_id": "YOUR_CHAT_ID"
}
```

## 🎯 Performance Tips

### For Best Results:
1. **Keep LM Studio running** - QwQ model needs to be loaded
2. **Check analysis daily** - Verify LLM is working correctly
3. **Monitor first week** - Observe how LLM guidance performs
4. **Adjust if needed** - Can switch to different LLM models

### Switch to Faster Model:
Edit `llm_config.json`:
```json
{
  "llm_backend": "lmstudio",
  "model_name": "qwen2.5:7b"  // Faster, uses less RAM
}
```

### Switch to Cloud API:
```json
{
  "llm_backend": "openai",
  "model_name": "gpt-4o-mini"  // Very fast, costs ~$0.01/day
}
```

Then set API key:
```bash
export OPENAI_API_KEY="sk-..."
```

## 🆘 Troubleshooting

### Bot Not Trading
**This is normal if:**
- LLM says PAUSE
- Market is BEARISH
- Coins are marked AVOID

**Check analysis:**
```bash
cat user_data/llm_analysis/analysis_$(date +%Y-%m-%d).json
```

### LLM Analysis Fails
**Check LM Studio:**
```bash
curl http://127.0.0.1:1234/v1/models
```

**If fails, restart LM Studio and reload QwQ-32B model**

### Scheduler Not Running
```bash
launchctl unload /Users/toyin/Library/LaunchAgents/com.freqtrade.llm.analysis.plist
launchctl load /Users/toyin/Library/LaunchAgents/com.freqtrade.llm.analysis.plist
```

### Bot Crashed
**Check logs:**
```bash
tail -100 trade_llm.log
```

**Restart:**
```bash
cd /Users/toyin/Projects/bot/freqtrade
pkill -f "freqtrade trade"
nohup freqtrade trade --strategy LLMSmartAgentEMA -c user_data/config_1h.json > trade_llm.log 2>&1 &
```

## 📚 Files Reference

### Configuration
- `llm_config.json` - LLM model settings
- `user_data/config_1h.json` - Trading bot config

### Strategies
- `user_data/strategies/LLMSmartAgentEMA.py` - Active strategy
- `user_data/strategies/DoubleEMACrossoverWithTrend.py` - Previous strategy

### Analysis
- `user_data/llm_analysis/` - Daily analysis cache
- `llm_market_agent.py` - LLM agent core

### Logs
- `trade_llm.log` - Bot logs
- `/tmp/llm_analysis.log` - Daily analysis logs

### Scheduler
- `/Users/toyin/Library/LaunchAgents/com.freqtrade.llm.analysis.plist` - macOS scheduler

## 🎉 Summary

You now have a **fully automated** LLM-powered trading system:

✅ **Intelligent**: QwQ-32B analyzes market daily
✅ **Automated**: No manual intervention needed
✅ **Safe**: Triple-layer approval system
✅ **Adaptive**: Pauses trading in bad markets
✅ **Flexible**: Easy to switch LLM models
✅ **Monitored**: Logs and web UI available

Just let it run and check the UI occasionally!

---

**Setup Date**: 2025-12-23
**Status**: ✅ Fully Operational

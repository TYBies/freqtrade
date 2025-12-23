#!/bin/bash

# Automation Setup Script for LLM Trading Bot
# This script sets up daily LLM analysis and starts the trading bot

set -e

echo "=========================================="
echo "LLM Trading Bot - Automation Setup"
echo "=========================================="
echo ""

# Get the directory where this script is located
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
cd "$SCRIPT_DIR"

# 1. Set up daily LLM analysis cron job
echo "📅 Setting up daily LLM market analysis..."

# Create a wrapper script for cron
cat > /tmp/run_llm_cron.sh << 'EOF'
#!/bin/bash
cd /Users/toyin/Projects/bot/freqtrade
/usr/bin/python3 run_daily_llm_analysis.py >> /tmp/llm_analysis.log 2>&1
EOF

chmod +x /tmp/run_llm_cron.sh

# Check if cron job already exists
CRON_CMD="0 0 * * * /tmp/run_llm_cron.sh"
if ! crontab -l 2>/dev/null | grep -q "run_llm_cron.sh"; then
    # Add to crontab
    (crontab -l 2>/dev/null; echo "$CRON_CMD") | crontab -
    echo "✅ Cron job added: Daily analysis at midnight"
else
    echo "ℹ️  Cron job already exists"
fi

# 2. Run initial analysis now
echo ""
echo "🧠 Running initial LLM market analysis..."
python3 run_daily_llm_analysis.py

# 3. Stop any existing trading bot
echo ""
echo "🛑 Stopping any existing trading bots..."
pkill -f "freqtrade trade" 2>/dev/null || echo "No existing bots running"
sleep 2

# 4. Start the LLM-powered trading bot
echo ""
echo "🚀 Starting LLM-powered trading bot..."
echo "   Strategy: LLMSmartAgentEMA"
echo "   Timeframe: 1h"
echo "   Mode: Dry run"
echo ""

nohup freqtrade trade \
    --strategy LLMSmartAgentEMA \
    -c user_data/config_1h.json \
    > trade_llm.log 2>&1 &

BOT_PID=$!
sleep 3

# 5. Verify bot is running
if ps -p $BOT_PID > /dev/null; then
    echo "✅ Bot started successfully! PID: $BOT_PID"
    echo ""
    echo "📊 Bot will check for trades every hour (1h candles)"
    echo "🧠 LLM analysis runs daily at midnight"
else
    echo "❌ Failed to start bot. Check trade_llm.log for errors"
    exit 1
fi

# 6. Display status
echo ""
echo "=========================================="
echo "📈 AUTOMATION STATUS"
echo "=========================================="
echo ""
echo "✅ Daily LLM Analysis: ENABLED"
echo "   Schedule: Every day at 00:00 (midnight)"
echo "   Log: /tmp/llm_analysis.log"
echo ""
echo "✅ Trading Bot: RUNNING"
echo "   Strategy: LLMSmartAgentEMA (with QwQ-32B guidance)"
echo "   Timeframe: 1 hour"
echo "   Process ID: $BOT_PID"
echo "   Log: $SCRIPT_DIR/trade_llm.log"
echo ""
echo "🔍 Current LLM Analysis:"
if [ -f "user_data/llm_analysis/analysis_$(date +%Y-%m-%d).json" ]; then
    python3 -c "
import json
with open('user_data/llm_analysis/analysis_$(date +%Y-%m-%d).json') as f:
    data = json.load(f)
    print(f\"   Sentiment: {data['sentiment']}\")
    print(f\"   Risk Level: {data['risk_level']}\")
    print(f\"   Recommendation: {data['recommendation']}\")
    print(f\"   Confidence: {data['confidence']:.0%}\")
"
fi
echo ""
echo "=========================================="
echo "📱 MONITORING COMMANDS"
echo "=========================================="
echo ""
echo "View bot logs:"
echo "  tail -f trade_llm.log"
echo ""
echo "View LLM analysis logs:"
echo "  tail -f /tmp/llm_analysis.log"
echo ""
echo "Check latest analysis:"
echo "  cat user_data/llm_analysis/analysis_\$(date +%Y-%m-%d).json | python3 -m json.tool"
echo ""
echo "View trading UI:"
echo "  http://127.0.0.1:8081"
echo "  Username: TYTrader"
echo "  Password: TYbot2025!"
echo ""
echo "Stop the bot:"
echo "  pkill -f 'freqtrade trade'"
echo ""
echo "=========================================="
echo "✅ Setup complete!"
echo "=========================================="
echo ""

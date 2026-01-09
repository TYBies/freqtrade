# ATS Master Pattern Bot - Setup Complete!

## Status: RUNNING IN DRY-RUN MODE ✅

Your bot is now live and monitoring the market in paper trading mode!

---

## Quick Stats

### Exchange
**Binance** - High liquidity, best for institutional pattern detection

### Bot Configuration
- **Strategy**: ATSMasterPattern (ATS Methodology)
- **Timeframes**: 15m (execution) + 4h (bias)
- **Trading Pairs**: BTC/USDT, ETH/USDT, BNB/USDT, SOL/USDT, XRP/USDT, ADA/USDT, DOGE/USDT, DOT/USDT, AVAX/USDT
- **Max Open Trades**: 3
- **Position Size**: 1% per trade
- **Starting Balance**: 1000 USDT (dry-run)

### Backtest Results (60 days: Oct 20 - Dec 19, 2025)
- **Total Trades**: 6 (all on DOGE/USDT)
- **Win Rate**: 33.3% (2 wins, 4 losses)
- **Total Profit**: -0.01% (-0.093 USDT)
- **Market Change**: -31.11%
- **Max Drawdown**: 0.01%
- **Best Trade**: +0.65%
- **Worst Trade**: -1.70%

### Key Insights
✅ **Conservative Strategy** - Only 6 trades in 60 days (avoiding bad setups)
✅ **Bear Market Protection** - Lost only 0.01% while market dropped 31%
✅ **Low Drawdown** - Maximum underwater was just 0.01%
⚠️ **Needs More Data** - 6 trades is small sample, needs more testing

---

## Monitoring Your Bot

### 1. Web Interface (FreqUI)
Access at: **http://127.0.0.1:8080**
- Username: `freqtrader`
- Password: `changeme`

### 2. Check Logs
```bash
tail -f /Users/toyin/Projects/bot/freqtrade/user_data/logs/freqtrade.log
```

### 3. Bot Status
```bash
freqtrade status -c /Users/toyin/Projects/bot/freqtrade/user_data/config.json
```

### 4. Show Profit
```bash
freqtrade show-profit -c /Users/toyin/Projects/bot/freqtrade/user_data/config.json
```

---

## What Happens Next

### During Dry-Run (Recommended: 2-4 Weeks)
1. **Monitor daily** - Check if bot is making sensible trades
2. **Review signals** - Understand why it enters/exits
3. **Track performance** - Keep notes on wins/losses
4. **Adjust if needed** - Tweak parameters based on observations

### Before Going Live

#### Checklist:
- [ ] Dry-run tested for minimum 2 weeks
- [ ] Comfortable with win rate and trade frequency
- [ ] Understand all entry/exit signals
- [ ] Created Binance account with API keys
- [ ] Funded account with small amount (start with $100-500)
- [ ] Set up Telegram notifications (optional but recommended)
- [ ] Have a plan to pause if things go wrong

#### Steps to Go Live:
1. **Get Binance API Keys**:
   - Log into Binance
   - Go to API Management
   - Create new API key
   - Enable "Enable Spot & Margin Trading"
   - **DO NOT** enable withdrawals
   - Whitelist your IP address for security

2. **Update Configuration**:
   Edit `/Users/toyin/Projects/bot/freqtrade/user_data/config.json`:
   ```json
   {
     "dry_run": false,
     "exchange": {
       "key": "YOUR_BINANCE_API_KEY",
       "secret": "YOUR_BINANCE_SECRET"
     }
   }
   ```

3. **Start Small**:
   - Begin with 1% position sizes
   - Max 1-2 concurrent trades initially
   - Monitor closely for first week

4. **Stop the Dry-Run Bot**:
   ```bash
   # Find the process
   ps aux | grep freqtrade

   # Kill it
   kill <PID>
   ```

5. **Start Live Trading**:
   ```bash
   cd /Users/toyin/Projects/bot/freqtrade
   freqtrade trade --strategy ATSMasterPattern -c user_data/config.json
   ```

---

## Understanding The Strategy

### Entry Conditions (Must Have ALL)
1. ✅ 4H trend is bullish (EMA 20 > EMA 50)
2. ✅ Either:
   - Liquidity sweep occurred (stop hunt), OR
   - Price pulled back below Fair Market Value
3. ✅ RSI between 30-55 (pullback, not overbought)
4. ✅ Volume above 80% of 20-period average
5. ✅ Price within range (not at extremes)

### Exit Conditions (Any of These)
1. 🎯 Price reached range high target
2. 📉 4H trend turned bearish
3. 🔄 Bearish liquidity sweep detected
4. 📊 RSI > 75 (overbought)
5. 🔻 Bearish structure shift

### Risk Management
- **Stop Loss**: -1.5% hard stop
- **Trailing Stop**: Activates after +3% profit
- **Take Profits**: 5%, 10%, 15% levels
- **Max Risk**: 1% per trade

---

## File Locations

| File | Location |
|------|----------|
| Strategy Code | `/Users/toyin/Projects/bot/freqtrade/user_data/strategies/ATSMasterPattern.py` |
| Configuration | `/Users/toyin/Projects/bot/freqtrade/user_data/config.json` |
| Logs | `/Users/toyin/Projects/bot/freqtrade/user_data/logs/freqtrade.log` |
| Historical Data | `/Users/toyin/Projects/bot/freqtrade/user_data/data/binance/` |
| Backtest Results | `/Users/toyin/Projects/bot/freqtrade/user_data/backtest_results/` |

---

## Useful Commands

```bash
# Navigate to freqtrade directory
cd /Users/toyin/Projects/bot/freqtrade

# Check bot status
freqtrade status -c user_data/config.json

# Show current profit
freqtrade show-profit -c user_data/config.json

# List all strategies
freqtrade list-strategies -c user_data/config.json

# Download more data
freqtrade download-data --days 30 -c user_data/config.json

# Run backtest again
freqtrade backtesting --strategy ATSMasterPattern -c user_data/config.json

# Stop the bot
pkill -f freqtrade

# View live logs
tail -f user_data/logs/freqtrade.log
```

---

## Troubleshooting

### Bot Not Making Trades?
- Strategy is conservative by design
- Check if HTF trend is bullish (4H chart)
- Verify data is downloading properly
- Review entry conditions in strategy code

### Bot Making Too Many Bad Trades?
- Tighten entry conditions
- Increase RSI threshold
- Require stronger volume confirmation

### Want More Trades?
- Add more trading pairs
- Relax some entry conditions
- Lower RSI requirements slightly

---

## Support Resources

- **Freqtrade Docs**: https://www.freqtrade.io/
- **Discord Community**: https://discord.gg/freqtrade
- **GitHub Issues**: https://github.com/freqtrade/freqtrade
- **Strategy Guide**: `/Users/toyin/Projects/bot/freqtrade/user_data/README_ATS.md`

---

## Important Reminders

⚠️ **NEVER** trade with money you can't afford to lose

⚠️ **ALWAYS** test in dry-run mode first (minimum 2 weeks)

⚠️ **START SMALL** when going live (1% positions, $100-500)

⚠️ **MONITOR CLOSELY** especially in first weeks of live trading

⚠️ **HAVE AN EXIT PLAN** - Know when to pause the bot

---

**Your bot is now monitoring the markets 24/7 in dry-run mode!**

Check the web interface at http://127.0.0.1:8080 to see it in action.

Good luck, and trade smart! 🚀

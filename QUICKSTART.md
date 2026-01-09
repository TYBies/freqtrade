# ATS Master Pattern Bot - Quick Reference

## Setup Complete! ✅

Your ATS Master Pattern trading bot has been set up and configured.

### What Was Created

1. **Strategy**: [freqtrade/user_data/strategies/ATSMasterPattern.py](freqtrade/user_data/strategies/ATSMasterPattern.py)
2. **Config**: [freqtrade/user_data/config.json](freqtrade/user_data/config.json)
3. **Guide**: [freqtrade/user_data/README_ATS.md](freqtrade/user_data/README_ATS.md)

### Exchange: Binance

We're using **Binance** because:
- Highest liquidity for BTC/USDT and ETH/USDT
- Best for detecting institutional "footprints"
- Reliable API and data quality
- Low trading fees

## Quick Commands

All commands should be run from the `freqtrade` directory:

```bash
cd /Users/toyin/Projects/bot/freqtrade
```

### 1. Download Data (First Time)

```bash
# Download 30 days of data for backtesting
freqtrade download-data --timeframes 15m 4h --days 30 -c user_data/config.json
```

### 2. Backtest

```bash
# Test the strategy on historical data
freqtrade backtesting --strategy ATSMasterPattern -c user_data/config.json
```

### 3. Dry Run (Paper Trading)

```bash
# Run the bot without real money (RECOMMENDED FIRST!)
freqtrade trade --strategy ATSMasterPattern -c user_data/config.json
```

### 4. List Available Strategies

```bash
freqtrade list-strategies -c user_data/config.json
```

### 5. Plot Results (After Backtesting)

```bash
freqtrade plot-dataframe --strategy ATSMasterPattern -c user_data/config.json -p BTC/USDT
```

## Strategy Overview

### Entry Signals (All Must Be True)

- ✅ 4H timeframe is bullish
- ✅ Liquidity sweep (stop hunt) occurred
- ✅ Price returned to Fair Market Value
- ✅ Bullish market structure shift
- ✅ RSI not overbought
- ✅ Volume confirmation

### Risk Management

- **Position Size**: 1% per trade
- **Max Trades**: 3 concurrent
- **Stoploss**: 1.5x ATR (dynamic) or -1.5% fixed
- **Trailing Stop**: Activates after 3% profit
- **Targets**: TP1 (5%), TP2 (10%), TP3 (15%)

## Next Steps

1. **Download historical data** (command above)
2. **Run backtest** to see performance
3. **Start dry-run** for 2 weeks minimum
4. **Monitor results** via FreqUI at http://127.0.0.1:8080
5. **Add Binance API keys** to config when ready for live
6. **Start small** with real money

## Important Files

- **Strategy Code**: `freqtrade/user_data/strategies/ATSMasterPattern.py`
- **Configuration**: `freqtrade/user_data/config.json`
- **Full Documentation**: `freqtrade/user_data/README_ATS.md`
- **Strategy Plan**: `strategy.md` (original document)

## Support

- Freqtrade Docs: https://www.freqtrade.io/
- Discord: https://discord.gg/freqtrade
- GitHub: https://github.com/freqtrade/freqtrade

---

⚠️ **REMEMBER**: Always start with dry-run mode. Never risk money you can't afford to lose.

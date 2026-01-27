#!/bin/bash

# Smart auto-restart: Only restart if bot has actual problems
# Checks for: WebSocket errors, API timeouts, stale analysis, or stopped container

LOG_FILE="/Users/toyin/Projects/bot/bot-restarts.log"
BOT_DIR="/Users/toyin/Projects/bot"
DOCKER="/Users/toyin/.rd/bin/docker"

cd "$BOT_DIR" || exit 1

echo "$(date '+%Y-%m-%d %H:%M:%S') - MacBook woke from sleep, checking bot health..." >> "$LOG_FILE"

# Check if container is running
CONTAINER_STATUS=$($DOCKER inspect -f '{{.State.Running}}' freqtrade-multiagent 2>/dev/null)
if [ "$CONTAINER_STATUS" != "true" ]; then
    echo "$(date '+%Y-%m-%d %H:%M:%S') - PROBLEM DETECTED: Container not running. Restarting..." >> "$LOG_FILE"
    $DOCKER compose restart freqtrade >> "$LOG_FILE" 2>&1
    exit 0
fi

# Check container uptime - skip health checks if container recently restarted (< 3 min)
CONTAINER_UPTIME=$($DOCKER inspect -f '{{.State.StartedAt}}' freqtrade-multiagent 2>/dev/null)
UPTIME_SECONDS=$(( $(date +%s) - $(date -j -f "%Y-%m-%dT%H:%M:%S" "${CONTAINER_UPTIME:0:19}" +%s 2>/dev/null || echo 0) ))

if [ "$UPTIME_SECONDS" -lt 180 ]; then
    echo "$(date '+%Y-%m-%d %H:%M:%S') - Container recently restarted (${UPTIME_SECONDS}s ago). Skipping health checks." >> "$LOG_FILE"
    exit 0
fi

# Get logs from 5-10 minutes ago (skip recent 5 min to avoid startup noise)
RECENT_LOGS=$($DOCKER logs freqtrade-multiagent --since 10m --until 5m 2>&1)

# Check for Binance WebSocket disconnection errors
if echo "$RECENT_LOGS" | grep -qi "websocket.*disconnect\|websocket.*error\|connection.*lost"; then
    echo "$(date '+%Y-%m-%d %H:%M:%S') - PROBLEM DETECTED: WebSocket disconnection errors. Restarting..." >> "$LOG_FILE"
    $DOCKER compose restart freqtrade >> "$LOG_FILE" 2>&1
    exit 0
fi

# Check for API timeout errors
if echo "$RECENT_LOGS" | grep -qi "timeout\|connection.*timeout\|read timed out"; then
    echo "$(date '+%Y-%m-%d %H:%M:%S') - PROBLEM DETECTED: API timeout errors. Restarting..." >> "$LOG_FILE"
    $DOCKER compose restart freqtrade >> "$LOG_FILE" 2>&1
    exit 0
fi

# Check for Binance API errors
if echo "$RECENT_LOGS" | grep -qi "binance.*error\|api.*error.*binance"; then
    echo "$(date '+%Y-%m-%d %H:%M:%S') - PROBLEM DETECTED: Binance API errors. Restarting..." >> "$LOG_FILE"
    $DOCKER compose restart freqtrade >> "$LOG_FILE" 2>&1
    exit 0
fi

# Check if bot is actively analyzing (should see "Agent Decisions" in last 10 min)
LAST_10MIN_LOGS=$($DOCKER logs freqtrade-multiagent --since 10m 2>&1)
if ! echo "$LAST_10MIN_LOGS" | grep -q "Agent Decisions"; then
    echo "$(date '+%Y-%m-%d %H:%M:%S') - PROBLEM DETECTED: No analysis activity in 10 minutes (bot may be frozen). Restarting..." >> "$LOG_FILE"
    $DOCKER compose restart freqtrade >> "$LOG_FILE" 2>&1
    exit 0
fi

# All checks passed - bot is healthy!
echo "$(date '+%Y-%m-%d %H:%M:%S') - Health check PASSED. Bot running smoothly, no restart needed." >> "$LOG_FILE"

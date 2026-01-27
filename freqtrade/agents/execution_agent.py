"""
Execution Agent

Handles trade execution via Freqtrade.
In this implementation, it's a thin wrapper since Freqtrade handles the actual execution.

Main responsibilities:
- Validate execution conditions
- Format orders for Freqtrade
- Confirm fills (via Freqtrade callbacks)
"""

from base_agent import BaseAgent, AgentSignal
from portfolio_manager import TradeDecision
from typing import Dict, Any, Optional
from datetime import datetime


class ExecutionAgent(BaseAgent):
    """
    Execution specialist

    Prepares trade decisions for execution by Freqtrade.
    """

    def __init__(self):
        super().__init__("Execution")
        self.pending_orders = {}
        self.filled_orders = {}

    def prepare_order(self, decision: TradeDecision, pair: str,
                     current_price: float) -> Optional[Dict[str, Any]]:
        """
        Prepare order for Freqtrade execution

        Args:
            decision: TradeDecision from PortfolioManager
            pair: Trading pair (e.g., 'BTC/USDT')
            current_price: Current market price

        Returns:
            Order dict for Freqtrade or None if rejected
        """
        # Only execute ENTER actions
        if decision.action != 'ENTER':
            self.logger.info(f"No execution needed: {decision.action}")
            return None

        # Validate decision
        if not decision.risk_approved:
            self.logger.warning("Execution rejected: Risk not approved")
            return None

        if decision.position_size_usd <= 0:
            self.logger.warning("Execution rejected: Invalid position size")
            return None

        # Calculate stake amount (position size in USD)
        stake_amount = decision.position_size_usd

        # Prepare order
        order = {
            'pair': pair,
            'stake_amount': stake_amount,
            'direction': decision.direction,
            'stop_loss_price': decision.stop_loss_price,
            'take_profit_price': decision.take_profit_price,
            'entry_price': current_price,
            'confidence': decision.confidence,
            'reasoning': decision.reasoning,
            'timestamp': datetime.now().isoformat()
        }

        # Log order
        self.logger.info(
            f"Order prepared: {pair} {decision.direction} "
            f"${stake_amount:.2f} @ ${current_price:.2f} "
            f"(SL: ${decision.stop_loss_price:.2f}, TP: ${decision.take_profit_price:.2f})"
        )

        # Track pending order
        order_id = f"{pair}_{datetime.now().timestamp()}"
        self.pending_orders[order_id] = order

        return order

    def confirm_fill(self, order_id: str, fill_price: float, fill_time: datetime):
        """
        Confirm order execution

        Args:
            order_id: Order identifier
            fill_price: Actual fill price
            fill_time: Execution timestamp
        """
        if order_id in self.pending_orders:
            order = self.pending_orders.pop(order_id)
            order['fill_price'] = fill_price
            order['fill_time'] = fill_time.isoformat()
            self.filled_orders[order_id] = order

            self.logger.info(
                f"Order filled: {order['pair']} @ ${fill_price:.2f} "
                f"(Expected: ${order['entry_price']:.2f})"
            )
        else:
            self.logger.warning(f"Unknown order ID: {order_id}")

    def get_pending_orders(self) -> Dict[str, Any]:
        """Get all pending orders"""
        return self.pending_orders.copy()

    def get_filled_orders(self) -> Dict[str, Any]:
        """Get all filled orders"""
        return self.filled_orders.copy()

    def analyze(self, market_data: Dict[str, Any]) -> AgentSignal:
        """
        Not used directly - use prepare_order() instead

        This is here to satisfy BaseAgent interface.
        """
        return self.create_signal(
            'HOLD',
            0.0,
            "Use prepare_order() method instead of analyze()"
        )

"""
Gestión de riesgo avanzada:
- Stop Loss automático
- Trailing Stop (deja correr las ganancias)
- Move to Breakeven
- Integración con sistema de aprendizaje
"""
from typing import Dict, List, Optional
from loguru import logger
from config import config
from bingx_client import BingXClient
from performance import PerformanceTracker


class ManagedPosition:
    """Estado interno de una posición gestionada por el bot."""
    def __init__(self, symbol: str, entry_price: float, amount: float, edge_score: float = 0, volume_surge: float = 0):
        self.symbol = symbol
        self.entry_price = entry_price
        self.amount = amount
        self.edge_score = edge_score
        self.volume_surge = volume_surge
        self.highest_price = entry_price
        self.current_sl = entry_price * (1 - config.STOP_LOSS_PCT)
        self.trailing_active = False
        self.breakeven_set = False
        self.open = True


class Trader:
    def __init__(self, client: BingXClient, performance: PerformanceTracker):
        self.client = client
        self.performance = performance
        self.managed: Dict[str, ManagedPosition] = {}  # symbol -> ManagedPosition

    async def get_equity_usdt(self) -> float:
        bal = await self.client.fetch_balance()
        try:
            return float(bal.get("USDT", {}).get("free") or bal.get("total", {}).get("USDT") or 0)
        except Exception:
            return 0.0

    def get_current_sl_pct(self) -> float:
        """Usa el SL adaptativo si el aprendizaje está activo."""
        adapt = self.performance.get_adaptive_thresholds()
        return adapt.get("stop_loss_pct", config.STOP_LOSS_PCT)

    async def calculate_position_size(self, symbol: str, price: float, leverage: int) -> float:
        equity = await self.get_equity_usdt()
        if equity <= 0:
            return 0.0
        risk_amount = equity * config.RISK_PER_TRADE
        stop_distance = self.get_current_sl_pct()
        notional = risk_amount / stop_distance
        amount = notional / price
        return round(amount, 4)

    async def open_long(self, signal: Dict) -> Optional[Dict]:
        symbol = signal["symbol"]
        price = signal["price"]
        leverage = min(config.MAX_LEVERAGE, 10)

        # Ya tenemos posición gestionada?
        if symbol in self.managed and self.managed[symbol].open:
            logger.info(f"Ya hay posición abierta en {symbol}")
            return None

        if config.DRY_RUN:
            logger.info(f"[DRY RUN] LONG {symbol} @ {price} | Edge {signal.get('edge_score')}")
            # Simulamos la posición
            amount = 100  # dummy
            self.managed[symbol] = ManagedPosition(
                symbol, price, amount,
                edge_score=signal.get("edge_score", 0),
                volume_surge=signal.get("volume_surge", 0)
            )
            return {"status": "dry_run", "symbol": symbol, "side": "buy", "entry": price}

        positions = await self.client.fetch_positions()
        if len([p for p in positions if float(p.get("contracts", 0)) > 0]) >= config.MAX_OPEN_POSITIONS:
            logger.warning("Máximo de posiciones alcanzado")
            return None

        amount = await self.calculate_position_size(symbol, price, leverage)
        if amount <= 0:
            return None

        order = await self.client.create_market_order(
            symbol=symbol, side="buy", amount=amount, leverage=leverage
        )
        if order:
            self.managed[symbol] = ManagedPosition(
                symbol, price, amount,
                edge_score=signal.get("edge_score", 0),
                volume_surge=signal.get("volume_surge", 0)
            )
            # Actualizar SL inicial con el valor adaptativo
            self.managed[symbol].current_sl = price * (1 - self.get_current_sl_pct())
            logger.info(f"Posición abierta {symbol} @ {price} | SL inicial: {self.managed[symbol].current_sl:.6f}")
        return order

    async def manage_positions(self, current_prices: Dict[str, float]) -> List[Dict]:
        """
        Se llama periódicamente.
        - Actualiza highest_price
        - Mueve a Breakeven
        - Activa / actualiza Trailing Stop
        - Cierra si se toca el SL
        Devuelve lista de acciones tomadas.
        """
        actions = []
        to_remove = []

        for symbol, pos in list(self.managed.items()):
            if not pos.open:
                continue

            price = current_prices.get(symbol)
            if price is None:
                continue

            # Actualizar máximo
            if price > pos.highest_price:
                pos.highest_price = price

            pnl_pct = (price - pos.entry_price) / pos.entry_price

            # 1. Move to Breakeven
            if not pos.breakeven_set and pnl_pct >= config.BREAKEVEN_TRIGGER:
                pos.current_sl = pos.entry_price * 1.002  # pequeño buffer
                pos.breakeven_set = True
                logger.info(f"🔒 {symbol} → SL movido a Breakeven ({pos.current_sl:.6f})")
                actions.append({"symbol": symbol, "action": "breakeven", "sl": pos.current_sl})

            # 2. Activar Trailing Stop
            if not pos.trailing_active and pnl_pct >= config.TRAILING_STOP_ACTIVATION:
                pos.trailing_active = True
                pos.current_sl = pos.highest_price * (1 - config.TRAILING_STOP_DISTANCE)
                logger.info(f"🚀 {symbol} → Trailing Stop activado @ {pos.current_sl:.6f}")
                actions.append({"symbol": symbol, "action": "trailing_activated", "sl": pos.current_sl})

            # 3. Actualizar Trailing mientras esté activo
            if pos.trailing_active:
                new_trail_sl = pos.highest_price * (1 - config.TRAILING_STOP_DISTANCE)
                if new_trail_sl > pos.current_sl:
                    pos.current_sl = new_trail_sl
                    logger.debug(f"Trailing actualizado {symbol} → {pos.current_sl:.6f}")

            # 4. Chequear si se tocó el Stop Loss
            if price <= pos.current_sl:
                reason = "trailing_stop" if pos.trailing_active else "stop_loss"
                logger.warning(f"🛑 SL tocado en {symbol} @ {price} | razón: {reason} | PnL: {pnl_pct*100:+.2f}%")

                # Cerrar posición
                close_result = await self.close_position(symbol)
                if close_result or config.DRY_RUN:
                    pos.open = False
                    self.performance.record_trade(
                        symbol=symbol,
                        entry_price=pos.entry_price,
                        exit_price=price,
                        side="long",
                        reason=reason,
                        edge_score=pos.edge_score,
                        volume_surge=pos.volume_surge,
                    )
                    actions.append({
                        "symbol": symbol,
                        "action": "closed",
                        "reason": reason,
                        "pnl_pct": pnl_pct,
                        "exit_price": price,
                    })
                    to_remove.append(symbol)

        for sym in to_remove:
            if sym in self.managed:
                del self.managed[sym]

        return actions

    async def close_position(self, symbol: str) -> Optional[Dict]:
        if config.DRY_RUN:
            logger.info(f"[DRY RUN] CLOSE {symbol}")
            return {"status": "dry_run_close", "symbol": symbol}

        positions = await self.client.fetch_positions()
        for pos in positions:
            if pos.get("symbol") == symbol and float(pos.get("contracts", 0)) != 0:
                contracts = abs(float(pos.get("contracts", 0)))
                side = "sell" if float(pos.get("contracts", 0)) > 0 else "buy"
                return await self.client.create_market_order(
                    symbol=symbol, side=side, amount=contracts, reduce_only=True
                )
        return None

    def get_open_managed(self) -> List[ManagedPosition]:
        return [p for p in self.managed.values() if p.open]
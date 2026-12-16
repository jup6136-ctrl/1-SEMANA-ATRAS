"""
Cliente BingX Futures usando CCXT + endpoints específicos cuando sea necesario.
"""
import ccxt.async_support as ccxt
import pandas as pd
import numpy as np
from typing import List, Dict, Optional, Any
from loguru import logger
from config import config


class BingXClient:
    def __init__(self):
        self.exchange = ccxt.bingx({
            "apiKey": config.BINGX_API_KEY,
            "secret": config.BINGX_API_SECRET,
            "enableRateLimit": True,
            "options": {
                "defaultType": "swap",  # futures perpetuos
                "adjustForTimeDifference": True,
            },
        })
        if config.BINGX_TESTNET:
            self.exchange.set_sandbox_mode(True)

    async def close(self):
        await self.exchange.close()

    async def load_markets(self) -> Dict:
        return await self.exchange.load_markets()

    async def fetch_tickers(self) -> Dict[str, Any]:
        """Todos los tickers de futuros USDT."""
        try:
            tickers = await self.exchange.fetch_tickers()
            # Filtrar solo perpetuos USDT
            usdt_perps = {
                k: v for k, v in tickers.items()
                if k.endswith(":USDT") or k.endswith("/USDT:USDT") or "/USDT" in k
            }
            return usdt_perps
        except Exception as e:
            logger.error(f"Error fetch_tickers: {e}")
            return {}

    async def fetch_ohlcv(
        self, symbol: str, timeframe: str = "1h", limit: int = 200
    ) -> pd.DataFrame:
        """OHLCV como DataFrame."""
        try:
            ohlcv = await self.exchange.fetch_ohlcv(symbol, timeframe=timeframe, limit=limit)
            df = pd.DataFrame(
                ohlcv, columns=["timestamp", "open", "high", "low", "close", "volume"]
            )
            df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")
            df.set_index("timestamp", inplace=True)
            return df
        except Exception as e:
            logger.warning(f"OHLCV error {symbol}: {e}")
            return pd.DataFrame()

    async def fetch_funding_rate(self, symbol: str) -> Optional[float]:
        try:
            fr = await self.exchange.fetch_funding_rate(symbol)
            return fr.get("fundingRate")
        except Exception:
            return None

    async def fetch_open_interest(self, symbol: str) -> Optional[float]:
        """Open Interest en USDT aprox."""
        try:
            oi = await self.exchange.fetch_open_interest(symbol)
            # CCXT normaliza a base o quote dependiendo del exchange
            return oi.get("openInterestAmount") or oi.get("openInterestValue")
        except Exception:
            return None

    async def fetch_balance(self) -> Dict:
        try:
            bal = await self.exchange.fetch_balance()
            return bal
        except Exception as e:
            logger.error(f"Balance error: {e}")
            return {}

    async def create_market_order(
        self,
        symbol: str,
        side: str,
        amount: float,
        leverage: int = 5,
        reduce_only: bool = False,
    ) -> Optional[Dict]:
        """Orden de mercado. side = 'buy' o 'sell'."""
        try:
            # Set leverage primero
            await self.exchange.set_leverage(leverage, symbol)

            params = {"reduceOnly": reduce_only} if reduce_only else {}
            order = await self.exchange.create_order(
                symbol=symbol,
                type="market",
                side=side,
                amount=amount,
                params=params,
            )
            logger.info(f"Order created: {side} {amount} {symbol} → {order.get('id')}")
            return order
        except Exception as e:
            logger.error(f"Order error {symbol}: {e}")
            return None

    async def fetch_positions(self) -> List[Dict]:
        try:
            positions = await self.exchange.fetch_positions()
            return [p for p in positions if float(p.get("contracts", 0)) > 0]
        except Exception as e:
            logger.error(f"Positions error: {e}")
            return []

    async def get_usdt_perp_symbols(self) -> List[str]:
        """Lista de símbolos de perpetuos USDT activos."""
        markets = await self.load_markets()
        symbols = []
        for symbol, market in markets.items():
            if (
                market.get("swap")
                and market.get("quote") == "USDT"
                and market.get("active", True)
            ):
                symbols.append(symbol)
        return symbols
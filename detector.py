"""
Motor de detección del patrón de explosión de volumen + filtros de ventaja.
"""
from typing import List, Dict, Optional, Any
import pandas as pd
from loguru import logger
from config import config
from indicators import (
    volume_zscore,
    volume_surge_ratio,
    parkinson_volatility,
    close_to_close_volatility,
    relative_strength_vs_btc,
    is_pullback,
    funding_crowding_score,
    combined_edge_score,
)
from bingx_client import BingXClient


class PatternDetector:
    def __init__(self, client: BingXClient):
        self.client = client
        self.btc_df: Optional[pd.DataFrame] = None

    async def update_btc_reference(self):
        """Carga BTC para fuerza relativa."""
        try:
            self.btc_df = await self.client.fetch_ohlcv("BTC/USDT:USDT", "1h", 200)
        except Exception:
            try:
                self.btc_df = await self.client.fetch_ohlcv("BTC/USDT", "1h", 200)
            except Exception as e:
                logger.warning(f"No se pudo cargar BTC: {e}")

    async def analyze_symbol(self, symbol: str, ticker: Dict) -> Optional[Dict[str, Any]]:
        """
        Analiza un símbolo y devuelve señal si cumple el patrón + score de edge.
        """
        try:
            # Datos básicos del ticker
            last = float(ticker.get("last") or ticker.get("close") or 0)
            quote_volume = float(ticker.get("quoteVolume") or 0)
            percentage = float(ticker.get("percentage") or 0) / 100.0  # a decimal

            if last <= 0 or quote_volume < config.MIN_VOLUME_USDT:
                return None

            # OHLCV 1h para indicadores
            df = await self.client.fetch_ohlcv(symbol, "1h", 200)
            if df.empty or len(df) < 50:
                return None

            # --- Cálculo de indicadores de ventaja ---
            vol_z = volume_zscore(df["volume"], window=168)
            surge = volume_surge_ratio(df["volume"], lookback=168)

            # Volatilidad realizada (proxy IV)
            park_vol = parkinson_volatility(df["high"], df["low"], window=24)
            c2c_vol = close_to_close_volatility(df["close"], window=24)
            realized_vol = max(park_vol, c2c_vol)

            # Percentil aproximado de volatilidad (usando rolling)
            if len(df) >= 100:
                rolling_vols = df["close"].pct_change().rolling(24).std() * (24**0.5)
                current_vol_rank = (rolling_vols < realized_vol / (365**0.5)).mean() * 100
            else:
                current_vol_rank = 50.0

            # Fuerza relativa vs BTC
            rs = 1.0
            if self.btc_df is not None and not self.btc_df.empty:
                rs = relative_strength_vs_btc(df["close"], self.btc_df["close"], 24)

            # Funding
            funding = await self.client.fetch_funding_rate(symbol)
            funding_score = funding_crowding_score(funding or 0.0, config.MAX_FUNDING_RATE)

            # Open Interest change (aproximado si tenemos histórico, aquí usamos actual)
            oi = await self.client.fetch_open_interest(symbol)
            oi_change = None  # CCXT no siempre da cambio 24h; se puede mejorar con cache

            # Pullback check
            pullback_ok = True
            if config.REQUIRE_PULLBACK:
                pullback_ok = is_pullback(
                    df["high"], df["close"], config.PULLBACK_PCT, lookback=12
                )

            # --- Filtros del patrón principal ---
            price_ok = percentage >= config.MIN_PRICE_CHANGE_24H
            volume_ok = surge >= config.VOLUME_SURGE_MULTIPLIER or vol_z >= 2.5
            vol_ok = current_vol_rank >= config.VOLATILITY_PERCENTILE or realized_vol > 1.5
            funding_ok = True
            if config.USE_FUNDING_FILTER and funding is not None:
                funding_ok = funding <= config.MAX_FUNDING_RATE

            if not (price_ok and volume_ok and vol_ok and funding_ok and pullback_ok):
                return None

            # Score de edge
            edge = combined_edge_score(
                vol_z=vol_z,
                surge_ratio=surge,
                realized_vol_percentile=current_vol_rank,
                rs_vs_btc=rs,
                funding_score=funding_score,
                oi_change=oi_change,
            )

            if edge < 45:  # umbral mínimo de calidad
                return None

            return {
                "symbol": symbol,
                "price": last,
                "change_24h": percentage,
                "volume_usdt": quote_volume,
                "volume_surge": round(surge, 2),
                "volume_zscore": round(vol_z, 2),
                "realized_vol": round(realized_vol, 2),
                "vol_percentile": round(current_vol_rank, 1),
                "rs_vs_btc": round(rs, 3),
                "funding_rate": funding,
                "funding_score": round(funding_score, 2),
                "open_interest": oi,
                "edge_score": round(edge, 1),
                "pullback": pullback_ok,
                "timestamp": pd.Timestamp.utcnow().isoformat(),
            }

        except Exception as e:
            logger.debug(f"Error analyzing {symbol}: {e}")
            return None

    async def scan(self) -> List[Dict[str, Any]]:
        """Escanea todos los perpetuos y devuelve señales rankeadas por edge_score."""
        await self.update_btc_reference()
        tickers = await self.client.fetch_tickers()
        if not tickers:
            logger.warning("No tickers recibidos")
            return []

        signals = []
        # Priorizar por volumen para no saturar rate limits
        sorted_tickers = sorted(
            tickers.items(),
            key=lambda x: float(x[1].get("quoteVolume") or 0),
            reverse=True,
        )[:80]  # top 80 por volumen para velocidad

        for symbol, ticker in sorted_tickers:
            signal = await self.analyze_symbol(symbol, ticker)
            if signal:
                signals.append(signal)
                logger.info(
                    f"SEÑAL → {symbol} | Edge {signal['edge_score']} | "
                    f"Surge {signal['volume_surge']}x | Δ {signal['change_24h']*100:.1f}%"
                )

        # Rankear por edge score
        signals.sort(key=lambda x: x["edge_score"], reverse=True)
        return signals
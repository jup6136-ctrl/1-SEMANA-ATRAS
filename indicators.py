"""
Indicadores avanzados para obtener ventaja en entradas.
Incluye proxies de volatilidad implícita y métricas de volumen estadísticamente robustas.
"""
import numpy as np
import pandas as pd
from typing import Tuple, Optional


def close_to_close_volatility(closes: pd.Series, window: int = 24) -> float:
    """Volatilidad realizada Close-to-Close (anualizada aprox para 1h bars)."""
    if len(closes) < window + 1:
        return 0.0
    log_returns = np.log(closes / closes.shift(1)).dropna()
    return float(log_returns.tail(window).std() * np.sqrt(24 * 365))


def parkinson_volatility(highs: pd.Series, lows: pd.Series, window: int = 24) -> float:
    """
    Parkinson volatility – más eficiente que close-to-close.
    Usa el rango High-Low. Buen proxy de volatilidad implícita cuando no hay opciones.
    """
    if len(highs) < window:
        return 0.0
    log_hl = np.log(highs / lows)
    factor = 1.0 / (4.0 * np.log(2.0))
    var = factor * (log_hl ** 2).tail(window).mean()
    return float(np.sqrt(var * 24 * 365))


def volume_zscore(volumes: pd.Series, window: int = 168) -> float:
    """
    Z-Score del volumen actual vs media/std de los últimos `window` periodos.
    Más robusto que un simple ratio. Detecta outliers estadísticos.
    """
    if len(volumes) < window:
        return 0.0
    recent = volumes.tail(window)
    mean = recent.mean()
    std = recent.std()
    if std == 0 or pd.isna(std):
        return 0.0
    current = volumes.iloc[-1]
    return float((current - mean) / std)


def volume_surge_ratio(volumes: pd.Series, lookback: int = 168) -> float:
    """Ratio volumen actual / media de los últimos `lookback` periodos (7d en 1h bars)."""
    if len(volumes) < lookback + 1:
        return 0.0
    avg = volumes.iloc[-(lookback + 1):-1].mean()
    if avg == 0:
        return 0.0
    return float(volumes.iloc[-1] / avg)


def relative_strength_vs_btc(
    coin_closes: pd.Series, btc_closes: pd.Series, window: int = 24
) -> float:
    """
    Fuerza relativa vs BTC. Valores > 1 indican outperform.
    Evita entrar en pumps que son solo beta de Bitcoin.
    """
    if len(coin_closes) < window or len(btc_closes) < window:
        return 1.0
    coin_ret = coin_closes.iloc[-1] / coin_closes.iloc[-window] - 1
    btc_ret = btc_closes.iloc[-1] / btc_closes.iloc[-window] - 1
    if btc_ret <= -0.99:  # evitar división por casi -100%
        return 1.0
    return float((1 + coin_ret) / (1 + btc_ret))


def is_pullback(
    highs: pd.Series, closes: pd.Series, pullback_pct: float = 0.03, lookback: int = 12
) -> bool:
    """
    Detecta si el precio ha retrocedido al menos `pullback_pct` desde el máximo reciente.
    Mejora el R:R al entrar en pullback después del surge inicial.
    """
    if len(highs) < lookback or len(closes) < 2:
        return False
    recent_high = highs.tail(lookback).max()
    current = closes.iloc[-1]
    if recent_high == 0:
        return False
    drawdown = (recent_high - current) / recent_high
    return drawdown >= pullback_pct


def funding_crowding_score(funding_rate: float, max_acceptable: float = 0.001) -> float:
    """
    Score 0-1. 1 = funding saludable, 0 = crowding extremo (longs pagando mucho).
    """
    if funding_rate is None:
        return 0.5
    abs_rate = abs(funding_rate)
    if abs_rate <= max_acceptable * 0.5:
        return 1.0
    if abs_rate >= max_acceptable * 2:
        return 0.0
    # interpolación lineal
    return max(0.0, 1.0 - (abs_rate - max_acceptable * 0.5) / (max_acceptable * 1.5))


def combined_edge_score(
    vol_z: float,
    surge_ratio: float,
    realized_vol_percentile: float,
    rs_vs_btc: float,
    funding_score: float,
    oi_change: Optional[float] = None,
) -> float:
    """
    Score compuesto 0-100 que combina todas las señales de ventaja.
    Usado para rankear candidatos y filtrar entradas de alta calidad.
    """
    score = 0.0

    # Volume Z-score (peso alto)
    if vol_z >= 3.0:
        score += 30
    elif vol_z >= 2.0:
        score += 20
    elif vol_z >= 1.5:
        score += 10

    # Surge ratio
    if surge_ratio >= 15:
        score += 25
    elif surge_ratio >= 10:
        score += 18
    elif surge_ratio >= 8:
        score += 12

    # Volatility percentile
    score += min(20, realized_vol_percentile / 5)

    # Relative strength
    if rs_vs_btc >= 1.3:
        score += 15
    elif rs_vs_btc >= 1.1:
        score += 8

    # Funding
    score += funding_score * 10

    # OI bonus
    if oi_change is not None and oi_change >= 0.3:
        score += 10
    elif oi_change is not None and oi_change >= 0.15:
        score += 5

    return min(100.0, score)
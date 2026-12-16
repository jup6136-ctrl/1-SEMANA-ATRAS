import os
from dotenv import load_dotenv
from dataclasses import dataclass

load_dotenv()

@dataclass
class Config:
    # BingX
    BINGX_API_KEY: str = os.getenv("BINGX_API_KEY", "")
    BINGX_API_SECRET: str = os.getenv("BINGX_API_SECRET", "")
    BINGX_TESTNET: bool = os.getenv("BINGX_TESTNET", "false").lower() == "true"

    # Telegram
    TELEGRAM_BOT_TOKEN: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
    TELEGRAM_CHAT_ID: str = os.getenv("TELEGRAM_CHAT_ID", "")

    # Risk
    RISK_PER_TRADE: float = float(os.getenv("RISK_PER_TRADE", "0.01"))
    MAX_LEVERAGE: int = int(os.getenv("MAX_LEVERAGE", "5"))
    MAX_OPEN_POSITIONS: int = int(os.getenv("MAX_OPEN_POSITIONS", "3"))
    MIN_VOLUME_USDT: float = float(os.getenv("MIN_VOLUME_USDT", "500000"))
    MAX_MARKET_CAP_USD: float = float(os.getenv("MAX_MARKET_CAP_USD", "50000000"))

    # Pattern thresholds (se pueden auto-ajustar)
    VOLUME_SURGE_MULTIPLIER: float = float(os.getenv("VOLUME_SURGE_MULTIPLIER", "8.0"))
    MIN_PRICE_CHANGE_24H: float = float(os.getenv("MIN_PRICE_CHANGE_24H", "0.15"))
    MIN_OI_CHANGE_24H: float = float(os.getenv("MIN_OI_CHANGE_24H", "0.20"))
    VOLATILITY_PERCENTILE: float = float(os.getenv("VOLATILITY_PERCENTILE", "70"))

    # Entry filters
    REQUIRE_PULLBACK: bool = os.getenv("REQUIRE_PULLBACK", "true").lower() == "true"
    PULLBACK_PCT: float = float(os.getenv("PULLBACK_PCT", "0.03"))
    USE_FUNDING_FILTER: bool = os.getenv("USE_FUNDING_FILTER", "true").lower() == "true"
    MAX_FUNDING_RATE: float = float(os.getenv("MAX_FUNDING_RATE", "0.001"))

    # === STOP LOSS & LET WINNERS RUN ===
    STOP_LOSS_PCT: float = float(os.getenv("STOP_LOSS_PCT", "0.04"))          # 4% SL fijo inicial
    TRAILING_STOP_ACTIVATION: float = float(os.getenv("TRAILING_STOP_ACTIVATION", "0.06"))  # activa trailing al +6%
    TRAILING_STOP_DISTANCE: float = float(os.getenv("TRAILING_STOP_DISTANCE", "0.035"))     # trailing 3.5%
    BREAKEVEN_TRIGGER: float = float(os.getenv("BREAKEVEN_TRIGGER", "0.04"))  # mueve SL a BE al +4%

    # Learning / auto-mejora
    LEARNING_ENABLED: bool = os.getenv("LEARNING_ENABLED", "true").lower() == "true"
    MIN_TRADES_FOR_LEARNING: int = int(os.getenv("MIN_TRADES_FOR_LEARNING", "8"))
    PERFORMANCE_FILE: str = "data/performance.json"

    # Bot
    SCAN_INTERVAL_SECONDS: int = int(os.getenv("SCAN_INTERVAL_SECONDS", "45"))
    POSITION_CHECK_INTERVAL: int = int(os.getenv("POSITION_CHECK_INTERVAL", "20"))  # segundos
    DRY_RUN: bool = os.getenv("DRY_RUN", "true").lower() == "true"
    QUOTE_CURRENCY: str = os.getenv("QUOTE_CURRENCY", "USDT")

config = Config()
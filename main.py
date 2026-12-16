"""
BingX Futures Volume-Surge Detector Bot
Con Stop Loss automático + Trailing (deja correr ganancias) + Aprendizaje continuo.
"""
import asyncio
import sys
from loguru import logger
from config import config
from bingx_client import BingXClient
from detector import PatternDetector
from telegram_notifier import TelegramNotifier
from trader import Trader
from performance import PerformanceTracker


logger.remove()
logger.add(
    sys.stdout,
    format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | {message}",
    level="INFO",
)
logger.add("logs/bot.log", rotation="10 MB", retention="7 days", level="DEBUG")


async def run_bot():
    logger.info("=" * 60)
    logger.info("BingX Futures Bot v2 — SL + Trailing + Learning")
    logger.info(f"DRY_RUN = {config.DRY_RUN}")
    logger.info(f"SL inicial = {config.STOP_LOSS_PCT*100:.1f}% | Trailing activa en +{config.TRAILING_STOP_ACTIVATION*100:.0f}%")
    logger.info("=" * 60)

    client = BingXClient()
    performance = PerformanceTracker()
    detector = PatternDetector(client)
    notifier = TelegramNotifier()
    trader = Trader(client, performance)

    # Mensaje de arranque
    await notifier.send_message(
        f"🤖 <b>Bot v2 iniciado</b>\n"
        f"Modo: {'🟡 DRY RUN' if config.DRY_RUN else '🟢 LIVE'}\n"
        f"SL automático: {config.STOP_LOSS_PCT*100:.1f}%\n"
        f"Trailing: activa en +{config.TRAILING_STOP_ACTIVATION*100:.0f}% → distancia {config.TRAILING_STOP_DISTANCE*100:.1f}%\n"
        f"Aprendizaje: {'✅ ON' if config.LEARNING_ENABLED else 'OFF'}\n"
        f"Scan cada {config.SCAN_INTERVAL_SECONDS}s"
    )

    seen_signals = set()
    last_stats_sent = 0

    try:
        while True:
            try:
                # ========== 1. GESTIÓN DE POSICIONES ABIERTAS ==========
                open_pos = trader.get_open_managed()
                if open_pos:
                    # Obtener precios actuales de las posiciones abiertas
                    tickers = await client.fetch_tickers()
                    current_prices = {}
                    for pos in open_pos:
                        t = tickers.get(pos.symbol) or tickers.get(pos.symbol.replace(":USDT", "/USDT:USDT"))
                        if t:
                            current_prices[pos.symbol] = float(t.get("last") or t.get("close") or 0)

                    actions = await trader.manage_positions(current_prices)
                    for act in actions:
                        if act["action"] == "closed":
                            pnl = act["pnl_pct"] * 100
                            emoji = "✅" if pnl > 0 else "🛑"
                            await notifier.send_message(
                                f"{emoji} <b>Posición cerrada</b>\n"
                                f"Par: <code>{act['symbol']}</code>\n"
                                f"Razón: {act['reason']}\n"
                                f"PnL: <b>{pnl:+.2f}%</b>\n"
                                f"Exit: {act['exit_price']}"
                            )
                        elif act["action"] == "breakeven":
                            await notifier.send_message(
                                f"🔒 <code>{act['symbol']}</code> → SL movido a <b>Breakeven</b>"
                            )
                        elif act["action"] == "trailing_activated":
                            await notifier.send_message(
                                f"🚀 <code>{act['symbol']}</code> → <b>Trailing Stop activado</b>\n"
                                f"Ahora deja correr las ganancias"
                            )

                # ========== 2. SCAN DE NUEVAS SEÑALES ==========
                logger.info("Iniciando scan de mercado...")
                signals = await detector.scan()

                # Usar umbral de edge adaptativo
                min_edge = performance.get_adaptive_thresholds().get("min_edge_score", 60)

                if signals:
                    await notifier.send_scan_summary(signals)

                    for sig in signals[:3]:
                        key = f"{sig['symbol']}_{sig['timestamp'][:13]}"
                        if key in seen_signals:
                            continue
                        seen_signals.add(key)

                        await notifier.send_signal(sig)

                        if sig["edge_score"] >= min_edge:
                            order = await trader.open_long(sig)
                            if order:
                                logger.info(f"Entrada ejecutada/simulada: {sig['symbol']}")

                if len(seen_signals) > 300:
                    seen_signals.clear()

                # ========== 3. STATS PERIÓDICAS ==========
                import time
                now = time.time()
                if now - last_stats_sent > 3600 * 6:  # cada 6 horas
                    stats = performance.get_stats_summary()
                    adapt = performance.get_adaptive_thresholds()
                    await notifier.send_message(
                        f"📊 <b>Estadísticas + Aprendizaje</b>\n"
                        f"{stats}\n\n"
                        f"Thresholds adaptativos:\n"
                        f"• Surge: {adapt.get('volume_surge_multiplier', 8):.1f}x\n"
                        f"• Min Edge: {adapt.get('min_edge_score', 60):.0f}\n"
                        f"• SL: {adapt.get('stop_loss_pct', 0.04)*100:.1f}%"
                    )
                    last_stats_sent = now

            except Exception as e:
                logger.exception(f"Error en ciclo: {e}")
                await notifier.send_message(f"⚠️ Error en bot: {str(e)[:250]}")

            await asyncio.sleep(config.SCAN_INTERVAL_SECONDS)

    finally:
        await client.close()
        logger.info("Bot detenido limpiamente")


if __name__ == "__main__":
    try:
        asyncio.run(run_bot())
    except KeyboardInterrupt:
        logger.info("Bot detenido por usuario")

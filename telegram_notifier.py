"""
Envío de señales a Telegram con formato rico.
"""
import aiohttp
from typing import Dict, List
from loguru import logger
from config import config


class TelegramNotifier:
    def __init__(self):
        self.token = config.TELEGRAM_BOT_TOKEN
        self.chat_id = config.TELEGRAM_CHAT_ID
        self.base_url = f"https://api.telegram.org/bot{self.token}"

    async def send_message(self, text: str, parse_mode: str = "HTML") -> bool:
        if not self.token or not self.chat_id:
            logger.warning("Telegram no configurado")
            return False
        try:
            async with aiohttp.ClientSession() as session:
                payload = {
                    "chat_id": self.chat_id,
                    "text": text,
                    "parse_mode": parse_mode,
                    "disable_web_page_preview": True,
                }
                async with session.post(f"{self.base_url}/sendMessage", json=payload) as resp:
                    if resp.status == 200:
                        return True
                    else:
                        logger.error(f"Telegram error {resp.status}: {await resp.text()}")
                        return False
        except Exception as e:
            logger.error(f"Telegram exception: {e}")
            return False

    async def send_signal(self, signal: Dict) -> bool:
        """Formato bonito de señal de entrada."""
        symbol = signal["symbol"].replace(":USDT", "").replace("/USDT", "")
        change = signal["change_24h"] * 100
        edge = signal["edge_score"]

        emoji = "🚀" if edge >= 70 else "⚡" if edge >= 55 else "📈"

        text = f"""
{emoji} <b>SEÑAL BINGX FUTURES</b> {emoji}

<b>Par:</b> <code>{signal['symbol']}</code>
<b>Precio:</b> {signal['price']}
<b>Cambio 24h:</b> {change:+.1f}%
<b>Edge Score:</b> <b>{edge}/100</b>

📊 <b>Métricas de ventaja</b>
• Volume Surge: <b>{signal['volume_surge']}x</b>
• Volume Z-Score: {signal['volume_zscore']}
• Volatilidad realizada: {signal['realized_vol']:.1%}
• Percentil Vol: {signal['vol_percentile']}
• RS vs BTC: {signal['rs_vs_btc']}
• Funding: {signal.get('funding_rate') or 'N/A'}
• Pullback: {'✅' if signal.get('pullback') else '❌'}

🛡️ <b>Gestión de riesgo</b>
• SL inicial: {config.STOP_LOSS_PCT*100:.1f}%
• Trailing activa en: +{config.TRAILING_STOP_ACTIVATION*100:.0f}%
• Deja correr ganancias: ✅

⏰ {signal['timestamp'][:19]} UTC

{'🟡 DRY RUN – no se ejecuta orden' if config.DRY_RUN else '🟢 LIVE – orden enviada'}
"""
        return await self.send_message(text.strip())

    async def send_scan_summary(self, signals: List[Dict]) -> bool:
        if not signals:
            return await self.send_message("🔍 Scan completado. Ninguna señal de alta calidad.")
        top = signals[:5]
        lines = [f"<b>Top {len(top)} señales detectadas:</b>\n"]
        for i, s in enumerate(top, 1):
            sym = s["symbol"].replace(":USDT", "")
            lines.append(
                f"{i}. <code>{sym}</code> | Edge {s['edge_score']} | "
                f"Surge {s['volume_surge']}x | {s['change_24h']*100:+.1f}%"
            )
        return await self.send_message("\n".join(lines))

"""
Sistema de aprendizaje continuo.
Registra cada trade, calcula métricas y ajusta umbrales automáticamente.
"""
import json
import os
from datetime import datetime, timezone
from typing import Dict, List, Optional
from loguru import logger
from config import config


class PerformanceTracker:
    def __init__(self, filepath: str = None):
        self.filepath = filepath or config.PERFORMANCE_FILE
        os.makedirs(os.path.dirname(self.filepath), exist_ok=True)
        self.data = self._load()

    def _load(self) -> Dict:
        if os.path.exists(self.filepath):
            try:
                with open(self.filepath, "r") as f:
                    return json.load(f)
            except Exception:
                pass
        return {
            "trades": [],
            "stats": {
                "total_trades": 0,
                "wins": 0,
                "losses": 0,
                "winrate": 0.0,
                "avg_win_pct": 0.0,
                "avg_loss_pct": 0.0,
                "profit_factor": 0.0,
                "best_trade_pct": 0.0,
                "worst_trade_pct": 0.0,
            },
            "adaptive_thresholds": {
                "volume_surge_multiplier": config.VOLUME_SURGE_MULTIPLIER,
                "min_edge_score": 60.0,
                "stop_loss_pct": config.STOP_LOSS_PCT,
            },
            "last_update": None,
        }

    def _save(self):
        self.data["last_update"] = datetime.now(timezone.utc).isoformat()
        with open(self.filepath, "w") as f:
            json.dump(self.data, f, indent=2)

    def record_trade(
        self,
        symbol: str,
        entry_price: float,
        exit_price: float,
        side: str = "long",
        reason: str = "unknown",
        edge_score: float = 0.0,
        volume_surge: float = 0.0,
    ):
        pnl_pct = (exit_price - entry_price) / entry_price if side == "long" else (entry_price - exit_price) / entry_price
        trade = {
            "symbol": symbol,
            "entry_price": entry_price,
            "exit_price": exit_price,
            "pnl_pct": round(pnl_pct, 5),
            "side": side,
            "reason": reason,  # "stop_loss", "trailing_stop", "manual", etc.
            "edge_score": edge_score,
            "volume_surge": volume_surge,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        self.data["trades"].append(trade)
        self._recalculate_stats()
        self._save()
        logger.info(f"Trade registrado: {symbol} PnL {pnl_pct*100:+.2f}% | razón: {reason}")

        if config.LEARNING_ENABLED and self.data["stats"]["total_trades"] >= config.MIN_TRADES_FOR_LEARNING:
            self._adapt_thresholds()

    def _recalculate_stats(self):
        trades = self.data["trades"]
        if not trades:
            return
        wins = [t for t in trades if t["pnl_pct"] > 0]
        losses = [t for t in trades if t["pnl_pct"] <= 0]
        total = len(trades)
        winrate = len(wins) / total if total else 0
        avg_win = sum(t["pnl_pct"] for t in wins) / len(wins) if wins else 0
        avg_loss = sum(t["pnl_pct"] for t in losses) / len(losses) if losses else 0
        gross_profit = sum(t["pnl_pct"] for t in wins)
        gross_loss = abs(sum(t["pnl_pct"] for t in losses))
        pf = gross_profit / gross_loss if gross_loss > 0 else 99.0

        self.data["stats"] = {
            "total_trades": total,
            "wins": len(wins),
            "losses": len(losses),
            "winrate": round(winrate, 3),
            "avg_win_pct": round(avg_win, 4),
            "avg_loss_pct": round(avg_loss, 4),
            "profit_factor": round(pf, 2),
            "best_trade_pct": round(max(t["pnl_pct"] for t in trades), 4),
            "worst_trade_pct": round(min(t["pnl_pct"] for t in trades), 4),
        }

    def _adapt_thresholds(self):
        """
        Aprendizaje simple pero efectivo:
        - Si winrate < 40% → sube el filtro de calidad (más selectivo)
        - Si winrate > 60% y PF > 1.5 → puede relajar un poco
        - Ajusta SL si las pérdidas medias son muy grandes
        """
        stats = self.data["stats"]
        adapt = self.data["adaptive_thresholds"]

        old_surge = adapt["volume_surge_multiplier"]
        old_edge = adapt["min_edge_score"]
        old_sl = adapt["stop_loss_pct"]

        # Ajuste de selectividad
        if stats["winrate"] < 0.40 and stats["total_trades"] >= 10:
            adapt["volume_surge_multiplier"] = min(15.0, old_surge + 0.5)
            adapt["min_edge_score"] = min(80.0, old_edge + 3)
            logger.info(f"📚 Aprendizaje: Winrate bajo ({stats['winrate']*100:.0f}%) → más selectivo")
        elif stats["winrate"] > 0.60 and stats["profit_factor"] > 1.8:
            adapt["volume_surge_multiplier"] = max(6.0, old_surge - 0.3)
            adapt["min_edge_score"] = max(50.0, old_edge - 2)
            logger.info(f"📚 Aprendizaje: Buen rendimiento → relajando filtros ligeramente")

        # Ajuste de Stop Loss
        if stats["avg_loss_pct"] < -0.06:  # pérdidas medias > 6%
            adapt["stop_loss_pct"] = max(0.025, old_sl - 0.005)  # SL más apretado
            logger.info(f"📚 Aprendizaje: Pérdidas grandes → SL más apretado a {adapt['stop_loss_pct']*100:.1f}%")
        elif stats["avg_loss_pct"] > -0.025 and stats["winrate"] > 0.5:
            adapt["stop_loss_pct"] = min(0.06, old_sl + 0.005)  # permite más aire

        self._save()

    def get_adaptive_thresholds(self) -> Dict:
        return self.data.get("adaptive_thresholds", {})

    def get_stats_summary(self) -> str:
        s = self.data["stats"]
        if s["total_trades"] == 0:
            return "Aún no hay trades registrados."
        return (
            f"Trades: {s['total_trades']} | WR: {s['winrate']*100:.1f}% | "
            f"PF: {s['profit_factor']} | AvgWin: {s['avg_win_pct']*100:+.1f}% | "
            f"AvgLoss: {s['avg_loss_pct']*100:+.1f}%"
        )
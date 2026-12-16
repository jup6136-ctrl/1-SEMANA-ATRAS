# BingX Futures Volume-Surge Detector Bot

Bot de trading automatizado para **futuros perpetuos de BingX** que detecta el patrón de **explosión de volumen** + baja capitalización + volatilidad elevada.

## Patrón principal (el edge)

El bot busca monedas que cumplen **simultáneamente**:

1. **Volume Surge** ≥ 8x el promedio de volumen de los últimos 7 días
2. Precio ya subiendo ≥ +15% en 24h
3. Open Interest subiendo (preferido)
4. Volatilidad realizada elevada (percentil 70+)
5. Filtros de calidad: funding no extremo, pullback opcional, liquidez mínima

### Ventajas novedosas añadidas

- **Volume Z-Score** rolling (detecta outliers estadísticos, no solo ratio simple)
- **Realized Volatility** (Parkinson + Close-to-Close) como proxy de volatilidad implícita
- **Funding Rate Filter** (evita entrar en crowding extremo)
- **OI + Price Divergence** (confirma acumulación real)
- **Multi-timeframe volume confirmation** (15m + 1h + 4h)
- **Pullback Entry** (entra en retroceso después del surge inicial → mejor R:R)
- **Relative Strength vs BTC** (evita pumps que solo son beta de BTC)
- **Slippage estimation** básica

## Estructura del proyecto

```
bingx_futures_bot/
├── bot/
│   ├── __init__.py
│   ├── bingx_client.py      # Cliente CCXT + BingX específico
│   ├── detector.py          # Motor de detección del patrón
│   ├── indicators.py        # Volatilidad, Z-score, etc.
│   ├── telegram_notifier.py # Señales a Telegram
│   └── trader.py            # Gestión de órdenes y riesgo
├── main.py                  # Entry point
├── config.py                # Carga de variables de entorno
├── requirements.txt
├── .env.example
├── Dockerfile
├── railway.json
└── README.md
```

## Despliegue en Railway

1. Sube este repo a GitHub
2. En Railway → New Project → Deploy from GitHub
3. Añade las variables de entorno del `.env.example`
4. Railway detectará el `Dockerfile` o usa `python main.py`

### Variables obligatorias

- `BINGX_API_KEY` / `BINGX_API_SECRET`
- `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID`
- `DRY_RUN=true` (recomendado al inicio)

## Instalación local

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edita .env con tus keys
python main.py
```

## Advertencia

Este bot es de **alto riesgo**. Los futuros de baja capitalización son extremadamente volátiles.  
Usa siempre `DRY_RUN=true` primero y tamaño de posición pequeño.  
No es consejo financiero.

## Autor

Creado para detección de patrones de volumen en BingX Futures.
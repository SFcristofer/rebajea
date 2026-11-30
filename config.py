"""Configuración del rastreador de precios."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).parent
DB_PATH = BASE_DIR / "prices.db"

SITE_NAME = "Rebajea"
SITE_URL = "https://rebajea.online"
GOATCOUNTER = "rebajea"  # código de tu cuenta en goatcounter.com (https://CODIGO.goatcounter.com); vacío = sin estadísticas
CONTACT_EMAIL = ""  # correo público de contacto para las páginas legales (derechos ARCO); vacío = no se muestra
OUT_DIR = BASE_DIR / "docs"
UNISHOPP_URL = "https://unishopp-oficial.netlify.app"  # banner propio hacia tu marketplace en la portada; vacío = no se muestra
ADS_EMAIL = "cristocontreras2@gmail.com"  # "Anúnciate aquí" abre un correo a esta dirección; vacío = no se muestra
CAT_RENAME = {"Handball": "Tenis y calzado", "Laboratorios y Mini Labs": "Impresoras", "Frescos": "Despensa"}  # nombres de ML que confunden
UNISHOPP_TEXT = "Compra y vende en unishopp, el marketplace mexicano"

SITE = "MLM"  # Mercado Libre México

# Se vigilan todas las categorías de ML México (main.py las lee de la API), salvo las que no son productos
EXCLUDED_CATEGORIES = {"MLM1743", "MLM1459", "MLM1540"}  # Autos y motos, Inmuebles, Servicios
MAX_RUN_MINUTES = int(os.environ.get("MAX_RUN_MINUTES", 300))  # tope de main.py; al alcanzarlo termina y se publica lo avanzado
MAX_AGE_DAYS = 3  # productos sin precio confirmado en estos días (agotados) se ocultan de la web
CATALOG = False  # lo activa generate_site.load() cuando no hay precios recientes: se publica el catálogo sin precios actuales
MIN_FRESH = 1000  # con menos productos con precio confirmado que estos se entra en modo catálogo
CATALOG_DAYS = 30  # modo catálogo: productos con precio en los últimos días que hubo datos
CATALOG_REFRESH_HOURS = 20  # el catálogo se renueva una vez al día
RUN_HOURS_UTC = (0, 2, 4, 6, 12, 14, 16, 18, 20, 22)  # horas de las corridas (cron de update.yml): cada 2 h de 6 a 24 h en México

SEARCHES = ["smart tv 32 pulgadas", "smart tv 40 pulgadas", "smart tv 43 pulgadas", "smart tv 50 pulgadas", "smart tv 55 pulgadas",
            "laptop hp 15.6", "laptop lenovo", "laptop asus", "audifonos bluetooth inalambricos", "audifonos tws", "lavadora automatica 19 kg", "refrigerador 2 puertas", "consola playstation 5", "consola xbox series", "nintendo switch"]  # búsquedas por texto extra
PRODUCTS_PER_CATEGORY = 20   # cuántos productos vigilar por categoría
TELEGRAM_MIN_PCT = 5         # solo se publican en Telegram bajadas >= a este %
TELEGRAM_MAX_POSTS = 5       # máximo de bajadas publicadas por corrida (las mayores)
SUPER_PCT = 30               # superoferta = relámpago o descuento >= a este % contra el precio tachado
TELEGRAM_MAX_SUPER = 5       # máximo de superofertas publicadas por corrida
MIN_DROP_PCT = 3.0          # bajadas menores son ruido (redondeos, centavos); no se publican
REQUEST_DELAY = 0.3          # segundos entre llamadas a la API


def load_env():
    """Carga variables de .env sin depender de librerías extra."""
    env_file = BASE_DIR / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


load_env()
CLIENT_ID = os.environ.get("ML_CLIENT_ID", "")
CLIENT_SECRET = os.environ.get("ML_CLIENT_SECRET", "")

# Afiliados de Mercado Libre (de tu enlace meli.la)
AFFILIATE = {"matt_tool": "82823235", "matt_word": "rebajea"}

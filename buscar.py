"""Añade a la base los productos de búsquedas por texto. Uso: python buscar.py "smart tv 40 pulgadas" ..."""
import sys
from datetime import datetime, timedelta, timezone

import catalogo
import config
import db
from ml_api import AccessBlocked, MercadoLibre


def run(queries):
    ml, conn = MercadoLibre(), db.connect()
    priced = catalogo.prices_available(ml, conn)
    if not priced:
        print("::warning::Mercado Libre no entrega precios; las búsquedas solo actualizan el catálogo")
    recent = (datetime.now(timezone.utc) - timedelta(hours=config.CATALOG_REFRESH_HOURS)).isoformat()
    for q in queries:
        cat, n = q.title(), 0
        if not priced and conn.execute("SELECT 1 FROM catalog WHERE category=? AND confirmed_at>?", (cat, recent)).fetchone():
            continue  # sin precios basta con una vez al día
        for r in (ml.get("products/search", site_id=config.SITE, q=q, limit=50) or {}).get("results", []):
            if r.get("status") != "active":
                continue
            pid = r["id"]
            if not priced:
                n += catalogo.add(ml, conn, pid, cat)
                continue
            if not db.known_product(conn, pid):
                info = ml.product(pid)
                if not info:
                    continue
                db.save_product(conn, info, cat)
            try:
                found = ml.best_price(pid)
            except AccessBlocked as e:
                print(f"::warning::Mercado Libre bloqueó los precios a media búsqueda. {e}")
                conn.commit()
                return
            if found:
                db.save_price(conn, pid, *found[:4])
                n += 1
        conn.commit()
        print(f"{q}: {n} productos")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    run(sys.argv[1:] or config.SEARCHES)

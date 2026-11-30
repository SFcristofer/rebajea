"""Catálogo sin precios: mientras Mercado Libre niega los precios, mantiene al día qué productos se venden (más vendidos y activos)."""
import os
import re
import sys
import time
import unicodedata
from datetime import datetime, timedelta, timezone

import requests

import config
import db
from ml_api import MercadoLibre


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def categories(ml):
    """[(id, nombre único, nombre de la raíz)] de todas las categorías y subcategorías que cubre el sitio."""
    cats, names = [], {}
    for top in ml.get(f"sites/{config.SITE}/categories") or []:
        if top["id"] in config.EXCLUDED_CATEGORIES:
            continue
        for cid, name in ml.subcategories(top["id"]) + [(top["id"], top["name"])]:
            names.setdefault(name, []).append(top["name"])
            cats.append((cid, name, top["name"]))
    return [(c, n if len(names[n]) == 1 else f"{n} ({top})", top) for c, n, top in cats]


def prices_available(ml, conn):
    """¿La API entrega precios hoy? Prueba con unos cuantos productos conocidos."""
    ids = [r[0] for r in conn.execute("SELECT product_id FROM prices GROUP BY product_id ORDER BY MAX(seen_at) DESC LIMIT 8")]
    if not ids:
        return True
    for pid in ids:
        try:
            if ml.get(f"products/{pid}/items", limit=1):
                return True
        except requests.HTTPError as e:
            if e.response.status_code != 403:
                raise
    return False


def due(conn):
    """El catálogo se renueva una vez al día (o siempre que se lance a mano desde GitHub)."""
    last = conn.execute("SELECT MAX(confirmed_at) FROM catalog").fetchone()[0]
    return (os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch" or not last
            or datetime.now(timezone.utc) - datetime.fromisoformat(last) > timedelta(hours=config.CATALOG_REFRESH_HOURS))


def mark(conn, pid, category=None, rank=None, active=1):
    conn.execute(
        "INSERT INTO catalog(product_id, category, rank, confirmed_at, active) VALUES(?,?,?,?,?) ON CONFLICT(product_id) DO UPDATE SET "
        "category=COALESCE(excluded.category, category), rank=COALESCE(excluded.rank, rank), confirmed_at=excluded.confirmed_at, active=excluded.active",
        (pid, category, rank, now_iso(), active))


def add(ml, conn, pid, category, rank=None):
    """Registra un producto vigente; los que no conocíamos se consultan para tener nombre e imagen. True si quedó activo."""
    if not db.known_product(conn, pid):
        p = ml.product(pid)
        if not p or p.get("status") != "active" or not p["image"]:
            return False
        db.save_product(conn, p, category)
    mark(conn, pid, category, rank)
    return True


GENERIC = {"otros", "para", "acces", "produ", "artic", "mas"}


def stems(text):
    """Raíces de las palabras, para exigir que un resultado de búsqueda tenga que ver con la categoría."""
    t = unicodedata.normalize("NFD", text.lower()).encode("ascii", "ignore").decode()
    return {w[:5] for w in re.findall(r"[a-z]{4,}", t)} - GENERIC


def fill(ml, conn, name, have):
    """Completa una categoría chica hasta 12 productos con la búsqueda del catálogo. Devuelve cuántos son nuevos."""
    q, new = name.split(" (")[0], 0
    data = ml.get("products/search", site_id=config.SITE, status="active", q=q, limit=30) or {}
    for r in data.get("results", []):
        if have >= 12:
            break
        pics = r.get("pictures") or []
        if r.get("status") != "active" or not pics or not stems(q) & stems(r.get("name", "")):
            continue
        if not db.known_product(conn, r["id"]):
            db.save_product(conn, {"id": r["id"], "name": r["name"], "image": pics[0].get("url"),
                                   "link": f"https://www.mercadolibre.com.mx/p/{r['id']}"}, name)
            new += 1
        mark(conn, r["id"], name)
        have += 1
    return new


def refresh(ml, conn, minutes=None):
    """Renueva los más vendidos de cada categoría, completa las chicas con la búsqueda y revisa que los demás sigan activos."""
    deadline = time.time() + (minutes or config.MAX_RUN_MINUTES) * 60
    new = checked = blocked = 0
    started = now_iso()
    for cid, name, top in categories(ml):
        if time.time() > deadline:
            break
        ok = 0
        try:
            for rank, pid in enumerate(ml.best_sellers(cid, config.PRODUCTS_PER_CATEGORY), 1):
                was = db.known_product(conn, pid)
                if add(ml, conn, pid, name, rank):
                    ok += 1
                    new += not was
            if ok < 12 and name != top:
                new += fill(ml, conn, name, ok)
            blocked = 0
        except requests.HTTPError as e:
            blocked += 1
            print(f"::warning::{name}: HTTP {e.response.status_code}")
            if blocked >= 5:
                raise
        conn.commit()
    else:  # lista completa: los que ya no salieron entre los más vendidos pierden su lugar
        conn.execute("UPDATE catalog SET rank=NULL WHERE confirmed_at < ?", (started,))
    # los que tienen historial: ¿siguen en el catálogo? Primero los que llevan más tiempo sin revisarse
    rows = conn.execute(
        "SELECT p.product_id FROM (SELECT product_id, MAX(seen_at) m FROM prices GROUP BY product_id) p "
        "LEFT JOIN catalog c ON c.product_id=p.product_id "
        "WHERE p.m >= date((SELECT MAX(seen_at) FROM prices), ?) AND COALESCE(c.confirmed_at,'') < ? "
        "ORDER BY COALESCE(c.confirmed_at,''), p.m DESC", (f"-{config.CATALOG_DAYS} days", started)).fetchall()
    for (pid,) in rows:
        if time.time() > deadline:
            break
        try:
            p = ml.product(pid)
        except requests.HTTPError as e:
            if e.response.status_code == 403:
                continue
            raise
        mark(conn, pid, active=int(bool(p and p.get("status") == "active")))
        checked += 1
        if checked % 100 == 0:
            conn.commit()
    conn.commit()
    print(f"Catálogo renovado: {new} productos nuevos, {checked} revisados")


def run_blocked(conn, ml, why):
    print(f"::warning::Mercado Libre no entrega precios a la aplicación ({why}). Se publica el catálogo sin precios.")
    if due(conn):
        refresh(ml, conn)
    else:
        print("El catálogo ya se renovó hoy.")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    refresh(MercadoLibre(), db.connect(), int(sys.argv[1]) if len(sys.argv) > 1 else None)

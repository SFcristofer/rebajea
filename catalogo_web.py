"""Modo catálogo del sitio: sin precios actuales. generate_site.py lo usa solo cuando no hay precios recientes;
`g` es el propio módulo generate_site. Todo dato de precio que se muestra lleva la fecha en que se registró."""
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from html import escape

import config

BTN = "Ver precio actual en Mercado Libre"
TABS = [("Inicio", ""), ("Destacados", "ofertas/"), ("Categorías", "c/"), ("Más buscados", "t/"), ("♡ Favoritos", "favoritos/")]
DISCLAIMER = ("es un sitio independiente. Por ahora no mostramos precios actuales: el precio, el vendedor y la disponibilidad "
              "son los que veas en Mercado Libre al abrir cada producto; los precios del historial son de la fecha indicada. "
              "Como afiliado de Mercado Libre, podemos recibir una comisión por compras calificadas, sin costo extra para ti.")
FAQ = [
    ("¿Por qué no veo precios?",
     "Mercado Libre dejó de entregar los precios a nuestra aplicación. Preferimos no mostrar un precio viejo como si fuera el de hoy: "
     "usa el botón «Ver precio actual en Mercado Libre» para ver el precio real. En cuanto vuelva el acceso, mostraremos precios otra vez."),
    ("¿Qué significa «precio más bajo que registramos»?",
     "Es el precio más bajo que guardamos de ese producto, con la fecha en que lo vimos. No es el precio de hoy: "
     "te sirve para saber si el precio que ves ahora en Mercado Libre es bueno."),
    ("¿Cómo eligen los productos?",
     "Renovamos a diario los más vendidos de cada categoría de Mercado Libre y los juntamos con los productos que más han bajado de precio en nuestro historial."),
    ("¿Cuesta algo usar el sitio?", "No, es 100% gratuito para ti."),
]
S = {}  # fecha de actualización del catálogo y del último precio registrado


MESES = "ene feb mar abr may jun jul ago sep oct nov dic".split()


def day(iso):
    return f"{int(iso[8:10])} {MESES[int(iso[5:7]) - 1]} {iso[:4]}"


def load(g, conn):
    g.TABS, g.DISCLAIMER, g.FAQ = TABS, DISCLAIMER, FAQ
    last = conn.execute("SELECT MAX(seen_at) FROM prices").fetchone()[0] or ""
    upd = conn.execute("SELECT MAX(confirmed_at) FROM catalog").fetchone()[0] or last.replace(" ", "T") + "+00:00"
    S.update(last=last, updated=upd, day=(datetime.fromisoformat(upd) - timedelta(hours=6)).date().isoformat())  # hora del centro de México
    recent = (datetime.fromisoformat(upd) - timedelta(days=7)).isoformat()
    cat = {r[0]: r[1:] for r in conn.execute("SELECT product_id, rank, confirmed_at, active FROM catalog")}
    hist = {}
    for pid, price, seen, rep in conn.execute("SELECT product_id, price, seen_at, rep FROM prices WHERE seen_at >= date(?, '-90 day') "
                                              "ORDER BY seen_at, rowid", (last,)):
        hist.setdefault(pid, []).append((price, seen, rep))
    since = conn.execute("SELECT date(?, ?)", (last, f"-{config.CATALOG_DAYS} days")).fetchone()[0] or ""
    items = []
    for name, link, c, image, pid in conn.execute("SELECT name, link, category, image, id FROM products"):
        rank, confirmed, active = cat.get(pid, (None, "", None))
        h = hist.get(pid, [])
        priced = bool(h and h[-1][1] >= since and h[-1][2])
        fresh = bool(active and confirmed >= recent)
        if active == 0 or not image or not link or not (priced or fresh):
            continue
        rep = h[-1][2] if priced else ""
        med = sorted(x[0] for x in h)[len(h) // 2] if h else 0
        h = [x for x in h if x[0] >= 0.15 * med]  # un precio absurdo suele ser error del vendedor
        ps = [x[0] for x in h]
        low = min(ps, default=None)
        lowd = max((x[1] for x in h if x[0] == low), default="")
        drop = (med - low) / med * 100 if len(ps) >= 5 and med else 0
        label = ""
        if len(ps) >= 3:
            label = f"Precio más bajo que registramos: {g.money(low)}, el {day(lowd)}"
            if drop >= 10:
                label += f" (ha bajado hasta {drop:.0f}%)"
        elif rank:
            label = "Entre los más vendidos de su categoría"
        score = (max(0, 41 - rank) if rank else 0) + min(drop, 50) * .6 + g.REP_W.get(rep, 0) * 2 + (3 if fresh else 0)
        items.append(dict(id=pid, hd=[x[1][:10] for x in h], name=g.clean_title(name), link=link, cat=config.CAT_RENAME.get(c, c),
                          image=image, rep=rep, now=None, top=None, pct=0, ps=ps, since=h[0][1] if h else "", tag=label, is_flash=False,
                          light="", seen="", off=g.off_season(name), drop=drop, low=low, lowd=lowd, rank=rank, score=round(score, 2)))
    items.sort(key=lambda i: (i["off"], -i["score"], i["id"]))
    print(f"Modo catálogo: {len(items)} productos sin precio actual (último precio: {last[:10]}; catálogo: {upd[:10]})")
    return items


def card(g, i, up=""):
    e, link = escape, g.aff(i["link"])
    trend = f'<p class="trend"><span>{e(i["tag"])}</span></p>' if i["tag"] else ""
    page = f'<a class="hl" href="{up}{i["page"]}">📈 Ver historial de precio</a>' if i.get("page") else ""
    badge = '<span class="badge">Más vendido</span>' if i["rank"] and i["rank"] <= 5 else ""
    return (f'<div class="card" data-id="{e(i["id"])}">{badge}'
            f'<button class="fav" type="button" aria-label="Guardar en favoritos" data-id="{e(i["id"])}">♡</button>'
            f'<div class="img"><img src="{e(i["image"])}" alt="{e(i["name"])}" width="300" height="225" loading="lazy"></div>'
            f'<div class="body"><span class="cat" title="{e(i["cat"])}">{e(i["cat"])}</span>'
            f'<h3><a class="st" href="{e(link)}" target="_blank" rel="sponsored noopener">{e(i["name"])}</a></h3>'
            f'{trend}{page}<a class="go" href="{e(link)}" target="_blank" rel="sponsored noopener">{BTN} →</a></div></div>')


def item_ld(g, items, start=1):
    return {"@context": "https://schema.org", "@type": "ItemList", "itemListElement": [
        {"@type": "ListItem", "position": n, "name": i["name"],
         "url": f'{config.SITE_URL}/{i["page"]}' if i.get("page") else g.aff(i["link"])} for n, i in enumerate(items, start)]}


def hub(g, path, active, name, h1, lead, entries):
    up = g.rel(path)

    def tile(n, p, s):
        top = next((i for i in s if i["image"]), None)
        img = f'<img src="{escape(top["image"])}" alt="" loading="lazy">' if top else ""
        return f'<a class="tile" href="{up}{p}"><span class="ti">{img}</span><strong>{escape(n)}</strong><small>{len(s)} productos</small></a>'
    tiles = "".join(tile(*x) for x in sorted(entries, key=lambda x: -len(x[2])))
    crumb, ld = g.crumbs([(config.SITE_NAME, ""), (name, path)])
    body = f'<section class="wrap">{crumb}<h1 class="lh">{escape(h1)}</h1><p class="lead lh">{lead}</p><div class="tiles">{tiles}</div></section>'
    return g.layout(path, f"{h1} | {config.SITE_NAME}", lead, body, active, [ld])


def home(g, items, top, sellers, lists):
    def rail(h, sel, more):
        if len(sel) < 3:
            return ""
        return (f'<section class="wrap"><div class="sh"><h2>{h}</h2>{more}</div><div class="rail"><button class="nv l" aria-label="Anterior">‹</button>'
                f'<button class="nv r" aria-label="Siguiente">›</button><div class="grid feat">{"".join(card(g, i) for i in sel)}</div></div></section>')
    n, e = config.SITE_NAME, escape
    cats = [(p, c, s) for p, c, k, s in lists if k == "c"]
    uni = getattr(config, "UNISHOPP_URL", "")
    ads = getattr(config, "ADS_EMAIL", "")
    uni = (f'<a class="rb-uni" href="{e(uni)}" target="_blank" rel="sponsored noopener"><span class="rb-tag">Publicidad</span>'
           f'<strong>{e(config.UNISHOPP_TEXT)}</strong><span class="rb-go">Visitar →</span></a>') if uni else ""
    slot = (f'<a class="rb-hire" href="mailto:{ads}?subject=Quiero%20anunciarme%20en%20{n}">✉️ <strong>Anúnciate aquí</strong></a>') if ads else ""
    band = f'<section class="wrap rb-band">{uni}{slot}</section>' if uni or slot else ""
    every = '<a class="all" href="ofertas/">Ver todos →</a>'
    chips = "".join(f'<a class="chip" href="{p}">{g.icon(c)} {e(c)}</a>' for p, c, _ in cats[:14])
    rails = "".join(rail(f"{g.icon(c)} {e(c)}", [i for i in s if not i["off"]][:12], f'<a class="all" href="{p}">Ver todos →</a>') for p, c, s in cats[:6])
    faq = "".join(f"<details><summary>{e(q)}</summary><p>{e(a)}</p></details>" for q, a in FAQ)
    body = f"""<section class="hero"><div class="wrap"><p class="eyebrow"><span class="dot"></span> {len(items):,} productos de Mercado Libre México</p>
  <h1>Compara antes de comprar en <em>Mercado Libre</em></h1>
  <p class="lead">Los más vendidos de cada categoría y los productos que más han bajado de precio en nuestro historial. El precio de hoy lo ves en Mercado Libre.</p></div></section>
{band}{rail("Los más vendidos", sellers[:16], every)}{rail("Los que más han bajado antes", top[:16], every)}
<section class="wrap"><h2>Explora por categoría</h2><div class="chips wrapc">{chips}<a class="chip on" href="c/">Ver todas →</a></div></section>
{rails}
<section id="como-funciona" class="wrap how"><h2>Cómo funciona</h2><ol><li><strong>Busca</strong> el producto o explora su categoría.</li>
<li><strong>Revisa su historial:</strong> el precio más bajo que registramos y en qué fecha.</li>
<li><strong>Compara</strong> con el precio actual en Mercado Libre y decide.</li></ol></section>
<section id="faq" class="wrap"><h2>Preguntas frecuentes</h2>{faq}</section>"""
    ld = [{"@context": "https://schema.org", "@type": "WebSite", "name": n, "url": config.SITE_URL + "/",
           "potentialAction": {"@type": "SearchAction", "target": config.SITE_URL + "/buscar/?q={q}", "query-input": "required name=q"}},
          {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
              {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in FAQ]}]
    return g.layout("", f"{n} | Más vendidos e historial de precios en Mercado Libre México",
                    "Los más vendidos de Mercado Libre México por categoría y el historial de precios que registramos, con su fecha.", body, "Inicio", ld)


def product_page(g, i, related, cat_path):
    e, link, path = escape, g.aff(i["link"]), i["page"]
    trail = [(config.SITE_NAME, "")] + ([(i["cat"], cat_path)] if cat_path else []) + [(i["name"], path)]
    crumb, ld = g.crumbs(trail)
    hi = max(range(len(i["ps"])), key=lambda k: i["ps"][k])
    stats = [("Precio más bajo", f'{g.money(i["low"])} · {day(i["lowd"])}'), ("Precio más alto", f'{g.money(i["ps"][hi])} · {day(i["hd"][hi])}'),
             ("Registros", str(len(i["ps"])))]
    if i["drop"] >= 10:
        stats.append(("Ha bajado hasta", f'{i["drop"]:.0f}%'))
    box = "".join(f"<div><small>{k}</small><b>{v}</b></div>" for k, v in stats)
    rep = f'<p class="rep">Vendedor al {day(i["hd"][-1])}: {e(i["rep"])}</p>' if i["rep"] else ""
    rng = f'Precios registrados entre el {day(i["hd"][0])} y el {day(i["hd"][-1])}. No son el precio de hoy.'
    more = (f'<section class="wrap"><h2>Más en {e(i["cat"])}</h2><div class="grid">{"".join(card(g, r, g.rel(path)) for r in related)}</div></section>') if related else ""
    body = f"""<section class="wrap">{crumb}<div class="pp"><div class="ppi"><img src="{e(i['image'])}" alt="{e(i['name'])}" width="400" height="400"></div>
<div><h1 class="lh">{e(i['name'])}</h1><p class="lead">{e(i['tag'])}.</p>{rep}
<p class="cta"><a class="btn big" href="{e(link)}" target="_blank" rel="sponsored noopener">{BTN} →</a>
<button class="fav pf" type="button" aria-label="Guardar en favoritos" data-id="{e(i['id'])}">♡</button></p></div></div>
<h2>Historial de precio</h2>{g.chart(i)}<div class="stats">{box}</div><p class="lead">{rng}</p></section>{more}"""
    return g.layout(path, f"{i['name'][:70]}: historial de precio | {config.SITE_NAME}",
                    f"{i['tag']}. Historial de precio de {i['name'][:80]} en Mercado Libre México.", body, "", [ld])


def listings(g, items):
    out = []
    for c, _ in Counter(i["cat"] for i in items).most_common():
        sel = [i for i in items if i["cat"] == c]
        if len(sel) >= 3:
            out.append((f"c/{g.slug(c)}/", c, "c", sel))
    for name, rx in g.TOPICS:
        head = 28 if name in g.HEAD_ONLY else None
        sel = [i for i in items if re.search(rx, i["name"][:head]) and not re.search(g.ACCESORIO, i["name"])]
        if len(sel) >= 5:
            out.append((f"t/{g.slug(name)}/", name, "t", sel))
    return out


def legal(g):
    swaps = [("rastrea precios públicos de Mercado Libre México y muestra bajas de precio frente a su historial",
              "muestra productos de Mercado Libre México y el historial de los precios que registramos, con su fecha"),
             ("Los precios, descuentos y disponibilidad provienen de la API de Mercado Libre y pueden cambiar en cualquier momento, o contener errores.",
              "Por ahora no mostramos precios actuales. Los precios del historial se registraron en la fecha indicada y pueden contener errores."),
             ("Solo mostramos vendedores con buena reputación, pero no garantizamos",
              "El vendedor y la disponibilidad actuales no los verificamos, y no garantizamos")]
    pages = g.legal_pages()
    for a, b in swaps:
        assert a in pages["terminos/"], a  # si cambia el texto original hay que actualizar esta lista
        pages["terminos/"] = pages["terminos/"].replace(a, b)
    return pages


def build(g, items):
    n, up = config.SITE_NAME, f'Catálogo actualizado el {day(S["day"])}.'
    for i in items:
        i["k"] = []
        if len(i["ps"]) >= 5 and max(i["ps"]) != min(i["ps"]):
            i["page"] = f"p/{g.slug(i['name'])[:60].strip('-')}-{i['id'].lower()}/"
    lists = listings(g, items)
    ok = [i for i in items if not i["off"]]
    top = g.mix(sorted((i for i in ok if i["drop"] >= 15), key=lambda i: -i["drop"])[:400])
    sellers = g.mix(sorted((dict(i, score=1000 - i["rank"]) for i in ok if i["rank"]), key=lambda i: -i["score"]))
    feat = g.mix([i for i in ok if i["rank"] or i["drop"] >= 10])
    cpath = {c: p for p, c, k, _ in lists if k == "c"}
    by_cat = {}
    for i in items:
        by_cat.setdefault(i["cat"], []).append(i)
    pages = {"": home(g, items, top, sellers, lists), "buscar/": g.search_page(), **legal(g)}
    for i in items:
        if i.get("page"):
            near = [r for r in by_cat[i["cat"]] if r is not i and not r["off"]][:8]
            pages[i["page"]] = product_page(g, i, near, cpath.get(i["cat"]))
    trail0 = [(n, "")]
    seasons = [(s, f"temporada/{sl}/", when, (top if rx is None else [i for i in ok if re.search(rx, i["name"])])[:240])
               for s, sl, when, rx in g.SPECIAL]
    for s, p, when, sel in seasons:
        what = "productos que antes han bajado de precio" if s in ("Buen Fin", "Hot Sale") else "ideas de productos para esa fecha"
        lead = f"{s} en México es {when}. Aquí juntamos {len(sel)} {what}. {up}"
        pages.update(g.paged(p, "", trail0 + [("Temporadas", "temporada/"), (s, p)], f"{s}: ideas de compra en Mercado Libre México", lead,
                             f"{s}: ideas de compra", lead, sel, robots="index, follow" if sel else "noindex, follow"))
    pages["temporada/"] = hub(g, "temporada/", "", "Temporadas", "Ideas por temporada y fechas especiales",
                              "Buen Fin, Hot Sale, Navidad, Reyes, Día de las Madres y más: ideas de compra en Mercado Libre México.",
                              [(s, p, sel) for s, p, _, sel in seasons if sel])
    crumb, ld = g.crumbs(trail0 + [("Favoritos", "favoritos/")])
    pages["favoritos/"] = g.layout("favoritos/", f"Mis favoritos | {n}", "Los productos que guardaste en este navegador.",
                                   f'<section class="wrap">{crumb}<h1 class="lh">♡ Mis favoritos</h1>'
                                   '<p class="lead lh">Se guardan solo en este navegador. Toca ♡ en cualquier producto para agregarlo.</p>'
                                   '<div class="grid" id="fav"></div><p class="none" id="fnone" hidden>Aún no tienes favoritos. '
                                   '<a class="chip" href="../ofertas/">Ver destacados</a></p></section>', "♡ Favoritos", [ld], robots="noindex, follow")
    crumb, ld = g.crumbs(trail0 + [("Relámpago", "relampago/")])
    pages["relampago/"] = g.layout("relampago/", f"Ofertas relámpago en pausa | {n}", "Ofertas relámpago en pausa.",
                                   f'<section class="wrap">{crumb}<h1 class="lh">Ofertas relámpago en pausa</h1><p class="lead lh">Por ahora Mercado Libre no nos '
                                   'entrega precios, así que no podemos detectarlas. <a class="chip" href="../ofertas/">Ver destacados</a></p></section>',
                                   "", [ld], robots="noindex, follow")
    lead = f"{len(feat)} productos: los más vendidos de cada categoría y los que más han bajado de precio antes. {up}"
    pages.update(g.paged("ofertas/", "Destacados", trail0 + [("Destacados", "ofertas/")], "Productos destacados en Mercado Libre México",
                         lead, "Productos destacados en Mercado Libre", lead, feat))
    for kind, tab, h1, lead in (("c", "Categorías", "Productos por categoría", "Elige una categoría para ver sus más vendidos y su historial de precios en Mercado Libre México."),
                                ("t", "Más buscados", "Lo más buscado en Mercado Libre", "Pantallas, laptops, audífonos, electrodomésticos y consolas en Mercado Libre México.")):
        pages[f"{kind}/"] = hub(g, f"{kind}/", tab, tab, h1, lead, [(c, p, s) for p, c, k, s in lists if k == kind])
    for path, name, kind, sel in lists:
        tab = "Categorías" if kind == "c" else "Más buscados"
        lead = f"{len(sel)} productos de {escape(name)}: los más vendidos y los que han bajado de precio antes. El precio de hoy lo ves en Mercado Libre. {up}"
        desc = f"{len(sel)} productos de {name} en Mercado Libre México con su historial de precios registrado. {up}"
        if name == g.TV_ALL:
            lead += " Por tamaño: " + " ".join(f'<a class="chip" href="%UP%{q}">{t[len(name) + 4:]}</a>' for q, t, k, _ in lists if t.startswith(name + " de"))
        pages.update(g.paged(path, tab, trail0 + [(tab, f"{kind}/"), (name, path)], f"{name} en Mercado Libre México", desc,
                             f"{name} en Mercado Libre", lead, sel))
    return pages


def search_index(g, items):
    return [dict(n=i["name"], c=i["cat"], d=0, h=round(i["drop"]), z=i["score"], l=g.aff(i["link"]), i=i["image"] or "", r=i["rep"],
                 g=i["tag"], id=i["id"], f=0, k=[], u=i.get("page", "")) for i in items]


def status():
    return {"updated": S["updated"], "mode": "catalog"}

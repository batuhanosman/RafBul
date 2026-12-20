"""Ürün arama, raf konumu ve alışveriş listesi. Koridor kodu modelde üretilmez."""

from __future__ import annotations

import json
import re
from pathlib import Path

from config import CATALOG_PATH, LIST_PATH, STORE_PATH

_FOLD = str.maketrans({
    "ş": "s",
    "ğ": "g",
    "ü": "u",
    "ö": "o",
    "ç": "c",
    "â": "a",
    "î": "i",
    "û": "u",
})

_STOP = {
    "bir", "icin", "ile", "ve", "veya", "mi", "mu", "ne", "nedir",
    "lazim", "istiyorum", "ariyorum", "bul", "lutfen", "bana",
}


def fold(text: str) -> str:
    value = str(text).strip()
    value = value.replace("İ", "i").replace("I", "i").replace("ı", "i")
    value = value.casefold().translate(_FOLD)
    value = value.replace("̇", "")
    return " ".join(value.split())


def money(value: int | float) -> str:
    return f"{int(value):,}".replace(",", ".")


def load_store(path: Path | None = None) -> dict:
    return json.loads((path or STORE_PATH).read_text(encoding="utf-8"))


def load_catalog(path: Path | None = None) -> list[dict]:
    return json.loads((path or CATALOG_PATH).read_text(encoding="utf-8"))


def location_text(product: dict) -> str:
    return (
        f"Showroom: {product['showroom']}. "
        f"Depo: Koridor {product['aisle']}, Raf {product['bay']}, Kutu {product['bin']}."
    )


def product_card(product: dict) -> dict:
    stock = int(product["stock"])
    return {
        "id": product["id"],
        "name": product["name"],
        "color": product["color"],
        "room": product["room"],
        "width_cm": product["width_cm"],
        "price_try": product["price_try"],
        "price": f"{money(product['price_try'])} TL",
        "has_lid": product["has_lid"],
        "stock": stock,
        "in_stock": stock > 0,
        "location": location_text(product),
        "aisle": product["aisle"],
        "bay": product["bay"],
        "bin": product["bin"],
        "summary": product["summary"],
    }


def find_products(
    query: str = "",
    room: str = "",
    max_width_cm: str | int | float | None = "",
    max_price: str | int | float | None = "",
    color: str = "",
    needs_lid: str = "",
    in_stock_only: str = "",
    catalog: list[dict] | None = None,
) -> dict:
    products = catalog if catalog is not None else load_catalog()
    width = _number(max_width_cm)
    price = _number(max_price)
    lid = _lid_flag(needs_lid)
    stock_only = fold(str(in_stock_only)) in {"1", "evet", "true", "stokta"}
    room_key = fold(room)
    color_key = fold(color)
    tokens = _tokens(query)

    matched = []
    for product in products:
        if room_key and room_key not in fold(product["room"]) and fold(product["room"]) not in room_key:
            continue
        if width is not None and product["width_cm"] > width:
            continue
        if price is not None and product["price_try"] > price:
            continue
        if color_key and color_key not in fold(product["color"]):
            continue
        if lid is True and not product["has_lid"]:
            continue
        if lid is False and product["has_lid"]:
            continue
        if stock_only and int(product["stock"]) <= 0:
            continue
        score = _score(product, tokens)
        if tokens and score < len(tokens):
            continue
        matched.append((score, product))

    matched.sort(key=lambda item: (-item[0], item[1]["price_try"], item[1]["width_cm"]))
    cards = [product_card(product) for _score_value, product in matched[:5]]
    if not cards:
        return {
            "status": "NOT_FOUND",
            "message": "Bu ölçütlere uyan ürün katalogda yok. Yer kodu üretilmedi.",
            "products": [],
            "needs_clarification": False,
        }

    ambiguous = len(matched) > 3 and width is None and price is None and not color_key
    message = f"{len(cards)} ürün bulundu."
    if ambiguous:
        message += " Sonuçlar geniş. Genişlik, bütçe veya oda sorulmalı."
    return {
        "status": "OK",
        "message": message,
        "products": cards,
        "needs_clarification": ambiguous,
        "match_count": len(matched),
    }


def shelf_location(product_ref: str, catalog: list[dict] | None = None) -> dict:
    products = catalog if catalog is not None else load_catalog()
    found = resolve_products(product_ref, products)
    if not found:
        return {
            "status": "NOT_FOUND",
            "message": f"'{product_ref}' katalogda yok. Yer kodu üretilmedi.",
        }
    if len(found) > 1:
        options = ", ".join(f"{item['id']} {item['name']} {item['color']}" for item in found)
        return {
            "status": "NEED_INFO",
            "message": f"Birden fazla ürün uyuyor. Ürün kodunu seçin: {options}.",
            "candidates": [product_card(item) for item in found],
        }
    product = found[0]
    card = product_card(product)
    if card["in_stock"]:
        message = (
            f"{product['id']} {product['name']} ({product['color']}) stokta. "
            f"{card['location']} Fiyat: {card['price']}."
        )
    else:
        message = (
            f"{product['id']} {product['name']} ({product['color']}) stokta yok. "
            f"Showroom yeri yine de {product['showroom']}. Depodan alınamaz. "
            "Benzer ürün için suggest_similar kullanılmalı."
        )
    return {"status": "OK" if card["in_stock"] else "OUT_OF_STOCK", "message": message, "product": card}


def suggest_similar(
    product_ref: str,
    max_price: str | int | float | None = "",
    catalog: list[dict] | None = None,
) -> dict:
    products = catalog if catalog is not None else load_catalog()
    found = resolve_products(product_ref, products)
    if not found:
        return {
            "status": "NOT_FOUND",
            "message": f"'{product_ref}' katalogda yok. Alternatif üretilmedi.",
            "products": [],
        }
    if len(found) > 1:
        options = ", ".join(item["id"] for item in found)
        return {
            "status": "NEED_INFO",
            "message": f"Hangi ürünün alternatifi olduğu net değil. Kodlar: {options}.",
            "products": [],
        }

    base = found[0]
    budget = _number(max_price)
    if budget is None:
        budget = base["price_try"]
    ranked = []
    for product in products:
        if product["id"] == base["id"]:
            continue
        if product["category"] != base["category"]:
            continue
        if int(product["stock"]) <= 0:
            continue
        if product["price_try"] > budget:
            continue
        width_gap = abs(product["width_cm"] - base["width_cm"])
        same_room = 0 if product["room"] == base["room"] else 1
        lid_gap = 0 if product["has_lid"] == base["has_lid"] else 1
        ranked.append((same_room, lid_gap, width_gap, product["price_try"], product))
    ranked.sort(key=lambda item: item[:4])
    cards = [product_card(item[-1]) for item in ranked[:3]]
    if not cards:
        return {
            "status": "NOT_FOUND",
            "message": (
                f"{base['id']} için {money(budget)} TL altında stokta alternatif yok."
            ),
            "products": [],
        }
    names = "; ".join(
        f"{card['id']} {card['name']} {card['color']}, {card['price']}, {card['location']}"
        for card in cards
    )
    return {
        "status": "OK",
        "message": f"{base['id']} yerine önerilenler: {names}",
        "products": cards,
        "budget_try": budget,
    }


def add_to_list(product_ref: str, list_path: Path | None = None, catalog: list[dict] | None = None) -> dict:
    located = shelf_location(product_ref, catalog)
    if located["status"] not in {"OK", "OUT_OF_STOCK"}:
        return located
    product = located["product"]
    path = list_path or LIST_PATH
    items = _read_list(path)
    if any(item["id"] == product["id"] for item in items):
        return {
            "status": "OK",
            "message": f"{product['id']} zaten listede. {product['location']}",
            "items": items,
        }
    items.append({
        "id": product["id"],
        "name": product["name"],
        "color": product["color"],
        "price": product["price"],
        "location": product["location"],
        "in_stock": product["in_stock"],
    })
    path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    stock_note = "" if product["in_stock"] else " Stokta yok, alternatif bakılmalı."
    return {
        "status": "OK",
        "message": f"{product['id']} listeye eklendi. {product['location']}{stock_note}",
        "items": items,
    }


def show_list(list_path: Path | None = None) -> dict:
    items = _read_list(list_path or LIST_PATH)
    if not items:
        return {"status": "OK", "message": "Alışveriş listesi boş.", "items": []}
    lines = [
        f"{item['id']} {item['name']} ({item['color']}): {item['location']}"
        for item in items
    ]
    return {
        "status": "OK",
        "message": "Listedeki ürünler ve yerleri: " + " | ".join(lines),
        "items": items,
    }


def resolve_products(product_ref: str, catalog: list[dict] | None = None) -> list[dict]:
    products = catalog if catalog is not None else load_catalog()
    key = fold(product_ref).replace(":", "")
    if not key:
        return []
    compact = key.replace(" ", "").replace("-", "")
    by_id = [
        product for product in products
        if fold(product["id"]).replace("-", "") == compact or fold(product["id"]) == key
    ]
    if by_id:
        return by_id
    exact = [product for product in products if fold(product["name"]) == key]
    if exact:
        return exact
    partial = [
        product for product in products
        if key in fold(product["name"]) or key in fold(product["id"])
    ]
    return partial


def iter_chunks(catalog: list[dict] | None = None) -> list[str]:
    products = catalog if catalog is not None else load_catalog()
    chunks = []
    for product in products:
        lid = "kapaklı" if product["has_lid"] else "kapaksız"
        chunks.append(
            f"{product['id']} {product['name']} {product['color']}. "
            f"Oda: {product['room']}. Kategori: {product['category']}. "
            f"Genişlik: {product['width_cm']} cm. Fiyat: {money(product['price_try'])} TL. "
            f"{lid}. {product['summary']} "
            f"Etiketler: {', '.join(product['tags'])}."
        )
    return chunks


def _tokens(query: str) -> list[str]:
    return [token for token in re.findall(r"[a-z0-9]+", fold(query)) if token not in _STOP and len(token) > 1]


def _score(product: dict, tokens: list[str]) -> int:
    if not tokens:
        return 1
    haystack = fold(" ".join([
        product["id"],
        product["name"],
        product["series"],
        product["category"],
        product["room"],
        product["color"],
        product["summary"],
        " ".join(product["tags"]),
        "kapakli" if product["has_lid"] else "kapaksiz",
    ]))
    score = 0
    for token in tokens:
        if token in haystack:
            score += 2
        elif any(token in part or part in token for part in haystack.split() if len(part) > 3):
            score += 1
    return score


def _number(value) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = fold(str(value)).replace("tl", "").replace("cm", "")
    text = text.replace(".", "").replace(",", ".")
    match = re.search(r"\d+(?:\.\d+)?", text)
    if not match:
        return None
    return float(match.group(0))


def _lid_flag(value: str) -> bool | None:
    key = fold(str(value))
    if key in {"evet", "var", "kapakli", "true", "1"}:
        return True
    if key in {"hayir", "yok", "kapaksiz", "false", "0"}:
        return False
    return None


def _read_list(path: Path) -> list[dict]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    return data if isinstance(data, list) else []

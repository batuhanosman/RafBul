"""Ajan araçları. Raf kodunu katalog motorundan alır."""

from __future__ import annotations

import json

from langchain_core.tools import tool

from catalog import add_to_list, find_products, shelf_location, show_list, suggest_similar


def _json(payload) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _error(message: str) -> str:
    return _json({"status": "ERROR", "message": message})


@tool
def search_products(
    query: str = "",
    room: str = "",
    max_width_cm: str = "",
    max_price: str = "",
    color: str = "",
    needs_lid: str = "",
    in_stock_only: str = "",
) -> str:
    """Katalogda ürün arar. query ihtiyacı anlatır. room örnek: mutfak, salon, çalışma, yatak odası, banyo.
    max_width_cm ve max_price sayı olur. needs_lid: evet veya hayır. in_stock_only: evet."""
    try:
        return _json(find_products(
            query=query,
            room=room,
            max_width_cm=max_width_cm,
            max_price=max_price,
            color=color,
            needs_lid=needs_lid,
            in_stock_only=in_stock_only,
        ))
    except Exception as error:
        return _error(f"Ürün araması tamamlanamadı: {error}")


@tool
def describe_need(question: str) -> str:
    """Belirsiz ihtiyacı ürün kartlarıyla eşler. Koridor ve raf kodu döndürmez."""
    try:
        from rag import get_rag
        return get_rag().ask(question)
    except FileNotFoundError as error:
        return str(error)
    except Exception as error:
        return f"Ürün açıklaması aranamadı: {error}"


@tool
def locate_product(product_ref: str) -> str:
    """Ürün kodu veya adıyla showroom yerini, koridoru, rafı ve kutuyu döndürür.
    product_ref örnek: ED-101. Stok yoksa bunu açıkça söyler."""
    try:
        return _json(shelf_location(product_ref))
    except Exception as error:
        return _error(f"Raf bilgisi alınamadı: {error}")


@tool
def similar_products(product_ref: str, max_price: str = "") -> str:
    """Stokta olmayan veya bütçeyi aşan ürünün yerine stoktaki yakın ürünleri ve yerlerini döndürür."""
    try:
        return _json(suggest_similar(product_ref, max_price=max_price))
    except Exception as error:
        return _error(f"Alternatif aranamadı: {error}")


@tool
def remember_product(product_ref: str) -> str:
    """Seçilen ürünü alışveriş listesine ekler ve raf yerini kaydeder."""
    try:
        return _json(add_to_list(product_ref))
    except Exception as error:
        return _error(f"Listeye eklenemedi: {error}")


@tool
def shopping_list(topic: str = "") -> str:
    """Alışveriş listesindeki ürünleri ve raf yerlerini gösterir. topic boş bırakılır."""
    try:
        return _json(show_list())
    except Exception as error:
        return _error(f"Liste okunamadı: {error}")


if __name__ == "__main__":
    print(search_products.invoke({
        "query": "kapaklı kutu",
        "room": "mutfak",
        "max_width_cm": "40",
        "needs_lid": "evet",
    }))
    print(locate_product.invoke({"product_ref": "ED-101"}))
    print(similar_products.invoke({"product_ref": "ED-102", "max_price": "300"}))

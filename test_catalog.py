"""Katalog aramasını ve raf kodunu model olmadan doğrular."""

from __future__ import annotations

import tempfile
from pathlib import Path

import catalog


def check(name: str, condition: bool, detail: str = "") -> None:
    if not condition:
        raise SystemExit(f"FAIL {name} {detail}")
    print(f"OK   {name}")


def main() -> None:
    narrow = catalog.find_products(
        query="kapaklı kutu",
        room="mutfak",
        max_width_cm=40,
        needs_lid="evet",
    )
    ids = [item["id"] for item in narrow["products"]]
    check("dar kapakli", narrow["status"] == "OK" and "ED-101" in ids and "ED-103" not in ids)
    check("raf kodu aramada", all(item["aisle"] and item["bay"] and item["bin"] for item in narrow["products"]))

    cheap = catalog.find_products(query="kapaklı", room="mutfak", max_price="300 TL", needs_lid="evet")
    check("butce", cheap["status"] == "OK" and all(item["price_try"] <= 300 for item in cheap["products"]))

    missing = catalog.find_products(query="uçan halı")
    check("katalog disi", missing["status"] == "NOT_FOUND" and missing["products"] == [])

    place = catalog.shelf_location("ED-101")
    check("raf yeri", place["status"] == "OK" and "Koridor 08" in place["message"] and "Raf A" in place["message"])
    colon = catalog.shelf_location("ED-1:01")
    check("bozuk kod", colon["status"] == "OK" and colon["product"]["id"] == "ED-101")

    empty = catalog.shelf_location("ED-102")
    check("stok yok", empty["status"] == "OUT_OF_STOCK" and "stokta yok" in empty["message"])

    unknown = catalog.shelf_location("ED-000")
    check("bilinmeyen kod", unknown["status"] == "NOT_FOUND" and "Koridor 0" not in unknown["message"])

    twin = catalog.shelf_location("NOVA 38 kapaklı sepet")
    check("cift isim", twin["status"] == "NEED_INFO" and "ED-105" in twin["message"] and "ED-106" in twin["message"])

    similar = catalog.suggest_similar("ED-102", max_price=300)
    similar_ids = [item["id"] for item in similar["products"]]
    check("alternatif", similar["status"] == "OK" and "ED-102" not in similar_ids and similar_ids)
    check("alternatif stokta", all(item["in_stock"] for item in similar["products"]))
    check("alternatif butce", all(item["price_try"] <= 300 for item in similar["products"]))

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "liste.json"
        added = catalog.add_to_list("ED-101", list_path=path)
        check("listeye ekle", added["status"] == "OK" and added["items"][0]["id"] == "ED-101")
        shown = catalog.show_list(path)
        check("liste yeri", "Koridor 08" in shown["message"])
        again = catalog.add_to_list("ED-101", list_path=path)
        check("tekrar ekleme", len(again["items"]) == 1)

    chunks = catalog.iter_chunks()
    check("parca sayisi", len(chunks) == len(catalog.load_catalog()))
    check("parca kodu", any(chunk.startswith("ED-101") for chunk in chunks))
    print("\nKatalog testleri geçti.")


if __name__ == "__main__":
    main()

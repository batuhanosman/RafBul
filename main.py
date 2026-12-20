"""RafBul sohbet döngüsü."""

from __future__ import annotations

from time import perf_counter
from uuid import uuid4

from agents import answer_question

EXAMPLES = (
    "Mutfak için 40 cm'den dar kapaklı kutu arıyorum.",
    "ED-101 nerede duruyor?",
    "LINA 44 kapaklı kutu stokta mı, yerine ne alabilirim?",
    "800 TL'yi geçmeyen kapaklı mutfak kutusu ve raf yeri.",
    "Az önce baktığım ürünü listeye ekle.",
    "Uçan halı var mı?",
)


def main() -> None:
    print("RafBul")
    print("Evim Depo örnek mağazasında ürünü bulur, önerir ve raf yerini söyler.")
    print("Resmi bir IKEA uygulaması değildir. Çıkmak için: exit\n")
    print("Örnekler:")
    for example in EXAMPLES:
        print(f"- {example}")

    thread_id = str(uuid4())

    while True:
        try:
            question = input("\nMüşteri: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGörüşürüz.")
            break

        if question.lower() in {"exit", "quit", "çık"}:
            break
        if not question:
            continue
        if len(question) > 2000:
            print("İstek 2000 karakteri geçmesin. Kısa yazıp yeniden deneyin.")
            continue

        started = perf_counter()
        try:
            answer, calls = answer_question(question, thread_id)
            for call in calls:
                print(f"\nYÖNLENDİRME: {call}")
            print(f"\nAsistan: {answer}")
        except Exception as error:
            print(f"AKIŞ HATASI: {error}")
            print("Yer kodu üretilmedi. Ürünü ölçü, oda veya ürün koduyla yeniden sorun.")

        print(f"Süre: {perf_counter() - started:.1f} sn")


if __name__ == "__main__":
    main()

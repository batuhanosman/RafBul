# RafBul

RafBul, büyük bir ev mağazasında aranan ürünü bulur, yakın bir öneri sunar ve ürünün showroom ile depo yerini söyler. Örnek mağazanın adı Evim Depo'dur. Uygulama resmi bir IKEA ürünü değildir; katalog ve raf kodları eğitim için yazılmış örnek veridir.

IKEA düzenindeki asıl zorluk ürün adını bilmemektir. Müşteri “mutfak için 40 cm’den dar kapaklı kutu” der. Sistem uygun ürünü seçer, stok yoksa alternatif önerir, sonra `Koridor 08, Raf A, Kutu 02` gibi yeri katalogdan okur.

## Çözülen problem

Ürün bulmak üç ayrı iştir:

1. Belirsiz ihtiyacı katalogdaki ürünle eşlemek.
2. Stok, ölçü ve bütçeye göre öneriyi daraltmak.
3. Seçilen ürünün koridor, raf ve kutu kodunu söylemek.

Yer kodu modelin yazdığı bir tahmin değildir. `data/urunler.json` içindeki `aisle`, `bay` ve `bin` alanları `locate_product` aracıyla döner. Ürün katalogda yoksa koridor üretilmez. Aynı adlı iki ürün varsa asistan kod seçilmesini ister.

Tek bir model çağrısı stok adedini ve raf kodunu güvenilir tutamaz. RafBul bu yüzden supervisor, ürün ajanı, raf ajanı, katalog araçları ve ürün açıklaması için RAG kullanır.

## Mimari

```mermaid
flowchart TD
    A["Müşteri isteği"] --> B["Supervisor"]
    B --> C["Ürün ajanı"]
    B --> D["Raf ajanı"]
    C --> E["search_products"]
    C --> F["describe_need"]
    F --> G["FAISS + reranker"]
    D --> H["locate_product"]
    D --> I["similar_products"]
    D --> J["remember_product / shopping_list"]
    E --> K["urunler.json"]
    H --> K
    I --> K
    J --> L["liste.json"]
```

| Ajan | Araçlar | İş |
|---|---|---|
| Supervisor | `ask_product_agent`, `ask_floor_agent` | Ürün ve yer sorusunu ayırır, önceki turu hatırlar |
| Ürün ajanı | `search_products`, `describe_need` | İhtiyaca uyan ürünü ve fiyatı bulur |
| Raf ajanı | `locate_product`, `similar_products`, `remember_product`, `shopping_list` | Koridoru söyler, alternatif ve liste tutar |

Hafıza supervisor üzerindeki `InMemorySaver` ile oturumun `thread_id` değerine bağlıdır. “Bu ürünün fiyatı neydi?” sorusu bir önceki turdaki ürün koduna bağlanır. Yerel `qwen3:4b` araç çağrısını tamamlamazsa aynı katalog araçları kural ile çalışır. Koridor kodu yine `urunler.json` içinden okunur.

## Örnek katalog

28 ürün vardır. Birkaç demo kaydı:

| Kod | Ürün | Genişlik | Fiyat | Stok | Depo yeri |
|---|---|---|---|---|---|
| ED-101 | LINA 34 kapaklı kutu, beyaz | 34 cm | 249 TL | 14 | Koridor 08, Raf A, Kutu 02 |
| ED-102 | LINA 44 kapaklı kutu, beyaz | 44 cm | 329 TL | 0 | Koridor 08, Raf A, Kutu 04 |
| ED-105 | NOVA 38 kapaklı sepet, gri | 38 cm | 279 TL | 11 | Koridor 07, Raf C, Kutu 08 |
| ED-106 | NOVA 38 kapaklı sepet, bej | 38 cm | 279 TL | 6 | Koridor 11, Raf A, Kutu 03 |
| ED-202 | MIRA 5 göz raf | 120 cm | 1.499 TL | 0 | Koridor 16, Raf B, Kutu 05 |

ED-105 ile ED-106 aynı adı taşır. Yalnızca “NOVA 38 kapaklı sepet” denirse yer söylenmez, kod istenir.

## Teknolojiler

| Teknoloji | Gerekçe |
|---|---|
| Python | Katalog motoru ve ajanlar |
| LangChain + LangGraph | Tool calling, supervisor ve oturum hafızası |
| Ollama, `qwen3:4b` | Araç çağıran ajanlar, sıcaklık 0 |
| Ollama, `gemma3:4b` | Ürün açıklaması eşlemesi |
| Qwen3-Embedding-0.6B + FAISS | Belirsiz ihtiyacı ürün kartına bağlamak |
| Qwen3-Reranker-0.6B | İlk adayları yeniden sıralamak |
| JSON | Katalog, mağaza ve alışveriş listesi |
| `.env` | Model adı ve Ollama adresi |

Reranker yüklenemezse arama durmaz. Kartlar soruyla kelime örtüşmesine göre sıralanır.

## Kurulum

```bash
cd RafBul
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
ollama pull qwen3:4b
ollama pull gemma3:4b
python build_index.py
```

Ollama servisi ayakta olmalıdır. Embedding modeli ilk indeks üretiminde yüklenir.

## Çalıştırma

Model olmadan katalog ve raf kodunu doğrulamak için:

```bash
python test_catalog.py
```

Araç denemesi:

```bash
python tools.py
```

Sohbet:

```bash
python main.py
```

Ajan değerlendirmesi:

```bash
python evaluate.py
```

## Örnek diyaloglar

Ürün önerisi:

```text
Müşteri: Mutfak için 40 cm'den dar kapaklı kutu arıyorum.
```

Beklenen ürünlerden biri ED-101. 54 cm'lik LINA 54 bu ölçüde elenir.

Raf yeri:

```text
Müşteri: ED-101 nerede duruyor?
```

Beklenen: Koridor 08, Raf A, Kutu 02. Showroom: Kat 1, Mutfak, örnek 3.

Stok yok:

```text
Müşteri: ED-102 stokta mı, yerine ne alabilirim?
```

ED-102 stokta yoktur. Alternatif stokta ve aynı kategoride olmalıdır. Yeri alternatifin kendi koridorudur.

Katalog dışı:

```text
Müşteri: Uçan halı var mı, hangi rafta?
```

Ürün bulunamadı denir. Koridor numarası söylenmez.

Hafıza:

```text
Müşteri: ED-101 ürününe bakıyorum.
Müşteri: Bu ürünün raf yeri neresi?
```

İkinci cevap Koridor 08 içermelidir.

## Değerlendirme

`evaluate.py` her testi ayrı oturumda çalıştırır. Yönlendirme, cevap anahtarı, thinking etiketi ve süre ölçülür. Anahtar kelime anlamın tamamını ölçmez. Raf kodunun doğruluğu `test_catalog.py` ile modelden bağımsız kontrol edilir.

## Güvenlik

Model adı ve Ollama adresi `.env` içindedir. `.env` repoya girmez. Katalog örnek veridir. API anahtarı yoktur.

## Ekran görüntüleri

![Ürün önerisi](screenshots/01-urun-onerisi.png)

![Raf yeri](screenshots/02-raf-yeri.png)

![Stok yok ve alternatif](screenshots/03-stok-yok.png)

![Katalog dışı soru](screenshots/04-katalog-disi.png)

![Değerlendirme](screenshots/05-evaluation.png)

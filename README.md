# ŞarjRota Ankara

**Ankara’da elektrikli araçlar için şarj duraklı rota planlayıcı.** Başlangıç ve varışı seç, aracın batarya bilgilerini gir, nerede ve ne kadar süre şarj edeceğini haritada gör.

BMT317 Algoritmalar dönem projesi. Arayüz React ve Leaflet, API FastAPI, rota algoritmaları Python ile geliştirildi.

[Proje teslim raporu (PDF)](output/pdf/SarjRota-Ankara-BMT317-Teslim-Raporu.pdf) · [Proje teslim raporu (Word)](output/docx/SarjRota-Ankara-BMT317-Teslim-Raporu.docx) · [Ankara veri seti](data/ankara.json) · [Deney sonuçları](data/benchmark.json)

## Uygulamada neler var?

- **Rota planlayıcı** — Hazır konum, şarj istasyonu veya haritada seçtiğin bir noktayla rota oluştur. Sürüş bölümlerini kilometre ve süreyle, şarj duraklarını tahmini bekleme süresi ve batarya değişimiyle gör.
- **Şarj istasyonları** — Open Charge Map’te kayıtlı açık lisanslı Ankara istasyonlarını ilçe veya istasyon adıyla ara. Uygun bir istasyonu başlangıç veya varış olarak kullan.
- **Performans analizi** — Dijkstra ve A* sonuçlarını karşılaştır. Açgözlü ve dinamik programlama yöntemlerinin çalışma süresini, bellek kullanımını ve çözüm kalitesini grafiklerde incele. Ölçümleri CSV olarak indir.

## Hızlı başlangıç

Gereksinimler **Python 3.10+** ve **Node.js 20+**.

```bash
git clone https://github.com/muhammedaliatik/sarjrota-ankara.git
cd sarjrota-ankara
```

### Windows

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\baslat.ps1
```

### Manuel kurulum

Python sanal ortamını oluşturup etkinleştirdikten sonra bu komutları proje kökünde çalıştır.

```bash
python -m pip install -r requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

[Uygulamayı aç](http://127.0.0.1:8000) veya [API dokümantasyonuna](http://127.0.0.1:8000/docs) git. Hazır Ankara verisi ve deney sonuçları API anahtarı olmadan kullanılabilir. Harita zemini ve haritadan seçilen yeni noktaların yol bağlantıları internet bağlantısıyla yüklenir.

Geliştirme sırasında FastAPI’yi açık tutup başka bir terminalde `npm --prefix frontend run dev` ile React arayüzünü çalıştırabilirsin.

## Algoritmalar

| İşlem | Yöntem | Sonuç |
| --- | --- | --- |
| En kısa yol | Dijkstra ve A* | Aynı yönlü yol grafında mesafe, çalışma süresi ve incelenen düğüm sayısı |
| Erişilebilir istasyonlar | Merge Sort ve Binary Search | Başlangıç enerjisiyle ulaşılabilen istasyonlar, yol mesafesine göre sıralanır |
| Şarj durakları | Açgözlü yöntem | Varışa doğru ilerleyen hızlı bir durak planı |
| Şarj süresi optimizasyonu | Dinamik programlama | Konum ve ayrık batarya seviyesi durumlarıyla toplam şarj süresini en aza indiren plan |

Yol grafının kenarları OSRM sürüş mesafesini ve süresini taşır. Planlayıcı araç tüketimini sabit kabul eder, şarj gücünü araç ve istasyon sınırlarına göre belirler. Açgözlü yöntem ve dinamik programlama, varışta kullanıcı tarafından seçilen minimum batarya seviyesini korur. Varsayılan hedef %5’tir. Dinamik programlama sonucu seçilen graf ve batarya adımı için optimaldir. Canlı soket doluluğu, şarj eğrisi ve değişken sürüş koşulları modelin kapsamı dışındadır.

## Ankara verisi ve canlı katalog

| Veri | Kapsam |
| --- | --- |
| [Paketlenen yol grafı](data/ankara.json) | 24 konum, 70 ara şarj istasyonu ve 934 yönlü yol bağlantısı |
| [Paketlenen istasyon kataloğu](data/ankara-catalog.json) | Ankara ili sınırında 119 açık lisanslı Open Charge Map kaydı |
| [Ankara il sınırı](data/ankara-boundary.json) | İstasyonları il sınırına göre filtrelemek için OpenStreetMap geometrisi |

Rota hesabı, ara şarj duraklarını hazır yol grafındaki istasyonlardan seçer. Katalogdaki halka açık, çalışır ve güç bilgisi bulunan diğer istasyonlar da başlangıç veya varış olarak kullanılabilir. Bu konumlar OSRM ile yol grafına bağlanır.

Canlı veri için uygulamayı Windows’ta `-Canli` ile başlat ve anahtarı terminaldeki gizli girişe yaz.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\baslat.ps1 -Canli
```

Manuel başlatmada `OCM_API_KEY` ortam değişkenini kullanabilirsin. **İstasyonları güncelle** düğmesi API’den yeni kayıtları çeker. Servis yanıt vermezse son kullanılabilir veriyle rota planlanabilir.

Paketlenen kataloğu yenilemek için `python -m scripts.prepare_data --catalog-only` çalıştır. Tam yol grafını da yenilemek için `--catalog-only` seçeneğini kaldır. API anahtarı yerine Open Charge Map dışa aktarımındaki `data/TR` dizinini `--export` ile kullanabilirsin.

## Testler ve deneyler

Deneyler 100, 1.000, 5.000, 10.000 ve 50.000 düğümlü sentetik graflarda %5, %12 ve %30 başlangıç şarjıyla çalıştırılır. %5 minimum varış hedefi, deneylerde %2’lik batarya adımı nedeniyle yukarı yuvarlanarak %6 uygulanır. `--arrival-reserve` ile başka bir hedef seçilebilir. Tohum `317` kullanılır. Çalışma süresi üç tekrarın medyanıdır. Python tepe bellek tahsisi, süre ölçümlerinden ayrı bir çalıştırmada `tracemalloc` ile ölçülür.

```bash
python -m unittest discover -s tests -v
python -m backend.benchmark --sizes 100 1000 --levels 5 12 --repeat 3
python -m backend.benchmark --save
```

Ham ölçümler [benchmark.json](data/benchmark.json) dosyasında. Küçük bir test girdisi [synthetic-100.json](data/synthetic-100.json) dosyasında. `python -m backend.benchmark --graph 100 --save` ile bu örneği tekrar üretebilirsin.

## Proje yapısı

| Dizin | İçerik |
| --- | --- |
| [backend/](backend) | FastAPI uçları, yol grafı, planlama algoritmaları ve deneyler |
| [frontend/](frontend) | React arayüzü, Leaflet haritası ve karşılaştırma grafikleri |
| [data/](data) | Ankara grafı, istasyon kataloğu ve deney verileri |
| [tests/](tests) | Algoritma ve canlı veri akışı testleri |
| [scripts/](scripts) | Veri hazırlama ve rapor üretimi |

## Veri kaynakları ve atıflar

- Şarj istasyonu kayıtları Open Charge Map’ten gelir. Veri sağlayıcısı ve lisans bilgisi her istasyon kaydında ve harita penceresinde bulunur. [Open Charge Map belgeleri](https://www.openchargemap.org/develop/api) · [Açık veri dışa aktarımı](https://github.com/openchargemap/ocm-export)
- Sürüş mesafeleri, süreleri ve rota çizgileri OSRM üzerinden OpenStreetMap yol ağına dayanır. Ankara il sınırı ve harita katmanı için OpenStreetMap katkıda bulunanlarına atıf yapılır. [OSRM](https://project-osrm.org/) · [OpenStreetMap lisansı](https://www.openstreetmap.org/copyright)

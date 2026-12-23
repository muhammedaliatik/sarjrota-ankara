"""Generate the coursework report from the bundled data and measured results."""
import json
from pathlib import Path

from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from backend.algorithms import DEFAULT_ARRIVAL_RESERVE, Vehicle, a_star, dijkstra, dynamic_programming, greedy
from backend.sources import DATA, load_ankara


INK = colors.HexColor('#182B23')
GREEN = colors.HexColor('#23684D')
MUTED = colors.HexColor('#4D635A')
PALE = colors.HexColor('#EAF4EC')
GRAY_GREEN = colors.HexColor('#88ADA4')
RULE = colors.HexColor('#DCE8DF')
WIDTH = 174 * mm
styles = {}


def prepare_fonts():
    font_sets = [
        (Path('C:/Windows/Fonts/segoeui.ttf'), Path('C:/Windows/Fonts/segoeuib.ttf')),
        (Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'), Path('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf')),
    ]
    regular, bold = next(pair for pair in font_sets if all(path.is_file() for path in pair))
    pdfmetrics.registerFont(TTFont('Body', str(regular)))
    pdfmetrics.registerFont(TTFont('Bold', str(bold)))
    pdfmetrics.registerFontFamily('Body', normal='Body', bold='Bold')
    styles.update({
        'eyebrow': ParagraphStyle('Eyebrow', fontName='Bold', fontSize=9, leading=12, textColor=GREEN, spaceAfter=8),
        'title': ParagraphStyle('Title', fontName='Bold', fontSize=30, leading=33, textColor=INK, spaceAfter=9),
        'intro': ParagraphStyle('Intro', fontName='Body', fontSize=12, leading=17, textColor=MUTED, spaceAfter=15),
        'h2': ParagraphStyle('H2', fontName='Bold', fontSize=14, leading=18, textColor=GREEN, spaceBefore=10, spaceAfter=5),
        'body': ParagraphStyle('Body', fontName='Body', fontSize=10, leading=14.5, textColor=INK, spaceAfter=7),
        'table': ParagraphStyle('Table', fontName='Body', fontSize=8.4, leading=11, textColor=INK),
        'table_header': ParagraphStyle('TableHeader', fontName='Bold', fontSize=8.4, leading=11, textColor=GREEN),
        'small': ParagraphStyle('Small', fontName='Body', fontSize=8.4, leading=12, textColor=MUTED, spaceAfter=6),
        'formula': ParagraphStyle('Formula', fontName='Bold', fontSize=10, leading=16, textColor=GREEN, alignment=TA_CENTER, spaceAfter=9),
    })


def paragraph(text, style='body'):
    return Paragraph(text, styles[style])


def title(section, heading, subheading):
    return [paragraph(section, 'eyebrow'), paragraph(heading, 'title'), paragraph(subheading, 'intro')]


def table(cells, widths):
    rows = [[paragraph(str(value), 'table_header' if row == 0 else 'table') for value in values]
            for row, values in enumerate(cells)]
    result = Table(rows, colWidths=[WIDTH * ratio for ratio in widths], repeatRows=1)
    result.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'), ('BACKGROUND', (0, 0), (-1, 0), PALE),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F6F9F6')]),
        ('LINEBELOW', (0, 0), (-1, 0), 0.7, RULE), ('LINEBELOW', (0, -1), (-1, -1), 0.65, RULE),
        ('LEFTPADDING', (0, 0), (-1, -1), 7), ('RIGHTPADDING', (0, 0), (-1, -1), 7),
        ('TOPPADDING', (0, 0), (-1, -1), 6), ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
    ]))
    return result


def tr(value, places=2):
    if value is None:
        return '—'
    return f'{value:,.{places}f}'.rstrip('0').rstrip('.').translate(str.maketrans(',.', '.,')) if places else f'{value:,}'.replace(',', '.')


def chart(rows, attribute, heading, unit):
    canvas = Drawing(WIDTH, 99)
    canvas.add(String(0, 87, heading, fontName='Bold', fontSize=11, fillColor=GREEN))
    maximum = max((r[method][attribute] or 0 for r in rows for method in ('greedy', 'dp')), default=1) or 1
    for index, row in enumerate(rows):
        y = 68 - 15 * index
        canvas.add(String(0, y - 2, tr(row['nodes'], 0), fontName='Body', fontSize=8, fillColor=INK))
        for offset, method, fill in ((3, 'greedy', GRAY_GREEN), (-4, 'dp', GREEN)):
            value = row[method][attribute]
            width = 355 * value / maximum if value else 0
            canvas.add(Rect(54, y + offset, 355, 4, fillColor=PALE, strokeColor=None))
            if width:
                canvas.add(Rect(54, y + offset, max(1, width), 4, fillColor=fill, strokeColor=None))
            canvas.add(String(418, y + offset - 1, f'{tr(value)} {unit}' if value is not None else 'Ulaşılamadı',
                              fontName='Body', fontSize=7, fillColor=INK))
    return canvas


def footer(canvas, doc):
    canvas.setStrokeColor(RULE)
    canvas.line(doc.leftMargin, 16 * mm, A4[0] - doc.rightMargin, 16 * mm)
    canvas.setFont('Body', 8)
    canvas.setFillColor(MUTED)
    canvas.drawString(doc.leftMargin, 10.5 * mm, 'BMT317 · Algoritmalar dönem projesi · ŞarjRota')
    canvas.drawRightString(A4[0] - doc.rightMargin, 10.5 * mm, str(doc.page))


def make_story(report):
    graph, source = load_ankara()
    station_count = sum(point.power_kw > 0 for point in graph.points)
    start, goal = (next(index for index, point in enumerate(graph.points) if point.id == id_)
                   for id_ in ('eryaman', 'esenboga'))
    vehicle = Vehicle(minimum_arrival_percent=DEFAULT_ARRIVAL_RESERVE)
    rows = [row for row in report['rows'] if row['initial_percent'] == 5]
    base_sample = []
    for label, algorithm in [('Açgözlü', greedy), ('Dinamik Programlama', dynamic_programming)]:
        solution = algorithm(graph, start, goal, vehicle)
        if solution.possible:
            base_sample.append([label, f'{tr(sum(a.edge.km for a in solution.actions if a.edge))} km',
                                f'{tr(solution.charge_minutes)} dk', f'%{solution.actions[-1].battery_after}'])
        else:
            base_sample.append([label, 'Plan bulunamadı', '—', '—'])
    road_a, road_d = a_star(graph, start, goal), dijkstra(graph, start, goal)
    story = title('PROJE RAPORU · GAZİ ÜNİVERSİTESİ', 'ŞarjRota', 'Ankara’da kısıtlı bataryayla elektrikli araç şarj planlama')
    story += [paragraph('Problem ve amaç', 'h2'),
              paragraph('Araç, başlangıç şarjıyla varışa erişemediğinde hangi istasyonlarda ne kadar şarj alacağı yolculuğun şarj süresini değiştirir. Proje, batarya aralığını koruyarak varışa ulaşan rotalar üretir. Temel hedef toplam şarj süresini en aza indirmektir. Eşit maliyetli DP çözümlerinde sürüş mesafesi ikinci ölçüttür.'),
              paragraph('Ankara veri seti', 'h2'),
              paragraph(f'{len(graph.points)} düğümlü graf {len(graph.points) - station_count} referans konumu ve {station_count} Open Charge Map istasyonu içerir. Açık lisanslı kamuya erişilebilir ve güç bilgisi olan uygun istasyonlardan coğrafi kapsama göre örnek alınmıştır. OSRM tablo servisi, OpenStreetMap ağındaki önerilen sürüş yollarının mesafesini ve süresini verir. Her düğümün yakın bağlantıları ve mevcut ters bağlantıları kullanılarak {sum(map(len, graph.edges))} yönlü kenar oluşturulmuştur.'),
              paragraph(f"Veri anlık görüntüsü {source['date']}. Dışa aktarım sürümü <b>{source['revision']}</b>. Depoda veri sağlayıcı atfı, lisans ve OCM kimliği kayıt düzeyinde saklanır.", 'small'),
              paragraph('Uygulama akışı', 'h2'),
              paragraph('React arayüzü konum, başlangıç şarjı, batarya, tüketim ve araç şarj gücünü FastAPI’ye gönderir. Python katmanı yol ve şarj algoritmalarını aynı graf üzerinde çalıştırır. Arayüz rotayı, şarj adımlarını ve varış yüzdesini gösterir. Performans ekranı önceden ölçülen deneyleri yükler ve CSV dışa aktarır.'),
              paragraph('Ankara örneği', 'h2'),
              paragraph(f'Eryaman 5. Etap → Esenboğa Havalimanı. Başlangıç %8, minimum varış %{vehicle.minimum_arrival_percent}, batarya 60 kWh, tüketim 20 kWh/100 km, araç şarj üst sınırı 120 kW.'),
              table([['Şarj yöntemi', 'Yol', 'Şarj süresi', 'Varış bataryası'], *base_sample], [.40, .20, .20, .20]),
              Spacer(1, 6), paragraph(f'Batarya kısıtsız yol mesafesi {tr(road_d.km)} km. Dijkstra {road_d.expanded}, A* {road_a.expanded} düğüm inceledi.', 'small'),
              PageBreak()]
    story += title('TASARIM', 'Algoritmalar ve doğruluk', 'Altı algoritma, aynı Ankara yol grafında farklı görevler üstlenir.')
    story += [paragraph('Dijkstra ve A*', 'h2'),
              paragraph('Dijkstra, pozitif yol mesafeleriyle öncelik kuyruğundan en düşük birikimli mesafeyi genişletir. A* önceliğe ölçekli kuş uçuşu mesafesini ekler. Ölçek, graf kenarlarındaki yol/kuş uçuşu oranlarının minimumu ve 1’in en küçüğüdür. Üçgen eşitsizliğiyle elde edilen tahmin tutarlıdır. İki yöntem bu graf için aynı en kısa mesafeyi bulur.'),
              paragraph('Merge Sort ve Binary Search', 'h2'),
              paragraph('Erişim hesabı, başlangıçtan her istasyona gereken en düşük ayrık enerji etiketini bulur. Merge Sort etiketleri gereken enerjiye göre birleştirerek sıralar. Binary Search batarya eşiğini aşan ilk sırayı bularak erişilebilir ön eki döndürür. Arayüz bu ön eki yol mesafesine göre sunar. Açgözlü adımda ayrıca komşu kenarlar üzerinde aynı sıralama ve eşik araması kullanılır.'),
              paragraph('Açgözlü durak seçimi', 'h2'),
              paragraph('Ters graf üzerinde varışa kalan en kısa mesafeler hesaplanır. Batarya kapasitesiyle erişilebilen komşular arasından hedefe en çok yaklaştıran seçilir. Enerji yetersizse mevcut istasyonda, sonraki kenar, kalan yolun tahminî tüketimi ve varış rezervi için şarj alınır. Varışa giren kenar için rezervin korunması zorunludur. Gelecekteki şarj gücü ve alternatif duraklar birlikte optimize edilmediği için yöntem daha pahalı bir plan üretebilir veya çıkmaza girebilir.'),
              paragraph('Dinamik Programlama', 'h2'),
              paragraph('C(v,b), v düğümüne b batarya dilimiyle ulaşmak için gereken en düşük toplam şarj süresidir. Başlangıç durumunun maliyeti sıfırdır. İstasyonda bir dilim şarj eklenebilir. Yol kenarı enerjisi yeterliyse hedef düğüme geçilir. Yolun şarj maliyeti sıfırdır.'),
              paragraph('C(v,b+1) ← min(C(v,b+1), C(v,b) + 60·ΔE / min(Paraç,Pistasyon))<br/>C(w,b−q) ← min(C(w,b−q), C(v,b))', 'formula'),
              paragraph('Burada ΔE bir dilimin kWh karşılığı, q ise yukarı yuvarlanmış kenar tüketimidir. Başlangıç enerjisi aşağı, varış rezervi yukarı yuvarlanır. Varışa geçiş için b−q en az rezerv kadar olmalıdır. Öncelik kuyruğu durumları artan maliyetle işler. İlk kesinleşen geçerli varış en düşük şarj süresini verir. Önceki durumlar izlenerek duraklar ve alınan enerji çıkarılır.'),
              paragraph('Model sabit tüketim ve sabit şarj gücü kullanır. Batarya adımı arayüzde %1, ölçek deneylerinde %2’dir. Eğim, trafik, şarj eğrisi, soket uyumu ve doluluk hesaba katılmaz.', 'small'), PageBreak()]
    story += title('DEĞERLENDİRME', 'Karmaşıklık ve deney', 'Zaman ve bellek ölçümleri algoritmaların kendi çalışmasını kapsar.')
    story += [paragraph('V düğüm, E yönlü kenar, B batarya düzeyi, k sıralanan aday ve L açgözlü adım sayısıdır. Kuyruk için standart Python heapq kullanılır. Yığın, güncellenen etiketlerin eski girişlerini genişletme sırasında ayıklar.', 'small'),
              table([['Algoritma', 'Zaman', 'Ek bellek'],
                     ['Dijkstra / A*', 'O((V + E) log(V + E))', 'O(V + E)'],
                     ['Merge Sort / Binary Search', 'O(k log k) / O(log k)', 'O(k) / O(1)'],
                     ['Açgözlü, azami çıkış derecesi d', 'O((V + E) log(V + E) + L·d log d)', 'O(V + E + d)'],
                     ['DP, ayrık durum uzayı', 'O(B(V + E) log(B(V + E)))', 'O(B(V + E))']], [.36, .40, .24]),
              paragraph('Deney koşulları', 'h2'),
              paragraph(f"Tohum {report['seed']}. Boyutlar 100, 1.000, 5.000, 10.000 ve 50.000. Başlangıç şarjları %5, %12 ve %30. Varış hedefi %{report['minimum_arrival_percent']}, %2 batarya adımında uygulanan eşik %{report['effective_arrival_percent']}. 12 ara katmanlı yönlü graf kullanılır. Süre {report['repetitions']} tekrarın medyanıdır. Bellek ayrı bir tekrarda tracemalloc ile ölçülür. Graf üretimi ve arayüz ölçüm dışındadır. Ortam {report['system']}, Python {report['python']}, tarih {report['date']}."),
              paragraph('%5 örneğinde çözüm kalitesi', 'h2'),
              table([['Düğüm', 'Açgözlü (dk)', 'DP (dk)', 'Fark (dk)', 'Fark (%)'],
                     *[[tr(row['nodes'], 0), tr(row['greedy']['charge_minutes']), tr(row['dp']['charge_minutes']),
                        tr(row['gap_minutes']), tr(row['gap_percent'])] for row in rows]], [.2] * 5),
              Spacer(1, 6), paragraph('Fark (dk) açgözlü maliyet eksi DP maliyetidir. Yüzde fark bu farkın DP maliyetine oranıdır. Bir yöntem plan üretemezse veya DP maliyeti sıfırsa uygun fark sütunu boş bırakılır.', 'small'),
              paragraph('Doğrulama', 'h2'),
              paragraph('Yönlü kenarlar, erişilemeyen hedef, eşik değerine eşit batarya, aktarmalı istasyon erişimi ve hızlı istasyondan şarj almanın avantajı küçük örneklerle kontrol edilir. Ankara örneğindeki en kısa yol mesafeleri ve tüm sentetik ölçümlerde Dijkstra/A* mesafe eşitliği karşılaştırılır.'), PageBreak()]
    matching = sum(abs(p['dijkstra']['km'] - p['astar']['km']) < 1e-8 for p in report['paths'])
    faster_dijkstra = sum(p['dijkstra']['time_ms'] < p['astar']['time_ms'] for p in report['paths'])
    misses = sum(r['greedy']['charge_minutes'] is None and r['dp']['charge_minutes'] is not None for r in report['rows'])
    largest = max(rows, key=lambda row: row['nodes'])
    story += title('SONUÇLAR', 'Performans grafikleri', '%5 başlangıç şarjı olan sentetik senaryolar')
    story += [paragraph('<font color="#557E73">■</font> Açgözlü &nbsp;&nbsp;&nbsp; <font color="#23684D">■</font> Dinamik Programlama', 'small'),
              chart(rows, 'time_ms', 'Çalışma süresi medyanı', 'ms'), chart(rows, 'peak_kib', 'Python tepe bellek tahsisi', 'KiB'),
              chart(rows, 'charge_minutes', 'Toplam şarj süresi', 'dk'), paragraph('Sonuçların yorumu', 'h2'),
              paragraph(f'Dijkstra ve A* {matching}/{len(report["paths"])} sentetik boyutta aynı mesafeyi buldu. A* daha az düğüm genişletti. Ölçek ve sezgisel değer hesabı da ölçüldüğünde Dijkstra {faster_dijkstra}/{len(report["paths"])} boyutta daha kısa sürede tamamlandı. Açgözlü yöntem, DP’nin rotaya ulaşabildiği {misses} deneyde plan üretemedi.'),
              paragraph(f"{tr(largest['nodes'], 0)} düğüm ve %5 başlangıç şarjında açgözlü çalışma süresi {tr(largest['greedy']['time_ms'])} ms, DP çalışma süresi {tr(largest['dp']['time_ms'])} ms oldu. Planın şarj süresi açgözlü yöntemde {tr(largest['greedy']['charge_minutes'])} dk, DP’de {tr(largest['dp']['charge_minutes'])} dk. Bu karşılaştırma örneklenen graf ve ayrık batarya modeline aittir."),
              paragraph('Yeniden üretim ve kaynaklar', 'h2'),
              paragraph('Ölçümler <b>python -m backend.benchmark --save</b>, doğrulama <b>python -m unittest discover -s tests -v</b> ile tekrarlanabilir. Ham ölçümler data/benchmark.json, Ankara grafı data/ankara.json dosyasındadır.', 'small'),
              paragraph('<link href="https://github.com/openchargemap/ocm-export" color="#23684D">Open Charge Map açık veri dışa aktarımı</link> · <link href="https://project-osrm.org/docs/v26.6.1/http" color="#23684D">OSRM HTTP belgeleri</link> · <link href="https://www.openstreetmap.org/copyright" color="#23684D">OpenStreetMap lisansı</link>', 'small')]
    return story


def main():
    prepare_fonts()
    report = json.loads((DATA / 'benchmark.json').read_text(encoding='utf-8'))
    output = DATA.parent / 'output' / 'pdf' / 'SarjRota-BMT317-Rapor.pdf'
    output.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(output), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=17 * mm, bottomMargin=23 * mm, title='ŞarjRota · BMT317 Algoritmalar Dönem Projesi')
    doc.build(make_story(report), onFirstPage=footer, onLaterPages=footer)
    print(output)


if __name__ == '__main__':
    main()

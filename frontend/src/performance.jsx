import { useEffect, useState } from 'react';
import { BarChart3, Clock3, Download, MemoryStick, Target } from 'lucide-react';

const format = (value, digits = 2) => value == null ? '—' : new Intl.NumberFormat('tr-TR', { maximumFractionDigits: digits }).format(value);
const legends = ['Açgözlü', 'Dinamik Programlama'];

function Chart({ title, icon: Icon, unit, rows, getValues }) {
  const series = rows.map(row => ({ size: row.nodes, values: getValues(row) }));
  const maximum = Math.max(0, ...series.flatMap(row => row.values.filter(value => value != null)));
  return <section className="card chart-card"><div className="chart-heading"><span className="square-icon"><Icon size={18} /></span><h2>{title}</h2><span>{unit}</span></div>
    {series.map(({ size, values }) => <div className="chart-group" key={size}><strong>{format(size)}</strong><div>
      {values.map((value, index) => <div className="bar-row" key={index} title={`${legends[index]} · ${format(value)} ${unit}`}>
        <div className="bar-track"><i className={index === 0 ? 'bar greedy' : 'bar dp'} style={{ width: `${value && maximum ? Math.max(1, 100 * value / maximum) : 0}%` }} /></div>
        <span>{format(value)}</span>
      </div>)}
    </div></div>)}
  </section>;
}

function exportCsv(report) {
  const columns = ['düğüm', 'başlangıç_yüzde', 'hedef_varış_yüzde', 'uygulanan_varış_yüzde', 'greedy_ms', 'dp_ms', 'greedy_kib', 'dp_kib', 'greedy_şarj_dk', 'dp_şarj_dk', 'fark_dk', 'fark_yüzde'];
  const data = report.rows.map(row => [row.nodes, row.initial_percent, report.minimum_arrival_percent ?? 0,
    report.effective_arrival_percent ?? 0, row.greedy.time_ms, row.dp.time_ms,
    row.greedy.peak_kib, row.dp.peak_kib, row.greedy.charge_minutes, row.dp.charge_minutes, row.gap_minutes, row.gap_percent]);
  const url = URL.createObjectURL(new Blob(['\ufeff' + [columns, ...data].map(line => line.join(';')).join('\r\n')], { type: 'text/csv;charset=utf-8' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = 'sarjrota-deney-sonuclari.csv';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export default function Analysis() {
  const [report, setReport] = useState(null);
  const [level, setLevel] = useState(5);
  const [error, setError] = useState('');
  useEffect(() => {
    const abort = new AbortController();
    fetch('/api/benchmark', { signal: abort.signal }).then(response => {
      if (!response.ok) throw Error('Ölçüm verisi okunamadı.');
      return response.json();
    }).then(setReport).catch(problem => { if (problem.name !== 'AbortError') setError(problem.message); });
    return () => abort.abort();
  }, []);
  const rows = report?.rows.filter(row => row.initial_percent === level) ?? [];
  return <>
    <div className="page-heading"><div><h1>Performans analizi</h1><p>Sentetik yol ağlarında algoritmaların süre, bellek ve çözüm kalitesi.</p></div>
      <button className="secondary-button" type="button" disabled={!report} onClick={() => exportCsv(report)}><Download size={16} /> CSV indir</button></div>
    {error && <p className="form-error" role="alert">{error}</p>}
    {!report && !error && <p role="status">Ölçümler yükleniyor…</p>}
    {report && <>
      <div className="analysis-filters card"><div className="card-heading"><div className="square-icon"><BarChart3 size={19} /></div><div><h2>Şarj planı deneyi</h2><p>100–50.000 düğüm · {report.repetitions} tekrar · %2 batarya adımı</p><p>Varış hedefi %{report.minimum_arrival_percent ?? 0} · Uygulanan eşik %{report.effective_arrival_percent ?? 0}</p></div></div>
        <div className="analysis-switch"><span>Başlangıç şarjı</span><div className="segmented">{[5, 12, 30].map(choice => <button type="button" key={choice} aria-pressed={level === choice} onClick={() => setLevel(choice)}>%{choice}</button>)}</div></div></div>
      <div className="chart-legend"><span><i className="color-greedy" />Açgözlü</span><span><i className="color-dp" />Dinamik Programlama</span></div>
      <div className="charts">
        <Chart title="Çalışma süresi" icon={Clock3} unit="ms" rows={rows} getValues={row => [row.greedy.time_ms, row.dp.time_ms]} />
        <Chart title="Tepe bellek" icon={MemoryStick} unit="KiB" rows={rows} getValues={row => [row.greedy.peak_kib, row.dp.peak_kib]} />
        <Chart title="Toplam şarj süresi" icon={Target} unit="dk" rows={rows} getValues={row => [row.greedy.charge_minutes, row.dp.charge_minutes]} />
      </div>
      <section className="card details-card analysis-table"><h2>Optimal çözüme uzaklık</h2><p className="muted">Dinamik Programlama, seçilen batarya çözünürlüğündeki referans maliyeti verir.</p>
        <div className="table-scroll"><table><thead><tr><th>Düğüm</th><th>Açgözlü şarj</th><th>DP şarj</th><th>Fark</th><th>Fark (%)</th></tr></thead><tbody>
          {rows.map(row => <tr key={row.nodes}><th>{format(row.nodes)}</th><td>{row.greedy.charge_minutes == null ? 'Plan bulunamadı' : `${format(row.greedy.charge_minutes)} dk`}</td><td>{row.dp.charge_minutes == null ? 'Plan bulunamadı' : `${format(row.dp.charge_minutes)} dk`}</td><td>{row.gap_minutes == null ? '—' : `${format(row.gap_minutes)} dk`}</td><td>{row.gap_percent == null ? '—' : `%${format(row.gap_percent)}`}</td></tr>)}
        </tbody></table></div>
      </section>
      <section className="card details-card analysis-table"><h2>Dijkstra ve A*</h2><p className="muted">Aynı 100–50.000 düğümlü graflarda bataryadan bağımsız en kısa yol.</p>
        <div className="table-scroll"><table><thead><tr><th>Düğüm</th><th>Mesafe (km)</th><th>Dijkstra (ms)</th><th>A* (ms)</th><th>Dijkstra (düğüm)</th><th>A* (düğüm)</th></tr></thead><tbody>
          {report.paths.map(row => <tr key={row.nodes}><th>{format(row.nodes)}</th><td>{format(row.dijkstra.km)}</td><td>{format(row.dijkstra.time_ms, 4)}</td><td>{format(row.astar.time_ms, 4)}</td><td>{format(row.dijkstra.expanded)}</td><td>{format(row.astar.expanded)}</td></tr>)}
        </tbody></table></div>
      </section>
      <p className="analysis-meta">Ortam {report.system} · Python {report.python} · Tohum {report.seed} · Süre medyanı ve ayrı çalıştırmada Python tepe tahsisi · {report.date}</p>
    </>}
  </>;
}

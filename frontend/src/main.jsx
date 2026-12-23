import React, { useEffect, useMemo, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { ArrowDownUp, ArrowRight, ArrowUpRight, BarChart3, BatteryCharging, BookOpen, ChevronDown,
  Clock3, Compass, Gauge, LoaderCircle, Navigation, PlugZap, RefreshCw, Route, ShieldCheck, Zap } from 'lucide-react';
import RouteMap from './map.jsx';
import PlaceDialog, { customPoint, PlaceField } from './places.jsx';
import Analysis from './performance.jsx';
import Itinerary, { formatDuration } from './itinerary.jsx';
import { EvHero } from './ev-dashboard.jsx';
import StationExplorer from './stations.jsx';
import openingCar from './assets/opening-electric-car.webp';
import './styles.css';

const initial = { start: 'eryaman', end: 'esenboga', initial_percent: 8, capacity: 60, consumption: 20, max_kw: 120, minimum_arrival_percent: 5 };
const empty = [];
const algorithmNames = { dp: 'Dinamik Programlama', greedy: 'Açgözlü' };
const sourceLabels = { live: 'Canlı Open Charge Map', cached: 'Son API verisi', bundled: 'Yerel veri' };
const dateTime = new Intl.DateTimeFormat('tr-TR', { dateStyle: 'short', timeStyle: 'short', timeZone: 'Europe/Istanbul' });
export const fmt = (number, digits = 1) => new Intl.NumberFormat('tr-TR', { maximumFractionDigits: digits }).format(number);

async function api(url, options) {
  const response = await fetch(url, options);
  if (!response.ok) {
    const problem = await response.json().catch(() => ({}));
    const error = Error(typeof problem.detail === 'string' ? problem.detail : 'İşlem tamamlanamadı. Tekrar deneyin.');
    error.status = response.status;
    throw error;
  }
  return response.json();
}

const pages = [ ['plan', 'Rota planı', Route], ['stations', 'Şarj istasyonları', PlugZap], ['performance', 'Performans analizi', BarChart3], ['about', 'Proje hakkında', BookOpen] ];

function OpeningDrive() {
  const [phase, setPhase] = useState(() => matchMedia('(prefers-reduced-motion: reduce)').matches ? 'done' : 'loading');

  if (phase === 'done') return null;

  return <div className="opening-drive" aria-hidden="true">
    <div className={`opening-drive-car${phase === 'driving' ? ' is-driving' : ''}`} onAnimationEnd={() => setPhase('done')}>
      <img src={openingCar} width={480} height={240} alt="" draggable={false}
        onLoad={() => setPhase('driving')} onError={() => setPhase('done')} />
    </div>
  </div>;
}

function App() {
  const [page, setPage] = useState(() => pages.some(([id]) => id === location.hash.slice(1)) ? location.hash.slice(1) : 'plan');
  const [network, setNetwork] = useState(null);
  const [form, setForm] = useState(initial);
  const [last, setLast] = useState(initial);
  const [result, setResult] = useState(null);
  const [algorithm, setAlgorithm] = useState('dp');
  const [geometry, setGeometry] = useState(null);
  const [busy, setBusy] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [refreshMessage, setRefreshMessage] = useState('');
  const [error, setError] = useState('');
  const [advanced, setAdvanced] = useState(false);
  const [placeTarget, setPlaceTarget] = useState(null);
  const [mapTarget, setMapTarget] = useState(null);
  const [mapHint, setMapHint] = useState('');
  const mapSection = useRef(null);
  const calculateButton = useRef(null);
  const basePoints = network?.points ?? empty;
  const coreCount = basePoints.filter(point => point.power_kw).length;
  const stations = useMemo(() => network?.catalog ?? basePoints.filter(point => point.power_kw).map(point => ({
    ...point, public: true, operational: true, in_graph: true, routable: true,
  })), [network?.catalog, basePoints]);
  const mappedPoints = useMemo(() => {
    const byId = new Map(stations.map(station => [station.id, station]));
    for (const point of basePoints) byId.set(point.id, { ...byId.get(point.id), ...point });
    return [...byId.values()];
  }, [stations, basePoints]);
  const placeOptions = useMemo(() => mappedPoints.filter(point => !point.id.startsWith('ocm-') || point.routable || point.in_graph), [mappedPoints]);
  const points = useMemo(() => {
    const ids = new Set([form.start, form.end, last.start, last.end]);
    return [...mappedPoints, ...[...ids].map(customPoint).filter(Boolean)];
  }, [mappedPoints, form.start, form.end, last.start, last.end]);
  const current = result?.plans[algorithm];
  const path = useMemo(() => current?.visits?.map(visit => visit.id) ?? empty, [current]);
  const pathKey = path.join(',');
  const pending = JSON.stringify(form) !== JSON.stringify(last);
  const mapPending = form.start !== last.start || form.end !== last.end;

  function navigate(id) {
    if (id !== page) { location.hash = id; setPage(id); window.scrollTo(0, 0); }
  }

  function adoptNetwork(data, values) {
    const ids = new Set([...data.points, ...(data.catalog ?? empty).filter(point => point.routable)].map(point => point.id));
    const start = ids.has(values.start) || customPoint(values.start) ? values.start : data.defaults.start;
    let end = ids.has(values.end) || customPoint(values.end) ? values.end : data.defaults.end;
    if (start === end) end = data.defaults.end === start ? data.defaults.start : data.defaults.end;
    const next = { ...values, start, end };
    setNetwork(data);
    setForm(next);
    setLast(next);
    setResult(null);
    setGeometry(null);
    return next;
  }

  async function calculate(values, active = network, retry = true) {
    setError('');
    setBusy(true);
    try {
      const data = await api('/api/plan', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...values, network_version: active.version }) });
      setResult(data);
      setLast(values);
    } catch (problem) {
      if (problem.status === 409 && retry) {
        try {
          const latest = await api('/api/network');
          await calculate(adoptNetwork(latest, values), latest, false);
        } catch (reloadError) {
          setError(reloadError.message);
        }
      } else {
        setError(problem.message);
      }
    } finally {
      setBusy(false);
    }
  }

  async function refreshStations(active, values) {
    setRefreshing(true);
    setRefreshMessage('');
    try {
      const fresh = await api('/api/network/refresh', { method: 'POST' });
      if (fresh.live.message) setRefreshMessage(`${fresh.live.message} Son kullanılabilir veri gösteriliyor.`);
      else if (fresh.refresh_result === 'cooldown') setRefreshMessage('Tekrar güncellemek için bir dakika bekle.');
      else if (fresh.refresh_result === 'busy') setRefreshMessage('İstasyonlar başka bir sekmede güncelleniyor.');
      if (active.version !== fresh.version) await calculate(adoptNetwork(fresh, values), fresh);
      else setNetwork(fresh);
    } catch (problem) {
      setRefreshMessage(problem.message);
    } finally {
      setRefreshing(false);
    }
  }

  useEffect(() => {
    function onHash() {
      const id = location.hash.slice(1);
      setPage(pages.some(([key]) => key === id) ? id : 'plan');
    }
    window.addEventListener('hashchange', onHash);
    api('/api/network').then(async data => {
      const defaults = { ...initial, ...data.defaults };
      setNetwork(data);
      setForm(defaults);
      await calculate(defaults, data);
      if (data.live.refresh_needed) await refreshStations(data, defaults);
    }).catch(() => { setError('Uygulama servisine ulaşılamadı. Sayfayı yenileyerek tekrar deneyin.'); setBusy(false); });
    return () => window.removeEventListener('hashchange', onHash);
  }, []);

  useEffect(() => {
    if (path.length < 2 || path.length > 48) return;
    const controller = new AbortController();
    const version = network.version;
    api(`/api/geometry?${new URLSearchParams({ path: pathKey, version })}`, { signal: controller.signal })
      .then(data => setGeometry({ ...data, key: pathKey, version })).catch(() => {});
    return () => controller.abort();
  }, [pathKey, network?.version]);

  const change = (key, value) => setForm(old => ({ ...old, [key]: value }));
  const actualGeometry = !mapPending && geometry?.key === pathKey && geometry.version === network?.version ? geometry : null;
  const sourceLabel = sourceLabels[network?.live.mode];
  const fetchedAt = network?.source.fetched_at ? dateTime.format(new Date(network.source.fetched_at)) : '';
  const stationNotice = refreshMessage || (network?.live.message && `${network.live.message} Son kullanılabilir veri gösteriliyor.`);

  function startMapPick() {
    setMapHint('');
    setMapTarget(placeTarget);
    setPlaceTarget(null);
    requestAnimationFrame(() => mapSection.current?.scrollIntoView({ block: 'nearest',
      behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' }));
  }

  function cancelMapPick() {
    setMapTarget(null);
    setMapHint('');
  }

  function submitPlan(event) {
    event.preventDefault();
    cancelMapPick();
    calculate(form);
  }

  function pickMapPoint(lat, lon) {
    const [south, north, west, east] = network.bounds;
    if (lat < south || lat > north || lon < west || lon > east) {
      setMapHint('Ankara çalışma alanı içinde bir nokta seç.');
      return;
    }
    change(mapTarget, `pin:${lat.toFixed(6)}:${lon.toFixed(6)}`);
    cancelMapPick();
    requestAnimationFrame(() => calculateButton.current?.focus({ preventScroll: true }));
  }

  return <div className="shell">
    <OpeningDrive />
    <aside className="sidebar">
      <a className="brand" href="#plan" onClick={event => { event.preventDefault(); navigate('plan'); }}>
        <span className="brand-icon"><Zap size={23} fill="currentColor" /></span>
        <span><strong>ŞarjRota</strong><small>ANKARA</small></span>
      </a>
      <nav aria-label="Ana menü">
        {pages.map(([id, title, Icon]) => <button key={id} className={page === id ? 'active' : ''} onClick={() => navigate(id)} aria-current={page === id ? 'page' : undefined}><Icon size={19} /><span>{title}</span>{page === id && <i />}</button>)}
      </nav>
      <div className="sidebar-bottom">
        <div className="sidebar-source"><span className="source-icon"><PlugZap size={16} /></span><span><strong>Open Charge Map</strong><small>{network ? `${stations.length} kayıt · Ankara ili` : 'Ankara istasyon verisi'}</small></span></div>
        <div className="sidebar-course">BMT317 <span>Algoritmalar</span></div>
      </div>
    </aside>
    <div className="workspace">
      <header className="topbar"><div className="crumb"><Compass size={17} /> <span>ŞarjRota</span><span className="crumb-sep">/</span><strong>{pages.find(([id]) => id === page)[1]}</strong></div><a className="source-link" href="https://www.openchargemap.org/" target="_blank" rel="noreferrer">Open Charge Map <ArrowUpRight size={14} /></a></header>
      <main className="main">
        {page === 'plan' && <>
          <EvHero initialPercent={form.initial_percent} arrivalPercent={!pending && current?.possible ? current.arrival_percent : undefined}
            stationCount={stations.length} coreCount={coreCount} openStations={() => navigate('stations')} />
          <div className="planner-grid">
            <section className="card planner" aria-labelledby="planner-heading">
              <div className="card-heading"><div className="square-icon"><Navigation size={19} /></div><div><h2 id="planner-heading">Yolculuğu ayarla</h2><p>Konumları ve araç bilgilerini seç.</p></div></div>
              <form onSubmit={submitPlan}>
                <fieldset className="planner-form" disabled={refreshing}>
                <div className="locations">
                  <PlaceField label="Başlangıç" point={points.find(point => point.id === form.start)} disabled={!network} onClick={() => setPlaceTarget('start')} />
                  <button type="button" className="swap" aria-label="Başlangıç ve varışı değiştir" title="Konumları değiştir" onClick={() => setForm(old => ({ ...old, start: old.end, end: old.start }))}><ArrowDownUp size={15} /></button>
                  <PlaceField label="Varış" point={points.find(point => point.id === form.end)} disabled={!network} destination onClick={() => setPlaceTarget('end')} />
                </div>
                <div className="charge-control">
                  <label htmlFor="battery"><BatteryCharging size={17} /> Başlangıç şarjı</label><output htmlFor="battery">%{form.initial_percent}</output>
                  <input id="battery" type="range" min="0" max="100" style={{ '--percent': `${form.initial_percent}%` }} value={form.initial_percent} onChange={event => change('initial_percent', +event.target.value)} />
                  <div className="range-labels"><span>%0</span><span>%50</span><span>%100</span></div>
                </div>
                <div className="arrival-control">
                  <div><label htmlFor="arrival-reserve"><ShieldCheck size={17} /> Minimum varış şarjı</label>
                    <small id="arrival-reserve-help">Varışta bırakmak istediğin batarya yüzdesi.</small></div>
                  <span className="arrival-control-value"><span aria-hidden="true">%</span><input id="arrival-reserve" type="number" min="0" max="100" step="1" required
                    aria-describedby="arrival-reserve-help" value={form.minimum_arrival_percent} onChange={event => change('minimum_arrival_percent', event.target.value === '' ? '' : +event.target.value)} /></span>
                </div>
                <div className="vehicle-row">
                  <NumberField label="Batarya" unit="kWh" value={form.capacity} min={10} max={200} change={value => change('capacity', value)} />
                  <NumberField label="Tüketim" unit="kWh/100 km" value={form.consumption} min={8} max={50} change={value => change('consumption', value)} />
                </div>
                {advanced && <NumberField label="Azami şarj gücü" unit="kW" value={form.max_kw} min={3} max={350} change={value => change('max_kw', value)} />}
                <button className="text-button advanced" type="button" aria-expanded={advanced} onClick={() => setAdvanced(!advanced)}><ChevronDown size={14} /> {advanced ? 'Gelişmiş ayarları gizle' : 'Gelişmiş araç ayarları'}</button>
                <button ref={calculateButton} className="primary" disabled={busy || !network || form.start === form.end}>{busy ? <LoaderCircle className="spinner" size={17} /> : <Zap size={17} fill="currentColor" />}{busy ? 'Rota hesaplanıyor…' : 'Rotayı hesapla'}<ArrowRight size={17} className="button-arrow" /></button>
                {form.start === form.end && <p className="form-note">İki farklı konum seç.</p>}
                {error && <p className="form-error" role="alert">{error}</p>}
                {(pending || mapTarget) && !error && form.start !== form.end && <p className="form-note" role="status">{mapTarget ? 'Düğme formdaki mevcut konumlarla rota hesaplar.' : 'Güncel ayarları görmek için rotayı hesapla.'}</p>}
                </fieldset>
              </form>
            </section>
            <section className="card map-card" aria-labelledby="map-heading" ref={mapSection}>
              <div className="map-header"><div><h2 id="map-heading">Rota haritası</h2><p>{stations.length ? `${stations.length} istasyon kaydı${fetchedAt ? ` · ${fetchedAt}` : ''}` : 'Şarj ağı ve planlanan yolculuk'}</p></div>
                <div className="map-source-controls"><span className={`online-status ${network?.live.mode === 'live' ? '' : 'local-status'}`} aria-live="polite"><i />{sourceLabel || 'Yükleniyor'}</span>
                  {network?.live.configured && <button type="button" className="secondary-button refresh-stations" disabled={busy || refreshing || !!mapTarget} onClick={() => refreshStations(network, form)}><RefreshCw className={refreshing ? 'spinner' : undefined} size={14} />{refreshing ? 'Güncelleniyor…' : 'İstasyonları güncelle'}</button>}</div></div>
              {stationNotice && <p className="station-update" role="status">{stationNotice}</p>}
              <RouteMap points={points} path={mapPending ? empty : path} visits={mapPending ? empty : current?.visits ?? empty}
                start={form.start} end={form.end} geometry={actualGeometry} choosing={mapTarget} hint={mapHint}
                choose={pickMapPoint} cancelChoice={cancelMapPick} provinceBounds={network?.province_bounds} />
            </section>
          </div>
          <section className="results" aria-busy={busy}>
            <div className="section-heading"><div><h2>Rota özeti</h2><p>İki farklı şarj planını karşılaştır.</p></div><div className="segmented" aria-label="Şarj algoritması">{Object.entries(algorithmNames).map(([id, title]) => <button key={id} type="button" aria-pressed={algorithm === id} onClick={() => setAlgorithm(id)}>{title}</button>)}</div></div>
            {current?.possible && <div className="route-reveal" key={`${algorithm}-${current.time_ms}-${pathKey}`}>
              <div className="metrics">
                <Metric icon={Route} label="Toplam mesafe" value={fmt(current.km)} unit="km" />
                <Metric icon={Clock3} label="Tahmini şarj süresi" value={formatDuration(current.charge_minutes)} accent />
                <Metric icon={PlugZap} label="Şarj durağı" value={current.stops} unit="durak" />
                <Metric icon={BatteryCharging} label="Varış şarjı" value={`%${current.arrival_percent}`} note={`Hedef en az %${result.minimum_arrival_percent ?? last.minimum_arrival_percent}`} />
              </div>
              <Itinerary plan={current} points={points} formatNumber={fmt} />
            </div>}
            {current && !current.possible && <div className="card empty-state" role="status"><strong>Bu ayarlarla şarj planı bulunamadı.</strong><p>En az %{result.minimum_arrival_percent ?? last.minimum_arrival_percent} varış şarjı hedefleniyor. Başlangıç şarjını artırabilir, varış hedefini düşürebilir veya diğer algoritmayı seçebilirsin.</p></div>}
            {result && <Comparison result={result} points={points} />}
          </section>
          <PlaceDialog target={placeTarget} points={placeOptions} selected={placeTarget === 'start' ? form.start : form.end}
            close={() => setPlaceTarget(null)} select={id => { change(placeTarget, id); setPlaceTarget(null); }} pick={startMapPick} />
        </>}
        {page === 'stations' && <StationExplorer stations={stations} provinceBounds={network?.province_bounds}
          planTo={id => { change('end', id); navigate('plan'); }} />}
        {page === 'performance' && <Analysis />}
        {page === 'about' && <About network={network} />}
      </main>
    </div>
  </div>;
}

function NumberField({ label, unit, value, min, max, change }) {
  return <label className="number-field"><span>{label}</span><span><input type="number" min={min} max={max} step="0.1" required value={value} onChange={event => change(event.target.value === '' ? '' : +event.target.value)} /><small>{unit}</small></span></label>;
}

function Metric({ icon: Icon, label, value, unit, accent, note }) {
  return <div className={`card metric ${accent ? 'metric-accent' : ''}`}><span className="square-icon"><Icon size={18} /></span><div><span>{label}</span><strong>{value} <small>{unit}</small></strong>{note && <small className="metric-note">{note}</small>}</div></div>;
}

function Comparison({ result, points }) {
  return <div className="comparison-grid">
    <section className="card details-card"><h3>En kısa yol karşılaştırması</h3><p className="muted">Batarya koşulu olmadan, aynı yol grafında.</p><div className="table-scroll"><table><thead><tr><th>Algoritma</th><th>Mesafe</th><th>İncelenen</th><th>Süre</th></tr></thead><tbody>
      {Object.entries(result.shortest).map(([id, data]) => <tr key={id}><th>{id === 'astar' ? 'A*' : 'Dijkstra'}</th><td>{data.km === null ? '—' : `${fmt(data.km)} km`}</td><td>{data.expanded}</td><td>{fmt(data.time_ms, 4)} ms</td></tr>)}
    </tbody></table></div></section>
    <section className="card details-card"><h3>Erişilebilir şarj istasyonları</h3><p className="muted">Teorik başlangıç menzili {fmt(result.range_km)} km · Şarj eklemeden</p>
      {result.reachable.length ? <ul className="reachable">{result.reachable.map(entry => <li key={entry.id}><Zap size={14} /><span>{points.find(point => point.id === entry.id)?.name}</span><strong>{fmt(entry.km)} km</strong></li>)}</ul> : <p className="muted">Bu şarjla erişilebilen istasyon yok.</p>}
    </section>
  </div>;
}

function About({ network }) {
  return <><div className="page-heading"><div><h1>Proje hakkında</h1><p>BMT317 Algoritmalar dönem projesi</p></div></div>
    <div className="about-grid">
      <section className="card details-card"><div className="square-icon"><BookOpen size={20} /></div><h2>Algoritmalar</h2><p><strong>Dijkstra ve A*</strong> aynı yönlü yol grafında en kısa mesafeyi hesaplar. A* kuş uçuşu mesafesinden bir alt sınır üretir.</p><p><strong>Merge Sort ve Binary Search</strong> istasyonları gereken şarja göre sıralar ve başlangıç bataryasıyla erişilebilenleri bulur.</p><p><strong>Açgözlü ve Dinamik Programlama</strong> aynı enerji ve şarj modeliyle durak planı üretir. DP, %1 batarya adımıyla toplam şarj süresini en aza indirir.</p></section>
      <section className="card details-card"><div className="square-icon"><Gauge size={20} /></div><h2>Veri ve model</h2><p>Yol mesafeleri OpenStreetMap yol ağına dayanan OSRM’den gelir. Batarya tüketimi sabit, şarj gücü araç ve istasyon üst sınırlarına bağlıdır. Soket uyumluluğu ve anlık doluluk simülasyona dahil değildir.</p><p>{network?.source?.date && `İstasyon veri tarihi ${network.source.date}. `}Kayıt kaynağı ve lisansı haritadaki istasyon penceresinde yer alır.</p><p><a href="https://www.openchargemap.org/develop/api" target="_blank" rel="noreferrer">Open Charge Map belgeleri <ArrowUpRight size={13} /></a></p><p><a href="https://project-osrm.org/" target="_blank" rel="noreferrer">OSRM <ArrowUpRight size={13} /></a></p><p><a href="/docs" target="_blank" rel="noreferrer">API dokümantasyonu <ArrowUpRight size={13} /></a></p></section>
    </div></>;
}

createRoot(document.getElementById('root')).render(<App />);

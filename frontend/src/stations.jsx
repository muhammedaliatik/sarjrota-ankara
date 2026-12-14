import { useMemo, useState } from 'react';
import { ArrowUpRight, Crosshair, MapPin, PlugZap, Search, Zap } from 'lucide-react';
import RouteMap from './map.jsx';

const empty = [];
const filters = [['all', 'Tüm kayıtlar'], ['routable', 'Halka açık ve aktif'], ['core', 'Rota ağında']];

function searchKey(value) {
  return value.toLocaleLowerCase('tr').normalize('NFD').replace(/\p{Diacritic}/gu, '').replace(/ı/g, 'i');
}

function stationStatus(point) {
  if (point.operational === false) return 'Etkin görünmüyor';
  if (point.operational !== true) return 'Durumu belirtilmemiş';
  return point.public ? 'Halka açık' : 'Erişimi kısıtlı veya belirsiz';
}

export default function StationExplorer({ stations, provinceBounds, planTo }) {
  const [filter, setFilter] = useState('all');
  const [search, setSearch] = useState('');
  const [focusId, setFocusId] = useState(null);
  const shown = useMemo(() => {
    const terms = searchKey(search).trim().split(/\s+/).filter(Boolean);
    return stations.filter(point => {
      if (filter === 'core' && !point.in_graph) return false;
      if (filter === 'routable' && !(point.operational === true && point.public)) return false;
      const label = searchKey(`${point.name} ${point.district}`);
      return terms.every(term => label.includes(term));
    }).sort((a, b) => a.name.localeCompare(b.name, 'tr'));
  }, [stations, filter, search]);
  const selected = shown.find(point => point.id === focusId);

  return <>
    <div className="page-heading station-heading">
      <div><span className="heading-region"><PlugZap size={15} /> Ankara şarj ağı</span><h1>Şarj istasyonları</h1>
        <p>Open Charge Map’te Ankara ili sınırında kayıtlı açık lisanslı istasyonları keşfet.</p></div>
      <span className="station-total"><MapPin size={17} /> <strong>{stations.length}</strong> kayıt</span>
    </div>
    <div className="station-layout">
      <section className="card station-panel" aria-label="İstasyon arama ve listesi">
        <label className="place-search"><Search size={17} /><input type="search" placeholder="İstasyon veya ilçe ara" aria-label="İstasyon veya ilçe ara" value={search} onChange={event => setSearch(event.target.value)} /></label>
        <div className="segmented station-filters" aria-label="İstasyon filtresi">{filters.map(([id, label]) => <button type="button" key={id} aria-pressed={filter === id} onClick={() => setFilter(id)}>{label}</button>)}</div>
        <div className="station-results-count" role="status">{shown.length} istasyon</div>
        <ul className="station-results" aria-label="Ankara istasyonları">{shown.map(point => <li key={point.id}>
          <button type="button" className="station-location" aria-pressed={selected?.id === point.id} onClick={() => setFocusId(point.id)}>
            <span className={`station-symbol${point.operational === true ? ' station-symbol-active' : ''}`}><Zap size={17} /></span>
            <span><strong>{point.name}</strong><small>{[point.district, stationStatus(point)].filter(Boolean).join(' · ')}</small></span>
            <span className="station-power">{point.power_kw > 0 ? `${point.power_kw} kW` : '—'}</span>
          </button>
        </li>)}</ul>
        {!shown.length && <p className="muted station-empty">Aramana uygun istasyon bulunamadı.</p>}
      </section>
      <section className="card map-card station-map-card" aria-labelledby="stations-map-title">
        <div className="map-header"><div><h2 id="stations-map-title">İstasyon haritası</h2><p>Open Charge Map kayıtları</p></div></div>
        <RouteMap points={shown} path={empty} visits={empty} provinceBounds={provinceBounds} focusPoint={selected} />
        {selected && <div className="station-selection" aria-live="polite">
          <div><strong>{selected.name}</strong><p>{stationStatus(selected)}{selected.in_graph && ' · Rota ağında'}</p></div>
          <div><a className="secondary-button" href={`https://www.openchargemap.org/poi/details/${selected.id.replace('ocm-', '')}`} target="_blank" rel="noreferrer">İstasyon kaydı <ArrowUpRight size={14} /></a>
            {selected.routable && <button className="secondary-button station-go" type="button" onClick={() => planTo(selected.id)}><Crosshair size={15} /> Varış yap</button>}</div>
        </div>}
      </section>
    </div>
  </>;
}

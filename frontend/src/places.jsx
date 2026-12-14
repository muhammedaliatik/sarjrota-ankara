import { useEffect, useMemo, useRef, useState } from 'react';
import { ChevronRight, Crosshair, MapPin, Search, X, Zap } from 'lucide-react';

const searchKey = value => value.toLocaleLowerCase('tr-TR').normalize('NFD').replace(/\p{M}/gu, '').replace(/ı/g, 'i');
const pointOrder = (a, b) => a.name.localeCompare(b.name, 'tr');

export function customPoint(id) {
  if (!id?.startsWith('pin:')) return null;
  const [, latitude, longitude] = id.split(':');
  const lat = Number(latitude);
  const lon = Number(longitude);
  return { id, lat, lon, power_kw: 0, name: 'Haritada seçilen nokta', district: `${lat.toFixed(5)}, ${lon.toFixed(5)}` };
}

export function PlaceField({ label, point, onClick, destination, disabled }) {
  const controlId = destination ? 'open-destination' : 'open-origin';
  return <div className="place">
    <label htmlFor={controlId}>{label}</label>
    <button className="place-trigger" type="button" id={controlId} aria-haspopup="dialog" disabled={disabled} onClick={onClick}>
      <i className={`location-dot ${destination ? 'end' : ''}`} />
      <span>{point?.name || 'Konum seç'}{point?.id.startsWith('pin:') && <small>{point.district}</small>}</span>
      <ChevronRight size={15} />
    </button>
  </div>;
}

export default function PlaceDialog({ target, points, selected, close, select, pick }) {
  const dialog = useRef(null);
  const search = useRef(null);
  const [query, setQuery] = useState('');
  const groups = useMemo(() => {
    const entries = [...points].sort(pointOrder);
    return [
      { label: 'Ankara konumları', points: entries.filter(point => !point.power_kw) },
      { label: 'Şarj istasyonları', points: entries.filter(point => point.power_kw) },
    ];
  }, [points]);
  const queryWords = searchKey(query.trim()).split(/\s+/).filter(Boolean);
  const results = groups.map(group => ({ ...group, points: group.points.filter(point => {
    const text = searchKey(`${point.name} ${point.district}`);
    return queryWords.every(word => text.includes(word));
  }) }));

  useEffect(() => {
    if (target && !dialog.current.open) {
      setQuery('');
      dialog.current.showModal();
      search.current.focus();
    } else if (!target && dialog.current.open) {
      dialog.current.close();
    }
  }, [target]);

  return <dialog ref={dialog} className="place-dialog" aria-labelledby="place-dialog-title"
    onCancel={event => { event.preventDefault(); close(); }} onClick={event => { if (event.target === dialog.current) close(); }}>
    <div className="place-dialog-inner">
      <header className="place-dialog-heading"><span className="square-icon"><MapPin size={21} /></span><div>
        <h2 id="place-dialog-title">{target === 'start' ? 'Başlangıç konumu' : 'Varış konumu'}</h2>
        <p>İlçe, konum veya istasyon adıyla ara.</p></div>
        <button className="icon-button" type="button" aria-label="Konum seçimini kapat" onClick={close}><X size={18} /></button>
      </header>
      <label className="place-search"><Search size={18} /><input ref={search} type="search" value={query}
        aria-label="Konum veya istasyon ara" onChange={event => setQuery(event.target.value)} placeholder="Örn. Gazi Üniversitesi, Batıkent" /></label>
      <button className="place-map-action" type="button" onClick={pick}><Crosshair size={18} /><span>Haritadan seç</span><ChevronRight size={16} /></button>
      <div className="place-results">
        {!results.some(group => group.points.length) && <p className="muted">Aramana uygun konum bulunamadı.</p>}
        {results.filter(group => group.points.length).map(group => <section key={group.label}>
          <h3>{group.label} <span>{group.points.length}</span></h3>
          {group.points.map(point => <button className="place-option" type="button" key={point.id}
            aria-pressed={point.id === selected} onClick={() => select(point.id)}>
            {point.power_kw ? <Zap size={15} /> : <MapPin size={15} />}
            <span><strong>{point.name}</strong><small>{point.district}{point.power_kw ? ` · ${point.power_kw} kW` : ''}</small></span>
            <ChevronRight size={15} />
          </button>)}
        </section>)}
      </div>
    </div>
  </dialog>;
}

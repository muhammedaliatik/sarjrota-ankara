import { useEffect, useRef, useState } from 'react';
import L from 'leaflet';
import { Compass, Crosshair, Layers, Map as MapIcon, Minus, Plus, X } from 'lucide-react';
import 'leaflet/dist/leaflet.css';

const anchor = [39.976, 32.833];
const osm = '<a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">© OpenStreetMap katkıda bulunanları</a>';
const towns = [
  ['ANKARA', 39.917, 32.853, true], ['Keçiören', 39.993, 32.859], ['Batıkent', 40.0, 32.739],
  ['Eryaman', 39.978, 32.632], ['Çankaya', 39.868, 32.849], ['Sincan', 39.952, 32.573],
  ['Mamak', 39.91, 32.948], ['Etimesgut', 39.943, 32.68], ['Esenboğa', 40.127, 32.999],
  ['Gölbaşı', 39.785, 32.806], ['Pursaklar', 40.039, 32.896], ['Akyurt', 40.137, 33.086],
  ['Ümitköy', 39.881, 32.696], ['Altındağ', 39.958, 32.902],
];

function location(point) { return [point.lat, point.lon]; }
function lowerMotion() { return matchMedia('(prefers-reduced-motion: reduce)').matches; }

export default function RouteMap({ points, path, visits, start, end, geometry, choosing, choose, cancelChoice, hint, provinceBounds, focusPoint }) {
  const element = useRef(null);
  const map = useRef(null);
  const overlays = useRef(null);
  const base = useRef(null);
  const routeRenderer = useRef(null);
  const actions = useRef();
  actions.current = { choose, cancelChoice };
  const [showStations, setShowStations] = useState(true);
  const byId = new Map(points.map(point => [point.id, point]));
  const visiblePath = path.map(id => byId.get(id)).filter(Boolean);

  function showProvince() {
    if (!provinceBounds) return;
    const [south, north, west, east] = provinceBounds;
    map.current?.fitBounds([[south, west], [north, east]], { padding: [35, 35], animate: !lowerMotion() });
  }

  function focus(ids = visiblePath) {
    if (!map.current) return;
    const locations = ids.length >= 2 ? ids : [byId.get(start), byId.get(end)].filter(Boolean);
    if (locations.length >= 2) {
      map.current.fitBounds(locations.map(location), { paddingTopLeft: [40, 58], paddingBottomRight: [48, 58], maxZoom: 14,
        animate: !lowerMotion(), duration: 0.36 });
    } else if (provinceBounds) {
      showProvince();
    } else {
      map.current.setView(anchor, 11);
    }
  }

  useEffect(() => {
    const active = L.map(element.current, { zoomControl: false, attributionControl: true, preferCanvas: true }).setView(anchor, 11);
    map.current = active;
    active.attributionControl.setPrefix(false);
    active.attributionControl.addAttribution(osm);
    base.current = L.layerGroup().addTo(active);
    active.createPane('fallback-labels').style.zIndex = 360;
    for (const [name, lat, lon, capital] of towns) {
      L.marker([lat, lon], { interactive: false, keyboard: false, pane: 'fallback-labels',
        icon: L.divIcon({ className: `map-town ${capital ? 'capital' : ''}`, html: name, iconSize: [104, 18], iconAnchor: [52, 9] }) }).addTo(base.current);
    }
    const tiles = L.tileLayer(import.meta.env.VITE_TILE_URL || 'https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19, className: 'basemap-tiles',
    });
    tiles.once('tileload', () => { if (active.hasLayer(base.current)) active.removeLayer(base.current); });
    tiles.addTo(active);
    routeRenderer.current = L.svg({ padding: 0.5 });
    overlays.current = L.layerGroup().addTo(active);
    const resize = new ResizeObserver(() => active.invalidateSize({ pan: false }));
    resize.observe(element.current);
    return () => { resize.disconnect(); active.remove(); map.current = null; };
  }, []);

  useEffect(() => {
    const active = map.current;
    if (!choosing || !active) return;
    const pick = ({ latlng }) => actions.current.choose(latlng.lat, latlng.lng);
    const escape = event => { if (event.key === 'Escape') actions.current.cancelChoice(); };
    active.closePopup();
    active.on('click', pick);
    window.addEventListener('keydown', escape);
    return () => { active.off('click', pick); window.removeEventListener('keydown', escape); };
  }, [choosing]);

  useEffect(() => {
    if (!map.current) return;
    overlays.current.clearLayers();
    const stops = new Map(visits.filter(visit => visit.charge_kwh > 0).map((visit, index) => [visit.id, index + 1]));
    const vertices = geometry?.coordinates?.length > 1 ? geometry.coordinates : visiblePath.map(location);
    if (vertices.length > 1) {
      const road = geometry?.kind === 'road';
      const options = { renderer: routeRenderer.current, interactive: false, dashArray: road ? null : '8 8' };
      L.polyline(vertices, { ...options, color: '#fff', weight: 10, opacity: 0.88 }).addTo(overlays.current);
      const line = L.polyline(vertices, { ...options, color: '#087154', weight: 5 }).addTo(overlays.current);
      const stroke = line.getElement();
      const length = stroke?.getTotalLength();
      if (road && length && !lowerMotion()) {
        stroke.animate([{ strokeDasharray: `0 ${length}` }, { strokeDasharray: `${length} 0` }],
          { duration: 620, easing: 'cubic-bezier(.21,.78,.34,1)' });
      }
    }
    for (const point of points) {
      const origin = point.id === start;
      const destination = point.id === end;
      const charge = stops.get(point.id);
      const station = point.id.startsWith('ocm-');
      const selected = point.id === focusPoint?.id;
      if (!origin && !destination && !charge && !selected && !(showStations && station)) continue;
      const major = origin || destination || charge || selected;
      const pinStyle = origin ? 'origin' : destination ? 'destination' : charge ? 'charge' : selected ? 'selected' :
        point.in_graph ? 'station' : point.operational === true ? 'station catalog-station' : 'station catalog-station inactive';
      const icon = L.divIcon({ className: 'point-wrapper', iconSize: major ? [29, 29] : [15, 15],
        iconAnchor: major ? [14, 14] : [7, 7], html: `<span class="map-point ${pinStyle}">${origin ? 'A' : destination ? 'B' : charge || ''}</span>` });
      const popup = document.createElement('div');
      const title = document.createElement('strong');
      title.textContent = point.name;
      popup.append(title);
      if (station) {
        const info = document.createElement('p');
        info.textContent = [point.power_kw ? `${point.power_kw} kW` : 'Gücü belirtilmemiş', point.district].filter(Boolean).join(' · ');
        const status = document.createElement('p');
        status.textContent = point.in_graph ? 'Rota ağında' : point.operational === true ? 'Çalışır olarak kayıtlı' :
          point.operational === false ? 'Etkin görünmüyor' : 'Durumu belirtilmemiş';
        const link = document.createElement('a');
        link.href = `https://www.openchargemap.org/poi/details/${point.id.replace('ocm-', '')}`;
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        link.textContent = point.provider;
        popup.append(info, status, link);
        if (point.license) {
          const license = document.createElement('small');
          license.textContent = point.license;
          popup.append(license);
        }
      }
      const marker = L.marker(location(point), { icon, title: point.name, alt: point.name,
        interactive: !choosing, keyboard: !choosing, zIndexOffset: major ? 600 : 0 });
      if (!choosing) marker.bindPopup(popup);
      marker.addTo(overlays.current);
    }
  }, [points, path, visits, start, end, showStations, geometry, choosing, focusPoint]);

  useEffect(() => {
    if (focusPoint) map.current?.setView(location(focusPoint), 14, { animate: !lowerMotion() });
    else focus();
  }, [points, path, start, end, focusPoint, provinceBounds]);

  return <div className={`map-wrap ${choosing ? 'map-picking' : ''}`}>
    <div className="map-surface" ref={element} aria-label="Ankara şarj istasyonları ve rota haritası" />
    {choosing ? <div className="map-pick-panel" role="group" aria-label="Haritadan konum seçimi"><Crosshair size={19} /><div>
      <strong>{choosing === 'start' ? 'Başlangıcı seç' : 'Varışı seç'}</strong>
      <span role="status">{hint || 'Haritada istediğin noktaya dokun.'}</span>
      <button type="button" className="text-button" onClick={() => {
        const center = map.current.getCenter();
        choose(center.lat, center.lng);
      }}>Harita merkezini seç</button></div>
      <button type="button" className="icon-button" aria-label="Haritadan seçimi iptal et" onClick={cancelChoice}><X size={16} /></button></div>
      : <div className="map-region"><Compass size={17} /><div><strong>Ankara</strong><span>Türkiye</span></div></div>}
    {choosing && <div className="map-crosshair" aria-hidden="true"><Crosshair size={24} /></div>}
    <div className="map-buttons">
      <div><button type="button" aria-label="Yakınlaştır" title="Yakınlaştır" onClick={() => map.current?.zoomIn()}><Plus size={17} /></button>
      <button type="button" aria-label="Uzaklaştır" title="Uzaklaştır" onClick={() => map.current?.zoomOut()}><Minus size={17} /></button></div>
      <div><button type="button" aria-label="Rotayı ortala" title="Rotayı ortala" onClick={() => focus()}><Crosshair size={17} /></button></div>
      {provinceBounds && <div><button type="button" aria-label="Ankara ilini göster" title="Ankara ilini göster" onClick={showProvince}><MapIcon size={17} /></button></div>}
      <div><button type="button" aria-label="İstasyon katmanı" title="İstasyon katmanı" aria-pressed={showStations} onClick={() => setShowStations(!showStations)}><Layers size={17} /></button></div>
    </div>
    <div className="map-key">{path.length > 1 && <span><i className="key-route" />{geometry?.kind === 'road' ? 'Yol rotası' : 'Planlanan rota'}</span>}
      <span><i className="key-station" />Rota ağında</span><span><i className="key-catalog" />Diğer istasyonlar</span></div>
  </div>;
}

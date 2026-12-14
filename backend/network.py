import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from threading import Lock
from time import monotonic
from urllib.error import HTTPError

from .catalog import Station, load_catalog, read_stations
from .graph import Graph
from .sources import DATA, LANDMARKS, OSRM, STATION_LIMIT, core_candidates, fetch_ocm, fetch_road_graph, load_ankara, save_ankara, select_stations


REFRESH_AGE = timedelta(minutes=15)
RETRY_INTERVAL = 60


@dataclass(frozen=True, slots=True)
class Snapshot:
    graph: Graph
    source: dict
    fetched_at: datetime | None = None
    catalog: tuple[Station, ...] = ()

    @property
    def version(self):
        return self.fetched_at.isoformat() if self.fetched_at else f"bundled:{self.source.get('revision') or self.source['date']}"


class NetworkStore:
    def __init__(self, cache_path=DATA.parent / '.cache' / 'ankara-live.json'):
        self.cache_path = cache_path
        bundled_catalog = load_catalog()
        self.snapshot = Snapshot(*load_ankara(), catalog=bundled_catalog)
        self._refresh_lock = Lock()
        self._next_attempt = 0.0
        self._message = ''
        try:
            graph, source = load_ankara(cache_path)
            if all(point in graph.points for point in LANDMARKS):
                catalog = load_catalog(cache_path) if source.get('catalog_scope') == 'ankara-province' else bundled_catalog
                self.snapshot = Snapshot(graph, source, datetime.fromisoformat(source['fetched_at']), catalog)
        except (OSError, KeyError, TypeError, ValueError):
            pass

    def status(self, snapshot):
        configured = bool(os.environ.get('OCM_API_KEY', '').strip())
        can_refresh = configured and monotonic() >= self._next_attempt and not self._refresh_lock.locked()
        stale = (not snapshot.fetched_at or snapshot.source.get('catalog_scope') != 'ankara-province'
                 or datetime.now(timezone.utc) - snapshot.fetched_at >= REFRESH_AGE)
        mode = 'bundled'
        if snapshot.fetched_at:
            mode = 'cached' if stale or self._message or not configured else 'live'
        return {'mode': mode, 'configured': configured, 'refresh_needed': can_refresh and stale,
                'message': self._message}

    def refresh(self):
        key = os.environ.get('OCM_API_KEY', '').strip()
        if not key:
            return 'disabled'
        if not self._refresh_lock.acquire(blocking=False):
            return 'busy'
        try:
            if monotonic() < self._next_attempt:
                return 'cooldown'
            self._next_attempt = monotonic() + RETRY_INTERVAL
            try:
                catalog = read_stations(fetch_ocm(key))
                stations = select_stations(core_candidates(catalog), STATION_LIMIT)
            except HTTPError as error:
                self._message = ('Open Charge Map anahtarı kabul etmedi.' if error.code in (401, 403)
                                 else 'Open Charge Map verisine şu anda ulaşılamıyor.')
                return 'failed'
            except (OSError, KeyError, TypeError, ValueError):
                self._message = 'Open Charge Map verisi okunamadı.'
                return 'failed'
            if len(stations) < 5:
                self._message = 'Open Charge Map, rota grafı için yeterli istasyon döndürmedi.'
                return 'failed'

            points = [*LANDMARKS, *stations]
            previous = self.snapshot
            previous_positions = [(p.id, p.lat, p.lon) for p in previous.graph.points]
            if previous_positions == [(p.id, p.lat, p.lon) for p in points] and previous.source.get('osrm_url') == OSRM:
                graph = Graph(points, previous.graph.edges)
            else:
                try:
                    graph = fetch_road_graph(points)
                except (OSError, KeyError, IndexError, TypeError, ValueError):
                    self._message = 'OSRM yol mesafeleri güncellenemedi.'
                    return 'failed'
                if not all(graph.edges):
                    self._message = 'OSRM yeni istasyonların tümü için kullanılabilir yol bağlantısı döndürmedi.'
                    return 'failed'

            now = datetime.now(timezone.utc)
            source = {'stations': 'Open Charge Map API', 'date': now.date().isoformat(), 'fetched_at': now.isoformat(),
                      'roads': 'OSRM / OpenStreetMap', 'osrm_url': OSRM, 'catalog_scope': 'ankara-province'}
            self.snapshot = Snapshot(graph, source, now, catalog)
            self._message = ''
            try:
                save_ankara(self.cache_path, graph, source, catalog)
            except OSError:
                # The newly fetched snapshot remains available until this process exits.
                pass
            return 'updated'
        finally:
            self._refresh_lock.release()

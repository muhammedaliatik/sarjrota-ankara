import json
from dataclasses import asdict
from functools import lru_cache
from pathlib import Path
from time import perf_counter_ns

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .algorithms import DEFAULT_ARRIVAL_RESERVE, Vehicle, a_star, dijkstra, dynamic_programming, greedy, reachable_stations
from .catalog import Station, province_geometry
from .network import NetworkStore
from .sources import ANKARA_BOUNDS, DATA, connect_map_points, fetch_geometry, resolve_point


app = FastAPI(title='ŞarjRota API', version='1.0.0')
networks = NetworkStore()


class RouteRequest(BaseModel):
    start: str = 'eryaman'
    end: str = 'esenboga'
    initial_percent: int = Field(default=8, ge=0, le=100)
    capacity: float = Field(default=60, ge=10, le=200)
    consumption: float = Field(default=20, ge=8, le=50)
    max_kw: float = Field(default=120, ge=3, le=350)
    minimum_arrival_percent: int = Field(default=DEFAULT_ARRIVAL_RESERVE, ge=0, le=100)
    network_version: str | None = None


def elapsed(operation):
    start = perf_counter_ns()
    result = operation()
    return result, round((perf_counter_ns() - start) / 1_000_000, 4)


def summarize(graph, plan, vehicle, start, time_ms):
    result = {'possible': plan.possible, 'time_ms': time_ms, 'expanded': plan.expanded}
    if not plan.possible:
        return result
    visits = [{'id': graph.points[start].id, 'arrival_percent': vehicle.initial,
               'departure_percent': vehicle.initial, 'charge_minutes': 0, 'charge_kwh': 0,
               'leg_km': 0, 'leg_minutes': 0}]
    km = driving_minutes = 0
    for action in plan.actions:
        if action.edge:
            km += action.edge.km
            driving_minutes += action.edge.minutes
            visits.append({'id': graph.points[action.end].id, 'arrival_percent': action.battery_after,
                           'departure_percent': action.battery_after, 'charge_minutes': 0, 'charge_kwh': 0,
                           'leg_km': round(action.edge.km, 2), 'leg_minutes': round(action.edge.minutes, 2)})
        else:
            current = visits[-1]
            current['charge_minutes'] += action.minutes
            current['charge_kwh'] += (action.battery_after - action.battery_before) * vehicle.unit_kwh
            current['departure_percent'] = action.battery_after
    for visit in visits:
        visit['charge_minutes'] = round(visit['charge_minutes'], 2)
        visit['charge_kwh'] = round(visit['charge_kwh'], 2)
    return {**result, 'km': round(km, 2), 'drive_minutes': round(driving_minutes, 2),
            'charge_minutes': round(plan.charge_minutes, 2), 'visits': visits,
            'arrival_percent': visits[-1]['arrival_percent'],
            'stops': sum(visit['departure_percent'] > visit['arrival_percent'] for visit in visits)}


def current_snapshot(version=None):
    snapshot = networks.snapshot
    if version is not None and version != snapshot.version:
        raise HTTPException(409, 'İstasyon ağı güncellendi. Rotayı yeniden hesaplayın.')
    return snapshot


def plan_points(snapshot):
    points = {station.point.id: station.point for station in snapshot.catalog if station.routable}
    points.update((point.id, point) for point in snapshot.graph.points)
    return points


@app.get('/api/network')
def network():
    snapshot = current_snapshot()
    graph = snapshot.graph
    core = {point.id: point for point in graph.points if point.power_kw}
    catalog = {station.point.id: station for station in snapshot.catalog}
    for id_, point in core.items():
        catalog.setdefault(id_, Station(point, True, True))
    stations = [{**asdict(station.point), 'operational': station.operational, 'public': station.public,
                 'routable': station.routable, 'in_graph': id_ in core} for id_, station in catalog.items()]
    return {'points': [asdict(point) for point in graph.points], 'source': snapshot.source,
            'version': snapshot.version, 'live': networks.status(snapshot), 'edges': sum(map(len, graph.edges)),
            'bounds': ANKARA_BOUNDS, 'province_bounds': province_geometry()['bounds'], 'catalog': stations,
            'defaults': RouteRequest().model_dump(exclude={'network_version'})}


@app.post('/api/network/refresh')
def refresh_network():
    result = networks.refresh()
    return {**network(), 'refresh_result': result}


@app.post('/api/plan')
def plan(request: RouteRequest):
    snapshot = current_snapshot(request.network_version)
    graph = snapshot.graph
    by_id = plan_points(snapshot)
    try:
        start, end = (resolve_point(id_, by_id) for id_ in (request.start, request.end))
        if start.id == end.id:
            raise ValueError('Identical endpoints.')
    except ValueError:
        raise HTTPException(422, 'Ankara çalışma alanında iki farklı konum seçin.') from None
    try:
        graph = connect_map_points(graph, start, end)
    except (OSError, KeyError, IndexError, TypeError, ValueError):
        raise HTTPException(503, 'Haritada seçilen nokta için yol verisi alınamadı. Tekrar deneyebilir veya listedeki bir konumu seçebilirsiniz.') from None
    return plan_on_graph(graph, request)


def plan_on_graph(graph, request):
    indexes = {point.id: index for index, point in enumerate(graph.points)}
    if request.start == request.end or request.start not in indexes or request.end not in indexes:
        raise HTTPException(422, 'Başlangıç ve varış için iki farklı konum seçin.')
    start, goal = indexes[request.start], indexes[request.end]
    vehicle = Vehicle(request.capacity, request.consumption, request.initial_percent, request.max_kw,
                      minimum_arrival_percent=request.minimum_arrival_percent)
    shortest = {}
    for name, algorithm in [('dijkstra', dijkstra), ('astar', a_star)]:
        result, time_ms = elapsed(lambda: algorithm(graph, start, goal))
        shortest[name] = {'path': [graph.points[vertex].id for vertex in result.path], 'km': result.km,
                          'expanded': result.expanded, 'time_ms': time_ms}
    plans = {}
    for name, algorithm in [('greedy', greedy), ('dp', dynamic_programming)]:
        result, time_ms = elapsed(lambda: algorithm(graph, start, goal, vehicle))
        plans[name] = summarize(graph, result, vehicle, start, time_ms)
    reachable = [{'id': graph.points[vertex].id, 'km': round(km, 2), 'required_percent': energy}
                 for energy, km, vertex in reachable_stations(graph, start, vehicle)]
    return {'plans': plans, 'shortest': shortest, 'reachable': reachable,
            'minimum_arrival_percent': request.minimum_arrival_percent,
            'range_km': round(vehicle.initial * vehicle.unit_kwh * 100 / vehicle.consumption, 1)}


@lru_cache(maxsize=1)
def local_geometry():
    path = DATA / 'geometry.json'
    return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}


@lru_cache(maxsize=64)
def live_geometry(points):
    return fetch_geometry(points)


@app.get('/api/geometry')
def geometry(path: str = '', version: str | None = None):
    ids = tuple(path.split(','))
    snapshot = current_snapshot(version)
    by_id = plan_points(snapshot)
    if not 2 <= len(ids) <= 48:
        raise HTTPException(422, 'Geometri için 2–48 geçerli konum seçin.')
    try:
        points = tuple(resolve_point(id_, by_id) for id_ in ids)
    except ValueError:
        raise HTTPException(422, 'Geometri için geçerli Ankara konumları seçin.') from None
    try:
        cached = None if snapshot.fetched_at else local_geometry().get(path)
        return {'kind': 'road', 'coordinates': cached if cached else live_geometry(points)}
    except (OSError, KeyError, IndexError, ValueError):
        return {'kind': 'schematic', 'coordinates': [[point.lat, point.lon] for point in points]}


@app.get('/api/benchmark')
def benchmark():
    path = DATA / 'benchmark.json'
    if not path.is_file():
        raise HTTPException(503, 'Deney sonuçları henüz oluşturulmadı.')
    return FileResponse(path, media_type='application/json')


DIST = Path(__file__).resolve().parents[1] / 'frontend' / 'dist'
if DIST.is_dir():
    app.mount('/', StaticFiles(directory=DIST, html=True), name='frontend')

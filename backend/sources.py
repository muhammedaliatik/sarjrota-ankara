import json
import os
from dataclasses import asdict
from functools import lru_cache
from time import sleep
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .catalog import DATA, province_geometry
from .graph import Edge, Graph, Point, air_km


OSRM = os.environ.get('OSRM_URL', 'https://router.project-osrm.org').rstrip('/')
ANKARA_BOUNDS = (39.76, 40.15, 32.54, 33.08)
STATION_LIMIT = 70
LANDMARKS = (
    Point('kizilay', 'Kızılay', 39.92075, 32.85411, district='Çankaya'),
    Point('esenboga', 'Esenboğa Havalimanı', 40.11412, 32.99424, district='Akyurt'),
    Point('eryaman', 'Eryaman 5. Etap', 39.96922, 32.62961, district='Etimesgut'),
    Point('umitkoy', 'Ümitköy Metro', 39.89896, 32.70421, district='Çankaya'),
    Point('golbasi', 'Gölbaşı Sahil', 39.79216, 32.80816, district='Gölbaşı'),
    Point('ulus', 'Ulus Meydanı', 39.94248, 32.85407, district='Altındağ'),
    Point('kecioren', 'Keçiören Belediyesi', 39.97607, 32.86429, district='Keçiören'),
    Point('sincan', 'Sincan Tren İstasyonu', 39.96448, 32.58548, district='Sincan'),
    Point('odtu', 'ODTÜ A1 Kapısı', 39.90709, 32.77900, district='Çankaya'),
    Point('mamak', 'Mamak Belediyesi', 39.93498, 32.90855, district='Mamak'),
    Point('ankara-gar', 'Ankara Tren Garı', 39.93640, 32.84380, district='Altındağ'),
    Point('anitkabir', 'Anıtkabir', 39.92556, 32.83778, district='Çankaya'),
    Point('asti', 'AŞTİ Metro', 39.91810, 32.81430, district='Çankaya'),
    Point('atakule', 'Atakule', 39.88611, 32.85611, district='Çankaya'),
    Point('kugulu-park', 'Kuğulu Park', 39.901924, 32.860166, district='Çankaya'),
    Point('dikimevi', 'Dikimevi Metro', 39.93230, 32.87750, district='Çankaya'),
    Point('koru', 'Koru Metro', 39.88760, 32.68700, district='Çankaya'),
    Point('batikent', 'Batıkent Metro', 39.96790, 32.72700, district='Yenimahalle'),
    Point('sehitler', 'Şehitler Metro', 39.99621, 32.86102, district='Keçiören'),
    Point('gazi-universitesi', 'Gazi Üniversitesi Merkez Kampüs', 39.93969, 32.81987, district='Yenimahalle'),
    Point('beytepe-kampus', 'Hacettepe Beytepe Kampüsü', 39.86843, 32.73534, district='Çankaya'),
    Point('bilkent-hastane', 'Bilkent Şehir Hastanesi', 39.90074, 32.75701, district='Çankaya'),
    Point('kayas', 'Kayaş Tren İstasyonu', 39.91346, 32.96565, district='Mamak'),
    Point('pursaklar', 'Pursaklar Merkez', 40.03960, 32.90140, district='Pursaklar'),
)


def in_ankara(lat, lon):
    south, north, west, east = ANKARA_BOUNDS
    return south <= lat <= north and west <= lon <= east


def get_json(url, headers=None, timeout=12):
    request = Request(url, headers={'User-Agent': 'SarjRota-BMT317/1.0'})
    for name, value in (headers or {}).items():
        request.add_unredirected_header(name, value)
    with urlopen(request, timeout=timeout) as response:
        return json.load(response)


def fetch_ocm(key):
    limit = 1000

    def query(bounds, depth):
        south, north, west, east = bounds
        params = urlencode({'output': 'json', 'countrycode': 'TR', 'boundingbox': f'({north},{west}),({south},{east})',
                            'maxresults': limit, 'compact': 'false', 'verbose': 'false', 'opendata': 'true',
                            'client': 'SarjRota-BMT317'})
        results = get_json(f'https://api.openchargemap.io/v3/poi/?{params}', {'X-API-Key': key})
        if not isinstance(results, list):
            raise ValueError('OCM response must be a list of station records.')
        if len(results) < limit:
            return results
        if depth == 3:
            raise ValueError('Unable to fetch an unsaturated station list.')
        midpoint = (west + east) / 2
        sleep(1)
        left = query((south, north, west, midpoint), depth + 1)
        sleep(1)
        return left + query((south, north, midpoint, east), depth + 1)

    return query(province_geometry()['bounds'], 0)


def core_candidates(stations):
    return [station.point for station in stations if station.routable and in_ankara(station.point.lat, station.point.lon)]


def select_stations(points, count):
    # Farthest-first sampling provides coverage instead of keeping only downtown records.
    candidates = sorted(points, key=lambda point: (-point.power_kw, point.id))
    selected = []
    closest = {point.id: float('inf') for point in candidates}
    while candidates and len(selected) < count:
        def coverage(candidate):
            return closest[candidate.id] * (0.75 + 0.25 * min(candidate.power_kw, 120) / 120)

        station = max(candidates, key=coverage)
        selected.append(station)
        remaining = []
        for candidate in candidates:
            closest[candidate.id] = min(closest[candidate.id], air_km(candidate, station))
            if closest[candidate.id] >= 0.06:
                remaining.append(candidate)
        candidates = remaining
    return selected


def osrm_coordinates(points):
    return ';'.join(f'{point.lon:.6f},{point.lat:.6f}' for point in points)


def fetch_road_table(points, timeout=30):
    coordinates = osrm_coordinates(points)
    table = get_json(f'{OSRM}/table/v1/driving/{coordinates}?annotations=distance,duration', timeout=timeout)
    return table['distances'], table['durations']


def road_edge(distances, durations, row, column, target):
    return Edge(target, round(distances[row][column] / 1000, 4), round(durations[row][column] / 60, 4))


def fetch_road_graph(points):
    distances, durations = fetch_road_table(points)
    neighbors = [set() for point in points]
    for index, row in enumerate(distances):
        ordered = sorted((km, target) for target, km in enumerate(row) if target != index and km is not None)
        for _, target in ordered[:7]:
            neighbors[index].add(target)
            if distances[target][index] is not None:
                neighbors[target].add(index)
    edges = [[road_edge(distances, durations, index, target, target) for target in sorted(targets)]
             for index, targets in enumerate(neighbors)]
    return Graph(points, edges)


def resolve_point(id_, by_id):
    if id_ in by_id:
        return by_id[id_]
    parts = id_.split(':')
    if len(parts) != 3 or parts[0] != 'pin':
        raise ValueError('Invalid point ID.')
    lat, lon = (float(part) for part in parts[1:])
    if not in_ankara(lat, lon) or id_ != f'pin:{lat:.6f}:{lon:.6f}':
        raise ValueError('Map point outside service area or invalid coordinates.')
    return Point(id_, 'Haritada seçilen nokta', lat, lon, district=f'{lat:.5f}, {lon:.5f}')


@lru_cache(maxsize=48)
def pin_road_links(points, first_pin):
    distances, durations = fetch_road_table(points, timeout=10)
    return tuple((row, road_edge(distances, durations, row, target, target))
                 for row in range(len(points)) for target in range(len(points))
                 if row != target and (row >= first_pin or target >= first_pin)
                 and distances[row][target] is not None and durations[row][target] is not None)


def connect_map_points(graph, start, end):
    existing = {point.id: index for index, point in enumerate(graph.points)}
    pins = [point for point in (start, end) if point.id not in existing]
    if not pins:
        return graph
    # Ask OSRM only for a small neighborhood around each pin. Existing links stay intact.
    candidates = {existing[point.id] for point in (start, end) if point.id in existing}
    for pin in pins:
        by_distance = sorted(range(len(graph.points)), key=lambda i: air_km(pin, graph.points[i]))
        candidates.update(by_distance[:5])
        candidates.update([i for i in by_distance if graph.points[i].power_kw][:5])
    nearby = sorted(candidates)
    end_of_base = len(graph.points)
    indexes = [*nearby, *range(end_of_base, end_of_base + len(pins))]
    points = tuple([*(graph.points[i] for i in nearby), *pins])
    links = pin_road_links(points, len(nearby))
    edges = [list(row) for row in graph.edges] + [[] for _ in pins]
    for row, edge in links:
        edges[indexes[row]].append(Edge(indexes[edge.target], edge.km, edge.minutes))
    return Graph([*graph.points, *pins], edges)


def fetch_geometry(points):
    route = get_json(f'{OSRM}/route/v1/driving/{osrm_coordinates(points)}'
                     '?overview=full&geometries=geojson&continue_straight=false', timeout=6)
    return [[lat, lon] for lon, lat in route['routes'][0]['geometry']['coordinates']]


def load_ankara(path=DATA / 'ankara.json'):
    payload = json.loads(path.read_text(encoding='utf-8'))
    graph = Graph([Point(**point) for point in payload['points']],
                  [[Edge(*edge) for edge in edges] for edges in payload['edges']])
    return graph, payload['source']


def save_ankara(path, graph, source, catalog=None):
    payload = {'source': source, 'points': [asdict(point) for point in graph.points],
               'edges': [[[edge.target, edge.km, edge.minutes] for edge in edges] for edges in graph.edges]}
    if catalog is not None:
        payload['catalog'] = [asdict(station) for station in catalog]
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temporary.replace(path)

import json
from dataclasses import dataclass
from functools import lru_cache
from math import isfinite
from pathlib import Path

from .graph import Point


DATA = Path(__file__).resolve().parents[1] / 'data'
PUBLIC_USAGE = {1, 4, 5}


@lru_cache(maxsize=1)
def province_geometry():
    return json.loads((DATA / 'ankara-boundary.json').read_text(encoding='utf-8'))


def inside_ring(lat, lon, ring):
    inside = False
    prev_lon, prev_lat = ring[-1]
    for next_lon, next_lat in ring:
        if (prev_lat > lat) != (next_lat > lat):
            crossing = prev_lon + (lat - prev_lat) * (next_lon - prev_lon) / (next_lat - prev_lat)
            if lon < crossing:
                inside = not inside
        prev_lon, prev_lat = next_lon, next_lat
    return inside


def in_province(lat, lon):
    boundary = province_geometry()
    south, north, west, east = boundary['bounds']
    if not (south <= lat <= north and west <= lon <= east):
        return False
    outer, *holes = boundary['rings']
    return inside_ring(lat, lon, outer) and not any(inside_ring(lat, lon, hole) for hole in holes)


def operating_status(info):
    status = info.get('StatusType') or {}
    if isinstance(status.get('IsOperational'), bool):
        return status['IsOperational']
    code = info.get('StatusTypeID')
    return None if code in (None, 0) else code == 50


@dataclass(frozen=True, slots=True)
class Station:
    point: Point
    operational: bool | None
    public: bool

    @property
    def routable(self):
        return self.operational is True and self.public and self.point.power_kw > 0


def read_stations(records):
    if not isinstance(records, list):
        raise ValueError('OCM response must be a list of station records.')
    stations = {}
    for record in records:
        address = record.get('AddressInfo') or {}
        provider = record.get('DataProvider') or {}
        provider_status = provider.get('DataProviderStatusType') or {}
        lat, lon = address.get('Latitude'), address.get('Longitude')
        name, id_ = address.get('Title'), record.get('ID')
        if (not isinstance(name, str) or not name.strip() or not isinstance(id_, int)
                or not isinstance(lat, (int, float)) or not isinstance(lon, (int, float))
                or not in_province(lat, lon)):
            continue
        community = provider.get('ID', record.get('DataProviderID')) == 1
        if not (community or provider_status.get('IsOpenDataLicensed')):
            continue
        powers = []
        for connector in record.get('Connections') or []:
            power = connector.get('PowerKW')
            if isinstance(power, (int, float)) and isfinite(power) and power > 0 and operating_status(connector) is not False:
                powers.append(power)
        point = Point(f'ocm-{id_}', name.strip(), lat, lon, max(powers, default=0),
                      address.get('Town') or address.get('StateOrProvince') or 'Ankara',
                      provider.get('Title') or ('Open Charge Map Contributors' if community else 'Open Charge Map'),
                      provider.get('License') or ('CC BY-SA 4.0' if community else ''))
        stations[point.id] = Station(point, operating_status(record), record.get('UsageTypeID') in PUBLIC_USAGE)
    return tuple(sorted(stations.values(), key=lambda station: station.point.id))


def load_catalog(path=DATA / 'ankara-catalog.json'):
    raw = json.loads(path.read_text(encoding='utf-8'))
    return tuple(Station(Point(**station['point']), station['operational'], station['public'])
                 for station in raw['catalog'])

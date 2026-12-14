from dataclasses import dataclass
from math import asin, cos, radians, sin, sqrt


@dataclass(frozen=True, slots=True)
class Point:
    id: str
    name: str
    lat: float
    lon: float
    power_kw: float = 0
    district: str = ''
    provider: str = ''
    license: str = ''


@dataclass(frozen=True, slots=True)
class Edge:
    target: int
    km: float
    minutes: float


@dataclass(slots=True)
class Graph:
    points: list[Point]
    edges: list[list[Edge]]


def air_km(a: Point, b: Point) -> float:
    lat1, lat2 = radians(a.lat), radians(b.lat)
    lat_delta = (lat2 - lat1) / 2
    lon_delta = radians(b.lon - a.lon) / 2
    chord = sin(lat_delta) ** 2 + cos(lat1) * cos(lat2) * sin(lon_delta) ** 2
    return 12_742 * asin(sqrt(min(1, chord)))

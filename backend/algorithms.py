from dataclasses import dataclass
from heapq import heappop, heappush
from math import ceil, inf

from .graph import Edge, Graph, air_km


DEFAULT_ARRIVAL_RESERVE = 5


def merge_sort(values, key=lambda value: value):
    if len(values) < 2:
        return list(values)
    middle = len(values) // 2
    left = merge_sort(values[:middle], key)
    right = merge_sort(values[middle:], key)
    result = []
    i = j = 0
    while i < len(left) and j < len(right):
        if key(left[i]) <= key(right[j]):
            result.append(left[i])
            i += 1
        else:
            result.append(right[j])
            j += 1
    result.extend(left[i:])
    result.extend(right[j:])
    return result


def binary_upper_bound(values, threshold, key=lambda value: value):
    """First index whose key exceeds the threshold."""
    left, right = 0, len(values)
    while left < right:
        middle = (left + right) // 2
        if key(values[middle]) <= threshold:
            left = middle + 1
        else:
            right = middle
    return left


@dataclass(slots=True)
class ShortestPath:
    path: list[int]
    km: float | None
    expanded: int


def _shortest_path(graph, start, goal, heuristic):
    costs = {start: 0.0}
    parent = {}
    queue = [(heuristic(start), 0.0, start)]
    expanded = 0
    while queue:
        _, cost, vertex = heappop(queue)
        if cost != costs[vertex]:
            continue
        expanded += 1
        if vertex == goal:
            path = [goal]
            while path[-1] != start:
                path.append(parent[path[-1]])
            return ShortestPath(path[::-1], cost, expanded)
        for edge in graph.edges[vertex]:
            new_cost = cost + edge.km
            if new_cost < costs.get(edge.target, inf):
                costs[edge.target] = new_cost
                parent[edge.target] = vertex
                heappush(queue, (new_cost + heuristic(edge.target), new_cost, edge.target))
    return ShortestPath([], None, expanded)


def dijkstra(graph: Graph, start: int, goal: int) -> ShortestPath:
    return _shortest_path(graph, start, goal, lambda vertex: 0)


def a_star(graph: Graph, start: int, goal: int) -> ShortestPath:
    # OSRM can snap POIs to the road. Scale the lower bound using all edges.
    edge_ratios = (
        edge.km / direct_km
        for index, edges in enumerate(graph.edges)
        for edge in edges
        if (direct_km := air_km(graph.points[index], graph.points[edge.target])) > 0
    )
    scale = min(1, min(edge_ratios, default=1))
    return _shortest_path(graph, start, goal, lambda vertex: scale * air_km(graph.points[vertex], graph.points[goal]))


@dataclass(frozen=True, slots=True)
class Vehicle:
    capacity: float = 60
    consumption: float = 20
    initial_percent: int = 8
    max_kw: float = 120
    buckets: int = 100
    minimum_arrival_percent: int = 0

    @property
    def unit_kwh(self):
        return self.capacity / self.buckets

    @property
    def initial(self):
        return self.initial_percent * self.buckets // 100

    @property
    def arrival_reserve(self):
        return (self.minimum_arrival_percent * self.buckets + 99) // 100

    def drain(self, km):
        return ceil(km * self.consumption / 100 / self.unit_kwh - 1e-10)

    def departure_charge(self, edge, goal=None):
        return self.drain(edge.km) + (self.arrival_reserve if edge.target == goal else 0)

    def charge_minutes(self, power):
        return self.unit_kwh * 60 / min(power, self.max_kw)


@dataclass(frozen=True, slots=True)
class Action:
    start: int
    end: int
    battery_before: int
    battery_after: int
    minutes: float = 0
    edge: Edge | None = None


@dataclass(slots=True)
class ChargePlan:
    possible: bool
    actions: list[Action]
    expanded: int

    @property
    def charge_minutes(self):
        return sum(action.minutes for action in self.actions if action.edge is None)


def reachable_edges(edges, vehicle, battery, goal=None):
    def required(edge):
        return vehicle.departure_charge(edge, goal)

    candidates = merge_sort(edges, key=lambda edge: (required(edge), edge.km))
    limit = binary_upper_bound(candidates, battery, key=required)
    return candidates[:limit]


def reachable_stations(graph: Graph, start: int, vehicle: Vehicle):
    """Find all stations accessible without charging, including multi-edge paths."""
    costs = {start: (0, 0.0)}
    queue = [(0, 0.0, start)]
    while queue:
        energy, distance, vertex = heappop(queue)
        if (energy, distance) != costs[vertex]:
            continue
        for edge in graph.edges[vertex]:
            candidate = (energy + vehicle.drain(edge.km), distance + edge.km)
            if candidate < costs.get(edge.target, (inf, inf)):
                costs[edge.target] = candidate
                heappush(queue, (*candidate, edge.target))
    candidates = [(energy, km, vertex) for vertex, (energy, km) in costs.items()
                  if vertex != start and graph.points[vertex].power_kw]
    ordered = merge_sort(candidates)
    limit = binary_upper_bound(ordered, vehicle.initial, key=lambda entry: entry[0])
    return merge_sort(ordered[:limit], key=lambda entry: (entry[1], entry[2]))


def _distances_to_goal(graph, goal):
    reverse = [[] for _ in graph.points]
    for index, edges in enumerate(graph.edges):
        for edge in edges:
            reverse[edge.target].append((index, edge.km))
    distances = {goal: 0.0}
    queue = [(0.0, goal)]
    while queue:
        cost, vertex = heappop(queue)
        if cost != distances[vertex]:
            continue
        for target, weight in reverse[vertex]:
            total = cost + weight
            if total < distances.get(target, inf):
                distances[target] = total
                heappush(queue, (total, target))
    return distances


def greedy(graph: Graph, start: int, goal: int, vehicle: Vehicle) -> ChargePlan:
    reserve = vehicle.arrival_reserve
    if start == goal:
        return ChargePlan(vehicle.initial >= reserve, [], 0)

    remaining_km = _distances_to_goal(graph, goal)
    vertex, battery = start, vehicle.initial
    actions = []
    expanded = 0
    while vertex != goal:
        expanded += 1
        power = graph.points[vertex].power_kw
        direct = next((edge for edge in graph.edges[vertex] if edge.target == goal), None)
        if direct and vehicle.departure_charge(direct, goal) <= battery:
            edge = direct
        else:
            available = vehicle.buckets if power else battery
            remaining = remaining_km.get(vertex, inf)
            candidates = [edge for edge in reachable_edges(graph.edges[vertex], vehicle, available, goal)
                          if remaining_km.get(edge.target, inf) < remaining]
            if not candidates:
                return ChargePlan(False, [], expanded)
            edge = min(candidates, key=lambda edge: (remaining_km[edge.target], -graph.points[edge.target].power_kw))
            if power and battery < vehicle.departure_charge(edge, goal):
                # Buy enough for the chosen leg, estimated remaining drive, and destination reserve.
                trip_energy = vehicle.drain(edge.km) + vehicle.drain(remaining_km[edge.target])
                target_charge = min(vehicle.buckets, trip_energy + reserve)
                actions.append(Action(vertex, vertex, battery, target_charge,
                                      (target_charge - battery) * vehicle.charge_minutes(power)))
                battery = target_charge
        arrival = battery - vehicle.drain(edge.km)
        actions.append(Action(vertex, edge.target, battery, arrival, edge=edge))
        vertex, battery = edge.target, arrival
    return ChargePlan(True, actions, expanded)


def dynamic_programming(graph: Graph, start: int, goal: int, vehicle: Vehicle) -> ChargePlan:
    """Evaluate the minimum-cost recurrence over station and battery states."""
    reserve = vehicle.arrival_reserve
    if start == goal:
        return ChargePlan(vehicle.initial >= reserve, [], 0)
    initial = (start, vehicle.initial)
    costs = {initial: (0.0, 0.0)}
    parent = {}
    queue = [(0.0, 0.0, initial)]
    expanded = 0
    drains = [[(edge, vehicle.drain(edge.km)) for edge in edges] for edges in graph.edges]
    charge_rates = [vehicle.charge_minutes(point.power_kw) if point.power_kw else 0 for point in graph.points]

    def relax(source, target, minutes, km, edge):
        new_cost = (minutes, km)
        if new_cost < costs.get(target, (inf, inf)):
            costs[target] = new_cost
            parent[target] = (source, edge)
            heappush(queue, (minutes, km, target))

    while queue:
        minutes, km, state = heappop(queue)
        if (minutes, km) != costs[state]:
            continue
        vertex, battery = state
        expanded += 1
        if vertex == goal:
            actions = []
            while state != initial:
                source, edge = parent[state]
                added = charge_rates[source[0]] if edge is None else 0
                actions.append(Action(source[0], state[0], source[1], state[1], added, edge))
                state = source
            return ChargePlan(True, actions[::-1], expanded)
        if charge_rates[vertex] and battery < vehicle.buckets:
            relax(state, (vertex, battery + 1), minutes + charge_rates[vertex], km, None)
        for edge, drain in drains[vertex]:
            arrival = battery - drain
            if arrival >= (reserve if edge.target == goal else 0):
                relax(state, (edge.target, arrival), minutes, km + edge.km, edge)
    return ChargePlan(False, [], expanded)

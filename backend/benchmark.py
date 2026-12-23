import argparse
import json
import platform
import random
import tracemalloc
from dataclasses import asdict
from datetime import date
from statistics import median
from time import perf_counter_ns

from .algorithms import DEFAULT_ARRIVAL_RESERVE, Vehicle, a_star, dijkstra, dynamic_programming, greedy
from .graph import Edge, Graph, Point, air_km
from .sources import DATA


SIZES = (100, 1_000, 5_000, 10_000, 50_000)
LEVELS = (5, 12, 30)
SEED = 317
BATTERY_BUCKETS = 50


def synthetic_graph(size, seed=SEED):
    """A 12-layer directed corridor with a bounded number of outgoing arcs per interior node."""
    if size < 14:
        raise ValueError('En az 14 düğüm gerekli.')
    randomizer = random.Random(seed)
    layer_count = 12
    width, remainder = divmod(size - 2, layer_count)
    points = [Point('0', 'Başlangıç', 39.9, 32.65)]
    layers = [[0]]
    for layer in range(layer_count):
        count = width + (layer < remainder)
        ids = []
        for index in range(count):
            node = len(points)
            ids.append(node)
            lat = 39.9 + 0.024 * (index / max(1, count - 1) - 0.5)
            lon = 32.65 + (layer + 1) * 0.045 + randomizer.uniform(-0.001, 0.001)
            power = randomizer.choice((0, 0, 22, 50, 75, 120, 150))
            # One dependable lane makes a feasible low-charge route reproducible.
            if index == count // 2:
                power = 120
            points.append(Point(str(node), f'Düğüm {node}', lat, lon, power))
        layers.append(ids)
    points.append(Point(str(size - 1), 'Varış', 39.9, 32.65 + (layer_count + 1) * 0.045))
    layers.append([size - 1])
    edges = [[] for point in points]
    for current, following in zip(layers, layers[1:]):
        for index, node in enumerate(current):
            position = round(index / max(1, len(current) - 1) * (len(following) - 1))
            targets = following if node == 0 else following[max(0, position - 1):position + 2]
            for goal in targets:
                km = air_km(points[node], points[goal]) * randomizer.uniform(1.03, 1.30)
                edges[node].append(Edge(goal, km, km * 1.2))
    return Graph(points, edges)


def measure(operation, repeat):
    times = []
    for _ in range(repeat):
        started = perf_counter_ns()
        value = operation()
        times.append((perf_counter_ns() - started) / 1_000_000)
    tracemalloc.start()
    try:
        operation()
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return value, {'time_ms': round(median(times), 4), 'samples_ms': [round(t, 4) for t in times],
                   'peak_kib': round(peak / 1024, 2), 'expanded': value.expanded}


def run(sizes=SIZES, levels=LEVELS, repeat=3, minimum_arrival_percent=DEFAULT_ARRIVAL_RESERVE):
    settings = Vehicle(buckets=BATTERY_BUCKETS, minimum_arrival_percent=minimum_arrival_percent)
    report = {'seed': SEED, 'repetitions': repeat, 'date': date.today().isoformat(), 'python': platform.python_version(),
              'minimum_arrival_percent': minimum_arrival_percent,
              'effective_arrival_percent': settings.arrival_reserve * 100 // BATTERY_BUCKETS,
              'system': f'{platform.system()} {platform.machine()}', 'rows': [], 'paths': []}
    for size in sizes:
        graph = synthetic_graph(size)
        end = size - 1
        row = {'nodes': size, 'edges': sum(map(len, graph.edges))}
        for name, algorithm in [('dijkstra', dijkstra), ('astar', a_star)]:
            result, stats = measure(lambda: algorithm(graph, 0, end), repeat)
            row[name] = {**stats, 'km': result.km}
        report['paths'].append(row)
        for level in levels:
            vehicle = Vehicle(initial_percent=level, buckets=BATTERY_BUCKETS, minimum_arrival_percent=minimum_arrival_percent)
            row = {'nodes': size, 'initial_percent': level}
            for name, algorithm in [('greedy', greedy), ('dp', dynamic_programming)]:
                result, stats = measure(lambda: algorithm(graph, 0, end, vehicle), repeat)
                row[name] = {**stats, 'charge_minutes': result.charge_minutes if result.possible else None}
            optimal, approximate = row['dp']['charge_minutes'], row['greedy']['charge_minutes']
            row['gap_minutes'] = (round(approximate - optimal, 6)
                                  if approximate is not None and optimal is not None else None)
            row['gap_percent'] = (round(100 * (approximate - optimal) / optimal, 4)
                                  if optimal and approximate is not None else None)
            report['rows'].append(row)
    return report


def main():
    parser = argparse.ArgumentParser(description='Tekrarlanabilir sentetik graf deneyleri')
    parser.add_argument('--sizes', type=int, nargs='+', choices=SIZES, default=SIZES)
    parser.add_argument('--levels', type=int, nargs='+', choices=LEVELS, default=LEVELS)
    parser.add_argument('--repeat', type=int, default=3, choices=range(1, 11))
    parser.add_argument('--arrival-reserve', type=int, default=DEFAULT_ARRIVAL_RESERVE, choices=range(101),
                        metavar='0-100', help='Hedefte bırakılacak en düşük batarya yüzdesi.')
    parser.add_argument('--save', action='store_true', help='Raporu data/benchmark.json dosyasına yaz.')
    parser.add_argument('--graph', type=int, choices=SIZES, help='Bu boyuttaki test grafını JSON olarak yazdır.')
    args = parser.parse_args()
    if args.graph:
        graph = synthetic_graph(args.graph)
        result = {'seed': SEED, 'start': 0, 'goal': args.graph - 1, **asdict(graph)}
    else:
        result = run(args.sizes, args.levels, args.repeat, args.arrival_reserve)
    output = json.dumps(result, ensure_ascii=False, indent=2) + '\n'
    if args.save:
        filename = f'synthetic-{args.graph}.json' if args.graph else 'benchmark.json'
        (DATA / filename).write_text(output, encoding='utf-8')
    else:
        print(output, end='')


if __name__ == '__main__':
    main()

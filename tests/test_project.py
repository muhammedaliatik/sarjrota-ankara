import unittest
from unittest.mock import patch

from backend.algorithms import Vehicle, a_star, binary_upper_bound, dijkstra, dynamic_programming, greedy, merge_sort, reachable_stations
from backend.benchmark import synthetic_graph
from backend.graph import Edge, Graph, Point
from backend.main import RouteRequest, plan_on_graph
from backend.sources import connect_map_points, load_ankara, resolve_point


def graph(power, connections):
    points = [Point(str(index), str(index), 39, 32, kw) for index, kw in enumerate(power)]
    return Graph(points, [[Edge(end, km, km) for end, km in row] for row in connections])


class AlgorithmTests(unittest.TestCase):
    def test_binary_boundary_and_stable_merge(self):
        rows = [(2, 'first'), (1, 'low'), (2, 'second'), (3, 'high')]
        ordered = merge_sort(rows, key=lambda row: row[0])
        self.assertEqual(ordered, [rows[1], rows[0], rows[2], rows[3]])
        self.assertEqual(binary_upper_bound(ordered, 2, key=lambda row: row[0]), 3)
        self.assertEqual(binary_upper_bound([], 2), 0)

    def test_shortest_dijkstra_astar_on_directed_network(self):
        sample = graph([0, 0, 0], [[(1, 4), (2, 9)], [(2, 2)], []])
        for algorithm in (dijkstra, a_star):
            self.assertEqual(algorithm(sample, 0, 2).path, [0, 1, 2])
            self.assertEqual(algorithm(sample, 0, 2).km, 6)
            self.assertIsNone(algorithm(sample, 2, 0).km)

    def test_station_reachable_via_intermediate_non_charger(self):
        sample = graph([0, 0, 50, 100], [[(1, 2), (3, 6)], [(2, 2)], [], []])
        vehicle = Vehicle(capacity=10, consumption=100, initial_percent=50, buckets=10)
        self.assertEqual(reachable_stations(sample, 0, vehicle), [(4, 4.0, 2)])

    def test_dp_buys_from_faster_station_and_beats_greedy(self):
        sample = graph([0, 120, 20, 0], [[(1, 2), (2, 4)], [(2, 2), (3, 7)], [(3, 5)], []])
        vehicle = Vehicle(capacity=10, consumption=100, initial_percent=40, buckets=10)
        optimal = dynamic_programming(sample, 0, 3, vehicle)
        approximate = greedy(sample, 0, 3, vehicle)
        self.assertTrue(optimal.possible and approximate.possible)
        self.assertEqual(optimal.charge_minutes, 2.5)
        self.assertEqual(approximate.charge_minutes, 15)
        self.assertTrue(all(0 <= action.battery_after <= 10 for action in optimal.actions))

    def test_chargers_and_capacity_boundaries(self):
        sample = graph([60, 0], [[(1, 10)], []])
        for algorithm in (greedy, dynamic_programming):
            route = algorithm(sample, 0, 1, Vehicle(10, 100, 0, 60, 10))
            self.assertTrue(route.possible)
            self.assertEqual(route.charge_minutes, 10)
            self.assertEqual(route.actions[-1].battery_after, 0)
            self.assertFalse(algorithm(sample, 1, 0, Vehicle()).possible)
            self.assertTrue(algorithm(sample, 0, 0, Vehicle()).possible)

    def test_both_planners_keep_the_arrival_reserve_after_the_final_leg(self):
        sample = graph([0, 60, 0], [[(1, 3), (2, 5)], [(2, 4)], []])
        vehicle = Vehicle(capacity=10, consumption=100, initial_percent=50, minimum_arrival_percent=10)
        for algorithm in (greedy, dynamic_programming):
            route = algorithm(sample, 0, 2, vehicle)
            self.assertTrue(route.possible)
            self.assertAlmostEqual(route.charge_minutes, 3)
            self.assertEqual(route.actions[-1].battery_after, 10)

    def test_destination_charger_cannot_be_used_to_meet_the_arrival_reserve(self):
        sample = graph([0, 60], [[(1, 5)], []])
        vehicle = Vehicle(capacity=10, consumption=100, initial_percent=50, minimum_arrival_percent=5)
        for algorithm in (greedy, dynamic_programming):
            self.assertFalse(algorithm(sample, 0, 1, vehicle).possible)

    def test_coarse_battery_buckets_round_the_arrival_reserve_up(self):
        self.assertEqual(Vehicle(buckets=50, minimum_arrival_percent=5).arrival_reserve, 3)

    def test_synthetic_graph_is_seeded_and_scales(self):
        first = synthetic_graph(100)
        self.assertEqual(first, synthetic_graph(100))
        self.assertEqual(len(synthetic_graph(50_000).points), 50_000)
        self.assertAlmostEqual(dijkstra(first, 0, 99).km, a_star(first, 0, 99).km)

    def test_supplied_data_and_initial_example(self):
        ankara, _ = load_ankara()
        self.assertGreaterEqual(sum(point.power_kw > 0 for point in ankara.points), 5)
        for point in ankara.points:
            if point.power_kw:
                self.assertTrue(point.id.startswith('ocm-') and point.provider and point.license)
        result = plan_on_graph(ankara, RouteRequest())
        self.assertAlmostEqual(result['shortest']['astar']['km'], result['shortest']['dijkstra']['km'])
        self.assertTrue(result['plans']['dp']['possible'])
        self.assertEqual(result['minimum_arrival_percent'], 5)
        self.assertGreaterEqual(result['plans']['dp']['arrival_percent'], 5)
        self.assertGreaterEqual(result['plans']['greedy']['arrival_percent'], 5)
        self.assertLessEqual(result['plans']['dp']['charge_minutes'], result['plans']['greedy']['charge_minutes'])
        self.assertEqual(result['plans']['dp']['visits'][-1]['id'], RouteRequest().end)

    def test_map_point_adds_directed_road_links_without_mutating_base(self):
        node = Point('destination', 'Varış', 39.90, 32.80)
        ankara = Graph([node], [[]])
        start = resolve_point('pin:39.910000:32.810000', {})
        distances = [[0, None], [1200, 0]]
        durations = [[0, None], [180, 0]]
        with patch('backend.sources.fetch_road_table', return_value=(distances, durations)):
            expanded = connect_map_points(ankara, start, node)
        self.assertEqual(ankara.edges, [[]])
        self.assertEqual(expanded.edges, [[], [Edge(0, 1.2, 3.0)]])
        result = plan_on_graph(expanded, RouteRequest(start=start.id, end=node.id))
        self.assertEqual(result['plans']['dp']['visits'][-1]['leg_km'], 1.2)
        self.assertEqual(result['plans']['dp']['visits'][-1]['leg_minutes'], 3.0)
        with self.assertRaises(ValueError):
            resolve_point('pin:41.010000:29.010000', {})


if __name__ == '__main__':
    unittest.main()

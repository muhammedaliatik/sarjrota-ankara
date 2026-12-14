import io
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError

from fastapi import HTTPException

from backend import main, network
from backend.catalog import in_province, load_catalog, read_stations
from backend.graph import Edge, Graph
from backend.sources import LANDMARKS, fetch_ocm


def sample_records():
    return [{'ID': 9000 + index, 'AddressInfo': {'Title': f'İstasyon {index}', 'Latitude': 39.95,
                                                'Longitude': 32.60 + index * 0.05},
             'StatusTypeID': 50, 'UsageTypeID': 4, 'DataProviderID': 1,
             'Connections': [{'PowerKW': 60}]} for index in range(6)]


def sample_roads(points):
    return Graph(points, [[Edge((i + 1) % len(points), 1, 1)] for i in range(len(points))])


class LiveNetworkTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.cache = Path(folder.name) / 'live.json'
        self.store = network.NetworkStore(self.cache)
        environment = patch.dict(os.environ, {'OCM_API_KEY': 'test-only-key'})
        environment.start()
        self.addCleanup(environment.stop)

    def test_update_rebuilds_graph_and_serves_it_after_restart(self):
        old = self.store.snapshot
        with patch.object(network, 'fetch_ocm', return_value=sample_records()) as fetch, \
                patch.object(network, 'fetch_road_graph', side_effect=sample_roads) as roads:
            self.assertEqual(self.store.refresh(), 'updated')
            self.assertEqual(self.store.refresh(), 'cooldown')
        fetch.assert_called_once_with('test-only-key')
        roads.assert_called_once()
        fresh = self.store.snapshot
        self.assertNotEqual(old.version, fresh.version)
        self.assertEqual(self.store.status(fresh)['mode'], 'live')
        self.assertEqual(len(fresh.graph.points), len(LANDMARKS) + 6)
        self.assertNotIn('test-only-key', self.cache.read_text(encoding='utf-8'))

        restarted = network.NetworkStore(self.cache)
        self.assertEqual(restarted.snapshot, fresh)
        self.assertFalse(restarted.status(fresh)['refresh_needed'])
        with patch.object(main, 'networks', restarted):
            self.assertEqual(main.network()['version'], fresh.version)
            with self.assertRaises(HTTPException) as error:
                main.plan(main.RouteRequest(network_version=old.version))
            self.assertEqual(error.exception.status_code, 409)
            request = main.RouteRequest(network_version=fresh.version, initial_percent=100)
            self.assertTrue(main.plan(request)['plans']['dp']['possible'])

    def test_auth_failure_uses_last_saved_api_network(self):
        with patch.object(network, 'fetch_ocm', return_value=sample_records()), \
                patch.object(network, 'fetch_road_graph', side_effect=sample_roads):
            self.assertEqual(self.store.refresh(), 'updated')
        restarted = network.NetworkStore(self.cache)
        error = HTTPError('https://api.openchargemap.io/v3/poi/', 403, 'unauthorized', {}, None)
        with patch.object(network, 'fetch_ocm', side_effect=error):
            self.assertEqual(restarted.refresh(), 'failed')
        self.assertEqual(restarted.snapshot, self.store.snapshot)
        self.assertEqual(restarted.status(restarted.snapshot)['mode'], 'cached')

    def test_osrm_failure_keeps_bundled_graph(self):
        old = self.store.snapshot
        with patch.object(network, 'fetch_ocm', return_value=sample_records()), \
                patch.object(network, 'fetch_road_graph', side_effect=TimeoutError):
            self.assertEqual(self.store.refresh(), 'failed')
        self.assertEqual(self.store.snapshot, old)
        self.assertFalse(self.cache.exists())

    def test_no_key_skips_remote_requests(self):
        with patch.dict(os.environ, {'OCM_API_KEY': ''}), patch.object(network, 'fetch_ocm') as fetch:
            self.assertEqual(self.store.refresh(), 'disabled')
            self.assertFalse(self.store.status(self.store.snapshot)['configured'])
        fetch.assert_not_called()

    def test_catalog_includes_province_records_outside_the_base_graph(self):
        catalog = load_catalog()
        self.assertGreater(len(catalog), 70)
        self.assertTrue(all(in_province(station.point.lat, station.point.lon) for station in catalog))
        self.assertTrue(in_province(40.47, 32.65))  # Kızılcahamam
        self.assertFalse(in_province(39.74, 30.52))  # Eskişehir
        old = self.store.snapshot
        point = next(station.point for station in catalog if station.routable and station.point.id not in {p.id for p in old.graph.points})
        self.assertIn(point.id, main.plan_points(old))

    def test_catalog_retains_licensed_records_that_cannot_be_used_for_charging(self):
        records = sample_records()
        records[1]['StatusTypeID'] = 100
        records[2]['Connections'] = []
        records[3]['UsageTypeID'] = 2
        records[4]['DataProviderID'] = 999
        catalog = read_stations(records)
        entries = {station.point.id: station for station in catalog}
        self.assertTrue(entries['ocm-9000'].routable)
        self.assertFalse(entries['ocm-9001'].routable)
        self.assertFalse(entries['ocm-9002'].routable)
        self.assertFalse(entries['ocm-9003'].routable)
        self.assertNotIn('ocm-9004', entries)

    def test_key_is_attached_only_to_initial_request_headers(self):
        with patch('backend.sources.urlopen', return_value=io.BytesIO(b'[]')) as open_url:
            self.assertEqual(fetch_ocm('test-only-key'), [])
        request = open_url.call_args.args[0]
        self.assertNotIn('test-only-key', request.full_url)
        self.assertNotIn('X-api-key', request.headers)
        self.assertEqual(request.unredirected_hdrs['X-api-key'], 'test-only-key')

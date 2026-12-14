"""Run from the project root with `python -m scripts.prepare_data`."""
import argparse
import json
import os
from dataclasses import asdict
from datetime import date
from pathlib import Path

from backend.catalog import read_stations
from backend.sources import DATA, LANDMARKS, OSRM, STATION_LIMIT, core_candidates, fetch_ocm, fetch_road_graph, save_ankara, select_stations


def main():
    parser = argparse.ArgumentParser(description='Ankara OCM istasyonlarını ve OSRM yol grafını kaydet.')
    parser.add_argument('--export', type=Path, help='OCM dışa aktarımındaki data/TR dizini')
    parser.add_argument('--revision', help='Dışa aktarım sürümü veya Git commit kimliği')
    parser.add_argument('--catalog-only', action='store_true', help='Yalnızca Ankara ili istasyon kataloğunu güncelle.')
    parser.add_argument('--stations', type=int, default=STATION_LIMIT, choices=range(5, STATION_LIMIT + 1),
                        metavar=f'5-{STATION_LIMIT}')
    args = parser.parse_args()
    if args.export:
        records = [json.loads(path.read_text(encoding='utf-8-sig')) for path in sorted(args.export.glob('OCM-*.json'))]
        source = 'Open Charge Map açık veri dışa aktarımı'
    elif key := os.environ.get('OCM_API_KEY'):
        records = fetch_ocm(key)
        source = 'Open Charge Map API'
    else:
        parser.error('--export dizini veya OCM_API_KEY ortam değişkeni gerekli.')
    catalog = read_stations(records)
    catalog_path = DATA / 'ankara-catalog.json'
    catalog_data = {'source': {'stations': source, 'revision': args.revision, 'date': date.today().isoformat()},
                    'catalog': [asdict(station) for station in catalog]}
    if not catalog:
        parser.error('Ankara için uygun açık veri kaydı bulunamadı.')
    if args.catalog_only:
        catalog_path.write_text(json.dumps(catalog_data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(f'{len(catalog)} Ankara ili istasyonu → {catalog_path}')
        return
    stations = select_stations(core_candidates(catalog), args.stations)
    if len(stations) < 5:
        parser.error('Ankara için en az beş uygun açık veri kaydı gerekli.')
    graph = fetch_road_graph([*LANDMARKS, *stations])
    output = DATA / 'ankara.json'
    save_ankara(output, graph, {'stations': source, 'revision': args.revision, 'date': date.today().isoformat(),
                               'roads': 'OSRM / OpenStreetMap', 'osrm_url': OSRM})
    catalog_path.write_text(json.dumps(catalog_data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'{len(stations)} istasyon, {sum(map(len, graph.edges))} yönlü kenar → {output}')


if __name__ == '__main__':
    main()

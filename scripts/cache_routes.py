"""Download the road geometry of the initial demonstration routes."""
import json
from time import sleep

from backend.main import RouteRequest, plan_on_graph
from backend.sources import DATA, fetch_geometry, load_ankara


def main():
    graph, _ = load_ankara()
    points = {point.id: point for point in graph.points}
    results = plan_on_graph(graph, RouteRequest())
    paths = {tuple(visit['id'] for visit in result['visits']) for result in results['plans'].values() if result['possible']}
    shapes = {}
    for index, path in enumerate(sorted(paths)):
        if index:
            sleep(1)
        shapes[','.join(path)] = fetch_geometry([points[point] for point in path])
    (DATA / 'geometry.json').write_text(json.dumps(shapes, separators=(',', ':')) + '\n', encoding='utf-8')
    print(f'{len(shapes)} rota geometrisi')


if __name__ == '__main__':
    main()

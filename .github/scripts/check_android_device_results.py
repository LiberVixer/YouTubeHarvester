import argparse
import json
from pathlib import Path
import xml.etree.ElementTree as ET


def check_results(directory, minimum, since=0):
    totals = dict(tests=0, failures=0, errors=0, skipped=0)
    reports = [p for p in Path(directory).rglob('TEST*.xml') if p.stat().st_mtime >= since]
    if not reports:
        raise ValueError('No fresh device test XML reports; a successful Gradle exit is insufficient')
    for path in reports:
        try:
            attributes = ET.parse(path).getroot().attrib
            counts = {name: int(attributes[name]) for name in totals}
        except (ET.ParseError, KeyError, ValueError) as error:
            raise ValueError('Invalid device test report: ' + path.name) from error
        if any(value < 0 for value in counts.values()):
            raise ValueError('Negative device test count')
        for name, count in counts.items():
            totals[name] += count
    totals['passed'] = totals['tests'] - totals['failures'] - totals['errors'] - totals['skipped']
    if totals['failures'] or totals['errors'] or totals['passed'] < minimum:
        raise ValueError(f'Insufficient passing device tests: {totals}; required {minimum}')
    return totals


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('directory', type=Path)
    parser.add_argument('api', type=int)
    parser.add_argument('--since', type=float, default=0)
    args = parser.parse_args()
    try:
        print(json.dumps(check_results(args.directory, 36 if args.api <= 28 else 38, args.since)))
    except ValueError as error:
        parser.exit(1, str(error) + '\n')

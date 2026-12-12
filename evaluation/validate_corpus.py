"""Read-only validation of locally held scores; outputs hashes and counts, never scores."""
import argparse
from collections import Counter
import csv
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import platform
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scoregraph import from_graph, load_musicxml, to_graph


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def check_dcml(graph, notes_path, harmonies_path):
    measures = [n for n in graph['nodes'] if n['type'] == 'measure']
    if len({m['part'] for m in measures}) != 1:
        raise ValueError('DCML piano comparison expects one part')
    mc = {m['id']: i + 1 for i, m in enumerate(measures)}
    step = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}
    actual = Counter()
    for n in graph['nodes']:
        if n['type'] != 'note' or n['grace']:
            continue
        p = n['pitch']
        midi = 12 * (p['octave'] + 1) + step[p['step']] + Fraction(p['alter'])
        actual[(mc[n['measure']], Fraction(n['offset_q']), Fraction(n['duration_q']), int(n['staff']), midi)] += 1
    expected = Counter()
    with notes_path.open() as f:
        for row in csv.DictReader(f, delimiter='\t'):
            if row['gracenote']:
                continue
            expected[(int(row['mc']), 4 * Fraction(row['mc_onset']), 4 * Fraction(row['duration']), int(row['staff']), Fraction(row['midi']))] += 1
    anchors = 0
    invalid = 0
    with harmonies_path.open() as f:
        for row in csv.DictReader(f, delimiter='\t'):
            anchors += 1
            index = int(row['mc']) - 1
            offset = 4 * Fraction(row['mc_onset'])
            if not (0 <= index < len(measures) and 0 <= offset < Fraction(measures[index]['length_q'])):
                invalid += 1
    return {'native_note_events': sum(expected.values()), 'graph_note_events': sum(actual.values()),
            'exact_note_signature_match': actual == expected,
            'missing_note_events': sum((expected-actual).values()),
            'extra_note_events': sum((actual-expected).values()),
            'harmony_anchors': anchors, 'out_of_bounds_harmony_anchors': invalid}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, required=True, help='Local MELODY-LAB folder containing the manifest inputs')
    p.add_argument('--manifest', type=Path, default=Path(__file__).with_name('manifest.json'))
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    manifest = json.loads(a.manifest.read_text())
    results = []
    for record in manifest['records']:
        result = {'id': record['id'], 'collection': record['collection']}
        try:
            source = a.root / record['input']
            result['input_sha256'] = digest(source)
            if result['input_sha256'] != record['sha256']:
                raise ValueError('Input hash mismatch')
            xml = load_musicxml(source)
            graph = to_graph(xml, overlap=True)
            result.update(status='pass', exact_xml_roundtrip=from_graph(graph) == xml,
                          notes=sum(n['type'] == 'note' for n in graph['nodes']),
                          measures=sum(n['type'] == 'measure' for n in graph['nodes']),
                          warnings=dict(Counter(w['code'] for w in graph['warnings'])))
            if 'dcml_notes' in record:
                for key in ('dcml_notes', 'dcml_harmonies'):
                    if digest(a.root / record[key]) != record[key + '_sha256']:
                        raise ValueError(f'{key} hash mismatch')
                result['dcml'] = check_dcml(graph, a.root / record['dcml_notes'], a.root / record['dcml_harmonies'])
            if not result['exact_xml_roundtrip']:
                result['status'] = 'fail'
        except Exception as e:
            # Keep all attempted records, including unsupported editions.
            result.update(status='fail', error_type=type(e).__name__, error=str(e))
        results.append(result)
        print(result['id'], result['status'], flush=True)
    output = {'python': platform.python_version(), 'schema': 'scoregraph/0.2',
              'include_overlap': True, 'selection': manifest['selection'],
              'attempted': len(results), 'passed': sum(r['status'] == 'pass' for r in results),
              'results': results}
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(output, indent=2) + '\n')


if __name__ == '__main__':
    main()

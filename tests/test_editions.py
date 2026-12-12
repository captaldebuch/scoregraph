"""Synthetic regression cases: expected timings are stated independently."""
from copy import deepcopy
from pathlib import Path
import json
import unittest

from scoregraph import ScoreGraphError, to_graph, from_graph
from test_roundtrip import nodes, relation


def note(duration=1, staff=1, voice=1, extra='', step='C'):
    return (f'<note>{extra}<pitch><step>{step}</step><octave>4</octave></pitch>'
            f'<duration>{duration}</duration><voice>{voice}</voice><staff>{staff}</staff></note>')


def measure(number, body, implicit=False, meter=False):
    attrs = '<attributes><divisions>1</divisions><time><beats>4</beats><beat-type>4</beat-type></time></attributes>' if meter else ''
    return f'<measure number="{number}" implicit="{"yes" if implicit else "no"}">{attrs}{body}</measure>'


def score(*parts):
    return '<score-partwise>' + ''.join(f'<part id="P{i}">{p}</part>' for i, p in enumerate(parts)) + '</score-partwise>'


class EditionTests(unittest.TestCase):
    def test_unequal_pickups_share_next_bar(self):
        xml = score(measure(0, note(1), True, True) + measure(1, note(4)),
                    measure(0, note(2), True, True) + measure(1, note(4)))
        g = to_graph(xml)
        self.assertEqual([m['onset_q'] for m in nodes(g, 'measure')], ['0', '2', '0', '2'])
        self.assertEqual([m['length_q'] for m in nodes(g, 'measure')], ['2', '4', '2', '4'])
        self.assertEqual([n['onset_q'] for n in nodes(g, 'note')], ['0', '2', '0', '2'])
        self.assertEqual(g['warnings'][0]['code'], 'measure_extended_for_alignment')
        self.assertEqual(from_graph(g), xml)

    def test_empty_pickup_uses_other_part_duration(self):
        g = to_graph(score(measure(0, '', True, True) + measure(1, note(4)),
                           measure(0, note(1), True, True) + measure(1, note(4))))
        self.assertEqual([m['onset_q'] for m in nodes(g, 'measure')], ['0','1','0','1'])
        self.assertEqual(len([b for b in nodes(g, 'beat') if b['measure'] == 'p0:m0']), 1)

    def test_implicit_short_bar_and_short_final(self):
        g = to_graph(score(measure(1, note(4), meter=True) +
                           measure('2a', note(1), True) + measure(3, note(3))))
        self.assertEqual([m['onset_q'] for m in nodes(g, 'measure')], ['0','4','5'])
        self.assertEqual([m['length_q'] for m in nodes(g, 'measure')], ['4','1','3'])

    def test_unmarked_internal_short_bar_keeps_meter_with_warning(self):
        g = to_graph(score(measure(1, note(4), meter=True) + measure(2, note(1)) + measure(3, note(4))))
        self.assertEqual([m['onset_q'] for m in nodes(g, 'measure')], ['0','4','8'])
        self.assertIn({'code': 'underfull_measure_padded', 'measure': 'p0:m1'}, g['warnings'])

    def test_cross_staff_voice_chord_and_tie(self):
        xml = score(measure(0, note(1, extra='<tie type="start"/>'), True, True) +
                    measure(1, note(1, staff=2, extra='<tie type="stop"/>') +
                            note(1, staff=1, extra='<chord/>', step='E') + note(3, staff=1)))
        g = to_graph(xml)
        self.assertEqual(len(nodes(g, 'voice')), 1)
        self.assertEqual([n['staff'] for n in nodes(g, 'note')], ['1','2','1','1'])
        self.assertIn(('p0:m0:e0','p0:m1:e0'), relation(g, 'tie'))
        self.assertIn(('p0:m1:e0','p0:m1:e2'), relation(g, 'next_in_voice'))
        self.assertEqual(relation(g, 'overlaps'), [])
        for n in nodes(g, 'note')[:2]:
            n['pitch']['step'] = 'D'
        self.assertEqual([n['pitch']['step'] for n in nodes(to_graph(from_graph(g)), 'note')], ['D','D','E','C'])

    def test_missing_or_differently_labelled_measure_is_rejected(self):
        for other in (measure(1, note(4), meter=True),
                      measure(1, note(4), meter=True) + measure(3, note(4))):
            with self.assertRaisesRegex(ScoreGraphError, 'counts or labels'):
                to_graph(score(measure(1, note(4), meter=True) + measure(2, note(4)), other))

    def test_different_meters_and_noncontrolling_bars_rejected(self):
        part = measure(1, note(4), meter=True)
        with self.assertRaisesRegex(ScoreGraphError, 'Different part meters'):
            to_graph(score(part, part.replace('<beats>4', '<beats>3')))
        with self.assertRaisesRegex(ScoreGraphError, 'Non-controlling'):
            to_graph(score(part.replace('implicit="no"', 'non-controlling="yes"')))

    def test_midmeasure_meter_after_backup_rejected(self):
        body = note(1) + '<backup><duration>1</duration></backup><attributes><time><beats>3</beats><beat-type>4</beat-type></time></attributes>'
        with self.assertRaisesRegex(ScoreGraphError, 'Mid-measure'):
            to_graph(score(measure(1, body, meter=True)))

    def test_overlapping_independent_events_need_distinct_voices(self):
        body = note(4) + '<backup><duration>4</duration></backup>' + note(4, staff=2)
        with self.assertRaisesRegex(ScoreGraphError, 'distinct voice labels'):
            to_graph(score(measure(1, body, meter=True)))

    def test_gap_does_not_create_false_tie(self):
        body = note(1, extra='<tie type="start"/>') + '<forward><duration>1</duration></forward>' + note(1, extra='<tie type="stop"/>')
        g = to_graph(score(measure(1, body, meter=True)))
        self.assertEqual(relation(g, 'tie'), [])
        nodes(g,'note')[0]['pitch']['step'] = 'D'
        with self.assertRaisesRegex(ScoreGraphError, 'dangling tie'):
            from_graph(g)

    def test_partially_connected_tie_is_not_editable(self):
        body = note(1, extra='<tie type="stop"/><tie type="start"/>') + note(1, extra='<tie type="stop"/>')
        g = to_graph(score(measure(1, body, meter=True)))
        for n in nodes(g, 'note'):
            n['pitch']['step'] = 'D'
        with self.assertRaisesRegex(ScoreGraphError, 'dangling tie'):
            from_graph(g)

    def test_legacy_graph_roundtrip(self):
        fixture = Path(__file__).parent / 'fixtures' / 'v01-piano.graph.json'
        g = json.loads(fixture.read_text())
        self.assertEqual(from_graph(g), g['envelope']['xml'])
        nodes(g, 'note')[0]['pitch']['step'] = 'F'
        self.assertIn('<step>F</step>', from_graph(g))

    def test_diagnostics_cannot_be_edited(self):
        g = to_graph(score(measure(1, note(4), meter=True)))
        for field in ('warnings', 'unexpected'):
            altered = deepcopy(g)
            altered[field] = ['modified']
            with self.assertRaisesRegex(ScoreGraphError, 'metadata changed'):
                from_graph(altered)


if __name__ == '__main__':
    unittest.main()

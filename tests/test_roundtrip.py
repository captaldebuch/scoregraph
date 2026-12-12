from copy import deepcopy
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from xml.etree import ElementTree as ET

from scoregraph import ScoreGraphError, from_graph, to_graph

HERE = Path(__file__).resolve().parents[1]
FOUR = (HERE / "examples/piano-4-4.musicxml").read_text(encoding="utf-8")
TWELVE = (HERE / "examples/piano-12-8.musicxml").read_text(encoding="utf-8")

def nodes(g, kind):
    return [n for n in g["nodes"] if n["type"] == kind]

def events(g):
    return {n["id"]: n for n in g["nodes"] if n["type"] in ("note", "rest")}

def relation(g, kind):
    return [(e["source"], e["target"]) for e in g["edges"] if e["type"] == kind]

class ScoreGraphTests(unittest.TestCase):
    def test_exact_unedited_roundtrips(self):
        for xml in (FOUR, TWELVE):
            self.assertEqual(from_graph(to_graph(xml)), xml)

    def test_pickup_grace_chord_rests_and_cursor(self):
        g = to_graph(FOUR)
        e = events(g)
        self.assertEqual([m["onset_q"] for m in nodes(g, "measure")], ["0","1","5"])
        self.assertTrue(nodes(g, "measure")[2]["new_page"])
        self.assertTrue(e["p0:m0:e0"]["grace"])
        self.assertEqual(e["p0:m0:e0"]["duration_q"], "0")
        self.assertEqual(e["p0:m1:e1"]["offset_q"], e["p0:m1:e2"]["offset_q"])
        self.assertEqual(e["p0:m1:e3"]["type"], "rest")
        self.assertEqual(e["p0:m1:e4"]["offset_q"], "0")
        self.assertEqual(e["p0:m1:e5"]["offset_q"], "3")
        self.assertEqual(len(nodes(g, "voice")), 2)
        self.assertIn(("p0:m1:e4", "p0:m1:e2"), relation(g, "overlaps"))
        self.assertIn(("p0:m0:e1", "p0:m1:e0"), relation(g, "tie"))
        self.assertIn(("p0:m1:e0", "p0:m1:e1"), relation(g, "next_in_voice"))
        self.assertIn(("p0:m1:e2", "onset:2"), relation(g, "at_onset"))
        self.assertNotIn(("p0:m0:e0", "onset:0"), relation(g, "at_onset"))
        self.assertEqual(relation(to_graph(FOUR, False), "overlaps"), [])

    def test_fractional_tuplets_and_compound_meter(self):
        g = to_graph(TWELVE)
        e = nodes(g, "note")
        self.assertEqual([n["onset_q"] for n in e], ["0","1/3","2/3"])
        self.assertEqual([n["duration_q"] for n in e], ["1/3"]*3)
        self.assertEqual([n["offset_q"] for n in nodes(g, "beat")], ["0","3/2","3","9/2"])
        self.assertEqual(nodes(g,"measure")[0]["length_q"], "6")

    def test_pitch_change_keeps_notation_and_rhythm(self):
        g = to_graph(FOUR)
        target = events(g)["p0:m1:e1"]
        target["pitch"] = {"step":"F","alter":"-1/2","octave":5}
        new = from_graph(g)
        root = ET.fromstring(new)
        self.assertEqual(root.findtext(".//direction/direction-type/words"), "Synthetic test")
        result = events(to_graph(new))["p0:m1:e1"]
        self.assertEqual(result["pitch"], target["pitch"])
        self.assertEqual(result["duration_q"], "1")
        self.assertEqual(relation(g, "tie"), relation(to_graph(new), "tie"))

    def test_tied_pitch_requires_both_segments(self):
        g = to_graph(FOUR)
        events(g)["p0:m0:e1"]["pitch"]["step"] = "D"
        with self.assertRaisesRegex(ScoreGraphError, "split a tie"):
            from_graph(g)
        events(g)["p0:m1:e0"]["pitch"]["step"] = "D"
        self.assertEqual(relation(to_graph(from_graph(g)), "tie"), relation(g,"tie"))

    def test_reject_other_graph_changes(self):
        g = to_graph(TWELVE)
        weak = deepcopy(g)
        nodes(weak, "note")[0]["duration_q"] = "3"
        with self.assertRaisesRegex(ScoreGraphError, "pitch edits"):
            from_graph(weak)
        weak = deepcopy(g)
        weak["edges"].pop()
        with self.assertRaisesRegex(ScoreGraphError, "edges changed"):
            from_graph(weak)
        weak = deepcopy(g)
        weak["envelope"]["xml"] += "\n"
        with self.assertRaisesRegex(ScoreGraphError, "hash mismatch"):
            from_graph(weak)

    def test_envelope_required_and_internal_entities_rejected(self):
        g = to_graph(FOUR)
        del g["envelope"]
        with self.assertRaisesRegex(ScoreGraphError, "envelope"):
            from_graph(g)
        with self.assertRaisesRegex(ScoreGraphError, "entity"):
            to_graph('<!DOCTYPE score-partwise [<!ENTITY x "x">]><score-partwise/>')

    def test_cli_mxl_roundtrip_and_unsupported_edit_exit(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            mxl, graph, out = d/"in.mxl", d/"out.json", d/"back.musicxml"
            with zipfile.ZipFile(mxl, "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr("META-INF/container.xml", '<container><rootfiles><rootfile full-path="scores/test.musicxml" media-type="application/vnd.recordare.musicxml+xml"/></rootfiles></container>')
                z.writestr("scores/test.musicxml", TWELVE)
            def cli(*args):
                return subprocess.run([sys.executable, "-m", "scoregraph", *map(str,args)],
                                      cwd=HERE, capture_output=True, text=True)
            result = cli("to-graph",mxl,graph)
            self.assertEqual(result.returncode,0,result.stderr)
            result = cli("to-score",graph,out)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(out.read_bytes(),TWELVE.encode())
            g = json.loads(graph.read_text())
            nodes(g,"note")[0]["duration_q"] = "3"
            graph.write_text(json.dumps(g))
            result = cli("to-score",graph,d/"invalid.musicxml")
            self.assertEqual(result.returncode,2,result.stderr)
            self.assertFalse((d/"invalid.musicxml").exists())

if __name__ == "__main__":
    unittest.main()

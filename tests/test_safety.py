import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

from scoregraph import ScoreGraphError, load_musicxml, to_graph
from test_roundtrip import HERE, TWELVE


class SafetyTests(unittest.TestCase):
    def test_existing_output_requires_force(self):
        with tempfile.TemporaryDirectory() as d:
            source, out = Path(d)/'in.xml', Path(d)/'out.json'
            source.write_text(TWELVE)
            out.write_text('keep me')
            args = [sys.executable, '-m', 'scoregraph', 'to-graph', str(source), str(out)]
            result = subprocess.run(args, cwd=HERE, capture_output=True)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(out.read_text(), 'keep me')
            result = subprocess.run(args+['--force'], cwd=HERE, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(list(Path(d).glob('.scoregraph-*')), [])

    def test_same_file_hardlink_and_symlink_refused_even_with_force(self):
        with tempfile.TemporaryDirectory() as d:
            source = Path(d)/'in.xml'
            source.write_text(TWELVE)
            hard, sym = Path(d)/'hard.xml', Path(d)/'sym.xml'
            os.link(source, hard)
            sym.symlink_to(source)
            for out in (source, hard, sym):
                result = subprocess.run([sys.executable, '-m', 'scoregraph', 'to-graph',
                                         str(source), str(out), '--force'], cwd=HERE, capture_output=True)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(source.read_text(), TWELVE)

    def test_mxl_traversal_rejected_without_extraction(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'bad.mxl'
            for name in ('../score.xml', '/score.xml', 'a\\score.xml'):
                with zipfile.ZipFile(p, 'w') as z:
                    z.writestr('META-INF/container.xml', f'<container><rootfile full-path="{name}"/></container>')
                with self.assertRaisesRegex(ScoreGraphError, 'rootfile path'):
                    load_musicxml(p)

    def test_external_entity_and_oversized_xml_refused(self):
        with self.assertRaisesRegex(ScoreGraphError, 'entity'):
            to_graph('<!DOCTYPE score-partwise [<!ENTITY x SYSTEM "file:///etc/passwd">]><score-partwise>&x;</score-partwise>')
        with self.assertRaisesRegex(ScoreGraphError, 'input size'):
            to_graph(' ' * (16 * 1024 * 1024 + 1))

    def test_regular_external_musicxml_doctype_is_preserved(self):
        xml = '<!DOCTYPE score-partwise SYSTEM "https://www.musicxml.org/dtds/partwise.dtd">' + TWELVE[TWELVE.index('<score-partwise'):]
        from scoregraph import from_graph
        self.assertEqual(from_graph(to_graph(xml)), xml)


if __name__ == '__main__':
    unittest.main()

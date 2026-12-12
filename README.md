# ScoreGraph

**Version 0.2.0 · Python 3.10+ · MIT · ANR MELODY**

ScoreGraph is a standalone, dependency-free library and CLI for converting
MusicXML and compressed MXL into typed JSON score graphs, with exact rational
timing and preservation-aware pitch editing. It is developed within the
**MELODY project (ANR-25-TSIA-0012)**. It is separate from MELODY's graph/style-transfer
pilot and musicological reasoning experiment. No model or training is required.

## Quick start

From this repository (no installation or network needed):

```sh
python3 -m scoregraph to-graph examples/piano-4-4.musicxml piano.json
python3 -m scoregraph to-score piano.json piano-roundtrip.musicxml
cmp examples/piano-4-4.musicxml piano-roundtrip.musicxml
python3 -m unittest discover -s tests -v
```

Alternatively, `python3 -m pip install .` installs the `scoregraph` command.
Existing output files are refused unless `--force` is supplied. Input paths,
symlinks and hard links to the input cannot be overwritten even with `--force`.
Writes publish complete files only. MXL output is uncompressed MusicXML: the
embedded XML is preserved, not the ZIP container, images or other archive resources.
Use `--no-overlap` when overlapping-note edges are unnecessary or too numerous.

```python
from scoregraph import load_musicxml, to_graph, from_graph

graph = to_graph(load_musicxml("examples/piano-12-8.musicxml"))
note = next(n for n in graph["nodes"] if n["type"] == "note")
note["pitch"] = {"step": "F", "alter": "1/2", "octave": 5}
xml = from_graph(graph)
```

## Graph contract: scoregraph/0.2

`nodes` and `edges` are ordered lists. Nodes have `id` and `type`; edges have
`type`, `source`, `target`. Times are rational strings in quarter-note units,
such as `"0"`, `"1/3"` or `"3/2"`. Offsets describe the written score, without
unfolding repeats. Pitches are written pitches; transposing-instrument metadata
remains in the source envelope, not in a sounding-pitch normalization.

| Node | Meaning |
| --- | --- |
| part | MusicXML part and original identifier |
| measure | Ordered bar; source label, shared onset/length, local extent and nominal meter length |
| voice | Part-scoped MusicXML voice label, independent of staff |
| beat | Visible-meter group clipped to the measure length; no inferred upbeat position |
| note, rest | Rational onset/offset/duration, staff, voice, chord/grace flags, pitch and tie marks |
| onset | Common absolute onset of one or more sounding notes |

Relations cover containment, voice membership, principal-event succession,
metrical membership, shared onsets, contiguous same-pitch ties and strictly
later overlapping notes in distinct voices. Grace notes have zero duration.
Chord members share their principal onset and can cross staves within a voice.
Simultaneous attacks use an onset node instead of duplicate pairwise overlap edges.

### Measure alignment and diagnostics

Parts must have equal ordered measure labels and counts. Corresponding bars
share a timeline based on the maximum local bar length. The importer refuses
missing/mismatched bars, different part meters and non-controlling measures.
It does not infer a missing bar from numbering or align different editions.

Implicit bars and short initial bars use their actual extent. Short final bars
also use their extent. Ordinary underfull interior bars retain the nominal
meter length. These are explicit importer policies, not a reconstruction of
editorial intent. `warnings` reports every local bar extended for alignment and
every underfull ordinary bar padded to its meter. Inspect these before analysis.
An empty implicit bar can inherit a positive span from another part; an entirely
empty zero-length column is rejected. Event offsets are never right-shifted to
guess a missing pickup rest. `source_length_q` records the local policy length,
`extent_q` the furthest encoded cursor/event, and `length_q` the shared duration.

Staff is recorded on each event. Cross-staff succession and ties remain in one
voice; independent overlapping principal events must have distinct voice labels.
The importer rejects ambiguous reused labels instead of inventing new voices.

## Preservation and editing

`envelope.xml` retains the UTF-8 source XML plus its SHA-256 checksum. Unedited
graphs return exactly those XML bytes. **This is source preservation, not proof
that the graph completely represents the score.** Export still requires the
envelope: it cannot synthesize a score from graph nodes alone.

Only pitch edits are supported. Rhythm, topology, metadata and diagnostics edits
are rejected. Edit all connected tie segments consistently; incomplete ties
cannot be safely pitch-edited. Edits use A-G, octave 0-9 and alter in [-4, 4],
representable with at most two decimal places. Edited XML is reserialized,
may lose its external DOCTYPE and removes the changed note's explicit accidental
so notation software can recalculate it. Other source elements remain in the XML.

Version 0.1 graphs remain exportable using their original staff-scoped voice
and per-part timing semantics. To migrate, export the old graph to MusicXML,
then import that XML with v0.2; manually changing the schema string is invalid.
The legacy fixture in `tests/fixtures/` covers unchanged and edited export.

## Evidence and limits

The 12 December 2026 run passed 26 regression/safety tests. A fixed convenience
sample of 26 real score files yielded 25 successful graph imports and exact XML
round trips; one quartet with differing part meters was explicitly rejected.
Six DCML Mozart movements matched all 8,366 non-grace pitched-note signatures
(measure index, offset, duration, staff, MIDI pitch) against native note tables.
All 1,276 harmony anchor coordinates were within their graph measures.

See [evaluation protocol and results](evaluation/README.md), the
[technical report](paper/technical-report.md) and [roadmap](ROADMAP.md).
The corpus check does not validate analytical labels, grace timing, spelling,
voice/tie equivalence, visual engraving, repeat playback or edited real editions.
The supplied examples and regression fixtures are synthetic and MIT-licensed.
No external corpus score or annotation payload is distributed in this repository.

Unsupported: score-timewise, unpitched notes, arbitrary rhythm edits, graph-native
writing, internal DTDs/entities, mid-measure meter changes, independent staff
meters and polymetric alignment. Standard external MusicXML DOCTYPE declarations
are stripped for parsing and never fetched. Input XML is bounded to 16 MiB,
events to 40,000 and overlap edges to 120,000. See [security](SECURITY.md).

A graph envelope includes the complete source work and its metadata. Its rights
remain those of the source; the library's MIT license does not relicense scores.
DCML material in the local evaluation remains under its CC BY-NC-SA 4.0 terms.

## Project and citation

Repository: <https://github.com/captaldebuch/scoregraph>. Citation metadata is in
[CITATION.cff](CITATION.cff). The [MELODY technical report](paper/technical-report.md) was submitted
to HAL as [hal-05906501v1](https://hal.science/hal-05906501) on 12 December 2026
and is awaiting moderation. See [deposit status](paper/DEPOSIT.md).

For a bug report, provide a minimal synthetic example,
expected timing and version; do not attach restricted editions or credentials.

This work was supported by the French National Research Agency (ANR) through
MELODY (ANR-25-TSIA-0012). Institutional support: Sorbonne Université, Sorbonne
University Abu Dhabi, SCAI, SAFIR and IReMus (UMR 8223).

Format reference: [W3C MusicXML 4.0](https://www.w3.org/2021/06/musicxml40/).

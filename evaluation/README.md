# Real-edition validation — 12 December 2026

## Method

Run `python3 evaluation/validate_corpus.py --root /path/to/MELODY-LAB --output results.json`.
The root supplies locally held corpus files at the relative paths in `manifest.json`.
No external corpus scores, annotations or graph envelopes are shipped with the code.
Inputs and DCML tables are hash-checked before processing. Python 3.14.7 was used.
All graph runs include overlap edges. Each attempted record is retained, including
unsupported inputs. `status` means import plus unchanged XML round trip; DCML
semantic comparisons are separately named fields, not implied by that status.

Selection was frozen before the run: the first ten lexicographically sorted paths
in each local OpenScore quartet and ASAP MusicXML collection, plus the first six
available Mozart movement IDs in the staged DCML collection. This is a convenience
sample, not a random sample or a corpus-wide success-rate estimate.

The native DCML Mozart revision is `ad4a9dfa3a08b70b8af637572640a3819c5878e2`.
The inputs are existing Forge MusicXML derivatives, identified by SHA-256;
this run did not regenerate them from MuseScore. Native note and harmony TSV
hashes are pinned in the manifest. Attribution: Hentschel, Neuwirth and Rohrmeier,
*The Annotated Mozart Sonatas: Score, Harmony, and Cadence* (2021),
[doi:10.5334/tismir.63](https://doi.org/10.5334/tismir.63). Source terms: CC BY-NC-SA 4.0.
OpenScore and ASAP inputs are read locally; this report does not relicense them.

## Results

| Collection | Attempted | Imported + exact XML return | Native note signature match |
| --- | ---: | ---: | --- |
| OpenScore quartets | 10 | 9 | Not measured |
| ASAP | 10 | 10 | Not measured |
| DCML Mozart | 6 | 6 | 6/6 |
| Total | 26 | 25 | 6/6 eligible comparisons |

OpenScore-06 was rejected with `Different part meters are unsupported; align the
edition first`. It remains in the denominator and manifest. Alignment/padding
warnings for successful cases remain in `results.json`; success does not waive them.

DCML comparison counts the multiset of non-grace pitched notes, independently
using native `mc`, `4*mc_onset`, `4*duration`, staff and MIDI pitch. The graph uses
ordered measure index, rational offset/duration, event staff and spelled-pitch-to-MIDI
conversion. All 8,366 signatures match, with no missing or extra events. The 1,276
native harmony anchors have valid measure indices and offsets within graph bars.

These checks do **not** validate harmonic interpretation, pitch spelling,
voice/tie mapping, grace timing, absolute positions across padding, repeats,
visual engraving or pitch-edited real editions. Exact XML return uses the retained
envelope and cannot independently validate extraction. Only the six native-table
comparisons provide an external event-level reference, and those references share
the upstream notation source with the existing exports.

## Regression suite

`python3 -m unittest discover -s tests -v` passes 26 tests: the original eight,
13 edition/legacy/metadata cases and five input/output safety cases. Synthetic
fixtures exercise rational tuplets, backups, implicit/empty/unequal pickups,
short bars, cross-staff voice/chord/tie continuity, mismatched parts, polymeter,
dangling ties, legacy graphs, protected output paths and XML entity rejection.

The regression suite and this pilot are distinct evidence. A broader independent
parser/engraving audit remains on the roadmap.

# ScoreGraph roadmap

## 12 December 2026 — v0.2.0

Standalone software tool within ANR MELODY; maintain / P2. Distinct from the
MELODY-Graph style-transfer pilot and musicological CoT research. No change to
MELODY's training priorities or Forge/HARMONIA canonical ingestion contracts.

Completed: imported the supplied v0.1 source; reproduced its eight tests;
implemented shared measure alignment with diagnostics, part-scoped cross-staff
voices/chords/ties, strict ambiguous-input rejection, safe output writes and
legacy graph export. Expanded suite: 26 tests. Real-edition pilot: 25/26 XML
round trips; six DCML Mozart movements independently match 8,366 non-grace note
signatures and contain 1,276 in-range harmony anchors. One polymetric quartet
remains unsupported. The source archive SHA-256 is
`679a63e94c0bcc1a06ceafe2d38359b35e7c73aad011fdc54ece42813bfc7f44`.

## Next implementation gates

1. Review the pilot's padding/alignment warnings against the source editions;
   add independent absolute-onset and beat-position checks for pickups, split
   repeats and movement boundaries. Retain all failures and denominators.
2. Expand the pinned DCML validation beyond six movements; compare spelling,
   grace events, voice mapping and ties, and review harmony-label alignment with
   a musicologist. Note-table matching is not full annotation validation.
3. Evaluate real pitch edits using a second parser and rendered score review.
   Add a Forge adapter only after its provenance/loss-report contract is agreed.
4. Design graph-native writing separately: explicit notation grammar, divisions,
   bar filling, ties, tuplets, accidentals and unsupported-feature diagnostics.
   Require exact supported-event round trips before enabling rhythm edits.

## Publication gates

The short technical report credits MELODY and describes current evidence and
limitations. HAL submission/moderation status is recorded separately in
`paper/DEPOSIT.md`; repository availability is not a HAL publication claim.

A later software paper is conditional on research use, community adoption,
sustained maintenance and independent validation. A later empirical paper should
compare representation choices and failure modes across editions/parsers using a
broader frozen corpus. Neither is a submitted journal paper. See MELODY's central
publication roadmap for programme-level priority and venue rationale.

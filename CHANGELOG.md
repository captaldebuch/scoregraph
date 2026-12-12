# Changelog

## 0.2.0 — 2026-12-12

- Align corresponding part measures on a shared timeline and surface padding.
- Preserve voice identity across staves, including cross-staff chords and ties.
- Use actual short final-bar lengths; reject incompatible bar grids and meters.
- Match ties only at contiguous times; refuse edits to partially dangling ties.
- Preserve v0.1 graph export with its original extraction semantics.
- Refuse output overwrite by default; publish complete files atomically and
  reject symlink/hardlink aliases of the input.
- Add 18 tests to the original eight, a reproducible 26-file real-edition pilot,
  native DCML note-table checks and a short MELODY technical report.

## 0.1.0 — supplied archive

Initial MusicXML/MXL graph extraction, source-envelope round trips, pitch edits,
eight synthetic tests. Source archive retained by the user; no public-release
history is inferred from its version number.

# Release checks — 12 December 2026

- 26 regression tests pass locally on Python 3.11.9 and 3.14.7.
- GitHub Actions passed on Python 3.10, 3.12 and 3.14 for the initial source commit:
  https://github.com/captaldebuch/scoregraph/actions/runs/48988524155.
- Source archive and universal wheel build successfully. The wheel was installed
  without dependencies in a fresh temporary environment; both CLI directions
  run and the synthetic input/output XML bytes compare equal.
- The three-page technical report was rendered and all three pages visually checked.
- Only explicitly staged library files, synthetic fixtures, docs, report, hashes
  and aggregate validation results are published. No external scores, native
  annotations, private graph envelopes or MELODY portfolio documents are staged.
- Reviewed staged paths and file sizes; checked common credential/private-key
  patterns, credential-bearing URLs and personal absolute home paths. No matches.
  This is a bounded release check, not a penetration test or security certification.
- The repository uses a public GitHub noreply commit address. CI has read-only
  repository permissions and actions pinned to commit SHAs.
- HAL submission is pending sign-in, as recorded in `paper/DEPOSIT.md`.

To rebuild the PDF, install ReportLab in a documentation environment and run
`python3 paper/build_report.py`. ReportLab is not a runtime dependency of ScoreGraph.

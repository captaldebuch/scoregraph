# Security and source rights

ScoreGraph runs offline and does not execute score contents. Parsing rejects
internal DTD subsets/entities and does not fetch external MusicXML DTDs. MXL
members are read in memory, never extracted; absolute/traversal root paths are
refused. XML, event and overlap limits bound supported inputs. These controls
are not a sandbox or a guarantee against every resource-exhaustion input.

Use a separate process with OS time/memory limits for untrusted batch uploads.
Do not expose the library directly as an unauthenticated public upload service.

The CLI refuses existing outputs by default, uses a complete temporary file
before publishing output, and refuses input aliases even with --force.
Source-envelope SHA-256 detects accidental modification, not authenticity:
a caller who can replace both XML and checksum can produce a different graph.

Graphs contain the entire source score and its metadata. Share them only under
the source's permissions. Do not put credentials, private corpora or identifiable
annotations in bug reports. This release contains synthetic fixtures only;
corpus evaluation publishes file identities, checksums and aggregate diagnostics.

Report a vulnerability through the repository's private vulnerability reporting
feature if enabled; otherwise contact the maintainer through their public
GitHub profile without posting exploitable payloads or sensitive data publicly.

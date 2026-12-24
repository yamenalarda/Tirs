# Dictionary imports

M7 provides an admin-only CSV intake workflow. Use `template.csv` as the
header template; each data row represents one sense, and repeated lemmas are
grouped into a single entry.

Only upload material whose provenance and use conditions have been assessed
outside this repository. The import UI requires a registered CPA-scoped source
and separate entry-text and sense/definition license records. Imported content
is always pending expert review and is not automatically published.

CSV format, limits, validation, API endpoints, and lookup modes are documented
in [M7 Dictionary Import and Lookup](../../docs/M7_DICTIONARY_IMPORT_LOOKUP.md).
Do not commit third-party dictionary datasets unless redistribution is allowed.

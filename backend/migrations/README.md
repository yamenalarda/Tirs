# Database migrations

Tirs uses ordered SQL migrations in this directory. Migrations are applied explicitly;
the API does not change the database schema automatically at startup.

From the backend container, with `DATABASE_URL` configured:

```bash
python -m app.migrations
```

The runner records applied filenames in `schema_migrations` and skips them on later
runs. Each migration is applied in its own transaction. Back up any database containing
valuable research data before applying a new migration.

The initial schema is deliberately license-aware:

- Manuscript pages require a license record.
- Display and training eligibility require a verified license with the corresponding
  permission explicitly enabled.
- Line geometry stores both a baseline and a polygon.
- Dictionary entries retain source and license references; a word can have multiple
  candidate entries, with at most one selected candidate per token.
- Translation suggestions are marked as unreviewed by default and have explicit
  dictionary-source links.
- Training eligibility requires an expert approval record and a verified page license
  that explicitly permits training.

This migration creates metadata structures only. It does not upload, publish, or train
on manuscript images, and it does not add authenticated manuscript content.


## Migration 002 — read API indexes

`002_read_api_indexes.sql` adds indexes for reviewed transcription lookup,
annotation ordering, and dictionary-candidate retrieval. Existing databases
that already applied migration 001 should run the migration runner again:

```bash
python -m app.migrations
```


## Migration 003 — verified catalogue metadata and bibliography

`003_seed_verified_catalogue_and_bibliography.sql` adds four catalogue
metadata records for Christian Palestinian Aramaic manuscript witnesses listed
by syri.ac, plus a bibliographic record for the 2026 open-access volume
*Christian Palestinian Aramaic. New Perspectives on Language and Texts*.

The four manuscript records are catalogue references only. They do not contain
images, transcriptions, or permission to reproduce the underlying manuscripts.
The CC BY 4.0 license record is scoped only to the named 2026 publication and
does not apply to manuscript images or third-party material. Training permission
is deliberately not enabled.


## Migration 004 — accounts, roles, invitations, and audit

`004_auth_roles_and_audit.sql` adds researcher, expert, and administrator
accounts; active/pending/suspended account states; hashed opaque bearer sessions;
single-use, expiring invitations for expert and administrator accounts; and an
append-only audit event table. It creates no users or credentials.

Public researcher registration creates a pending account. An administrator
must activate it before sign-in is permitted. Elevated roles cannot be selected
through public registration; they are provisioned through an administrator
invitation. Invitation tokens are stored only as SHA-256 hashes and are shown
once in the API response for secure manual delivery.

The first administrator is bootstrapped explicitly from a trusted Codespaces
terminal after applying migration 004:

```bash
docker compose exec backend python -m app.admin_cli create-first-admin admin@example.org
```

The command prompts for the password without echoing it and refuses to create
another first administrator if one already exists. Keep the initial administrator
credentials private and use a strong, unique password.

Passwords are hashed with Argon2id through `pwdlib`. Session tokens are
cryptographically random, stored only as SHA-256 hashes, and expire after 30
minutes. Logout revokes the current session; suspending an account revokes all
its active sessions. The API does not store bearer tokens in the database.

Only administrators can manage account status, issue elevated-role invitations,
or read audit events. Experts do not receive administrator access. Audit events
cannot be updated, deleted, or truncated through ordinary SQL operations.
There are no transcription write/review endpoints yet; the role dependency
helpers are the required authorization boundary for those future endpoints.

**Operational limitation before public production:** configure HTTPS, an
edge/API rate limiter for registration and login, monitoring and backups, and
a verified email-delivery workflow before opening account creation to the
public internet. Invitation delivery is manual in this milestone; share
single-use tokens only through a secure channel.

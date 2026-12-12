# Schema migrations (Alembic)

cv-hub used `Base.metadata.create_all()` plus hand-run SQL until 2026-12. It now uses Alembic.
The one entry point is `app/migrate.py`:

| Where | Who migrates |
|---|---|
| Desktop build, docker-compose, local dev | the app, at startup (`MIGRATE_ON_STARTUP=true`, the default) |
| Kubernetes (`tiktuzki-gitops/charts/cv-hub`) | an Argo CD PreSync Job running `python -m app.migrate`; the app runs with `MIGRATE_ON_STARTUP=false` and refuses to start unless the database is at the latest revision |

`migrate()` takes a Postgres advisory lock (so two migrators can't race), turns SQLite foreign
keys off (batch migrations rebuild tables, and with foreign keys on, dropping the old table
cascade-deletes child rows), adopts pre-Alembic databases, then upgrades to head.

## Adding a migration

```bash
# against a scratch database at the current head, never a real one
DATABASE_URL=postgresql+psycopg://…/scratch python -m app.migrate
DATABASE_URL=postgresql+psycopg://…/scratch alembic revision --autogenerate --rev-id 0004 -m "what changes"
```

Then **read the generated file**. Autogenerate writes a column rename as drop + add, which loses
the data. Make it work on SQLite too: use `op.batch_alter_table(...)` for any column change.
Then run the tests:

```bash
pytest tests/                                   # SQLite
CVHUB_TEST_PG=postgresql+psycopg://postgres:postgres@localhost:5432/postgres pytest tests/
```

## Rules

- **Never edit a released revision** (0001 especially). Fix drift in a new one, so every
  database runs the fix.
- **Never run `alembic upgrade` against a real database.** It skips the lock and the adoption
  step. Use `python -m app.migrate`.
- **Running pods use the old code while the Job applies the new schema.** Make each change
  backward compatible: add a column, deploy, use it, and drop the old one in a later release.
- `tests/legacy/` holds the frozen pre-Alembic schemas. Don't regenerate them from the models.

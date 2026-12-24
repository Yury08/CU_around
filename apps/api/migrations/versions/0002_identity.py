"""Accounts and revocable sessions. No addresses in public identifiers."""

from alembic import op

revision = "0002_identity"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""CREATE TABLE accounts (
        id uuid PRIMARY KEY, subject text UNIQUE NOT NULL, demo boolean NOT NULL,
        email text, name text, degree text, course smallint, bio text NOT NULL DEFAULT '',
        visibility text NOT NULL DEFAULT 'event' CHECK (visibility IN ('event','students','hidden')),
        UNIQUE (demo,email),
        CHECK ((degree='bachelor' AND course BETWEEN 1 AND 3)
             OR (degree='master' AND course BETWEEN 1 AND 2)
             OR (degree IS NULL AND course IS NULL))
    )""")
    op.execute("""CREATE TABLE sessions (
        digest text PRIMARY KEY, account_id uuid NOT NULL REFERENCES accounts ON DELETE CASCADE,
        expires timestamptz NOT NULL DEFAULT now() + interval '12 hours'
    )""")
    op.execute("CREATE INDEX sessions_account ON sessions(account_id)")


def downgrade() -> None:
    op.execute("DROP TABLE sessions")
    op.execute("DROP TABLE accounts")

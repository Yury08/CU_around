"""Published events and administrative actions."""

from alembic import op

revision = "0003_events"
down_revision = "0002_identity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""CREATE TABLE events (
        id uuid PRIMARY KEY, demo boolean NOT NULL,
        title text NOT NULL, theme text NOT NULL, description text NOT NULL,
        min_size integer NOT NULL CHECK (min_size > 0),
        max_size integer NOT NULL CHECK (max_size >= min_size),
        recruitment_deadline timestamptz, published_at timestamptz NOT NULL DEFAULT now(),
        archived_at timestamptz
    )""")
    op.execute("""CREATE TABLE event_actions (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        event_id uuid NOT NULL REFERENCES events,
        actor_id uuid REFERENCES accounts ON DELETE SET NULL,
        action text NOT NULL CHECK (action IN ('publish','archive')),
        created_at timestamptz NOT NULL DEFAULT now()
    )""")
    op.execute("CREATE INDEX event_history ON event_actions(event_id,created_at)")


def downgrade() -> None:
    op.execute("DROP TABLE event_actions")
    op.execute("DROP TABLE events")

"""Event rules, search profiles and a read-only demo roster projection."""

from alembic import op

revision = "0004_discovery"
down_revision = "0003_events"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""ALTER TABLE events
        ALTER COLUMN published_at DROP NOT NULL,
        ADD COLUMN status text NOT NULL DEFAULT 'published'
            CHECK (status IN ('draft','published','cancelled')),
        ADD COLUMN organizer text NOT NULL DEFAULT '',
        ADD COLUMN category text NOT NULL DEFAULT '',
        ADD COLUMN format text NOT NULL DEFAULT '',
        ADD COLUMN restrictions text NOT NULL DEFAULT '',
        ADD COLUMN source_url text, ADD COLUMN registration_url text,
        ADD COLUMN external_id text NOT NULL DEFAULT '',
        ADD COLUMN origin text NOT NULL DEFAULT 'manual',
        ADD COLUMN participation text NOT NULL DEFAULT 'team'
            CHECK (participation IN ('team','individual')),
        ADD COLUMN starts_at timestamptz, ADD COLUMN ends_at timestamptz,
        ADD COLUMN registration_deadline timestamptz, ADD COLUMN checked_at timestamptz,
        ADD COLUMN recommended_roles text[] NOT NULL DEFAULT '{}',
        ADD COLUMN required_roles text[] NOT NULL DEFAULT '{}',
        ADD COLUMN mixed_courses boolean NOT NULL DEFAULT true,
        ADD COLUMN single_team boolean NOT NULL DEFAULT true,
        ADD CHECK (starts_at <= ends_at),
        ADD CHECK ((status = 'draft') = (published_at IS NULL))""")
    op.execute("""ALTER TABLE event_actions DROP CONSTRAINT event_actions_action_check,
        ADD CHECK (action IN ('create','publish','edit','cancel','archive'))""")
    op.execute("""CREATE INDEX events_catalog ON events
        (demo,status,recruitment_deadline,published_at DESC,id) WHERE archived_at IS NULL""")
    op.execute("""CREATE TABLE event_search_profiles (
        event_id uuid REFERENCES events ON DELETE CASCADE,
        account_id uuid REFERENCES accounts ON DELETE CASCADE,
        PRIMARY KEY (event_id,account_id),
        status text NOT NULL CHECK (status IN ('draft','active','paused','closed')),
        role text NOT NULL, additional_roles text[] NOT NULL DEFAULT '{}',
        skills text[] NOT NULL DEFAULT '{}', goal text NOT NULL DEFAULT '',
        hours smallint CHECK (hours BETWEEN 1 AND 168),
        description text NOT NULL DEFAULT '', portfolio text,
        updated_at timestamptz NOT NULL DEFAULT now(),
        CHECK (status <> 'active' OR length(trim(role)) > 0)
    )""")
    op.execute("CREATE INDEX searches_owner ON event_search_profiles(account_id)")
    op.execute("""CREATE INDEX searches_event ON event_search_profiles
        (event_id,status,updated_at DESC,account_id)""")
    # No member accounts, contact details or mutable team operations in P3.
    op.execute("""CREATE TABLE demo_recruitments (
        id uuid PRIMARY KEY, event_id uuid NOT NULL REFERENCES events ON DELETE CASCADE,
        name text NOT NULL, idea text NOT NULL, roles text[] NOT NULL,
        skills text[] NOT NULL, goal text NOT NULL, hours smallint,
        cohorts text[] NOT NULL, updated_at timestamptz NOT NULL DEFAULT now()
    )""")
    op.execute("CREATE INDEX demo_by_event ON demo_recruitments(event_id)")
    op.execute("""CREATE VIEW listed_events AS
        SELECT e.*, (status='published' AND participation='team'
            AND (recruitment_deadline IS NULL OR recruitment_deadline>statement_timestamp())
            AND (ends_at IS NULL OR ends_at>statement_timestamp())) AS recruitment_open
        FROM events e WHERE archived_at IS NULL""")
    op.execute("""CREATE VIEW visible_participants AS
        SELECT p.event_id, e.demo, p.account_id AS id, a.name, a.degree, a.course,
            p.role, p.additional_roles, p.skills, p.goal, p.hours, p.description,
            p.portfolio, p.updated_at
        FROM event_search_profiles p JOIN listed_events e ON e.id=p.event_id
        JOIN accounts a ON a.id=p.account_id AND a.demo=e.demo
        WHERE e.recruitment_open AND p.status='active' AND a.email IS NOT NULL
            AND a.name IS NOT NULL AND a.visibility IN ('students','event')""")
    op.execute("""CREATE VIEW visible_teams AS
        SELECT t.*, cardinality(t.cohorts) AS filled, e.max_size AS capacity,
            e.recruitment_deadline AS deadline, e.demo
        FROM demo_recruitments t JOIN listed_events e ON e.id=t.event_id
        WHERE e.demo AND e.recruitment_open AND cardinality(t.roles)>0
            AND cardinality(t.cohorts)<e.max_size""")


def downgrade() -> None:
    # Old schema cannot preserve drafts, cancellations or their audit trail.
    op.execute("""DO $$ BEGIN IF EXISTS (SELECT FROM event_actions
        WHERE action NOT IN ('publish','archive')) OR EXISTS (SELECT FROM events
        WHERE status <> 'published') THEN RAISE EXCEPTION 'Cannot discard event history';
        END IF; END $$""")
    op.execute("DROP VIEW visible_teams, visible_participants")
    op.execute("DROP VIEW listed_events")
    op.execute("DROP TABLE demo_recruitments, event_search_profiles")
    op.execute("DROP INDEX events_catalog")
    op.execute("""ALTER TABLE event_actions DROP CONSTRAINT event_actions_action_check,
        ADD CHECK (action IN ('publish','archive'))""")
    op.execute("""ALTER TABLE events ALTER COLUMN published_at SET NOT NULL,
        DROP COLUMN status, DROP COLUMN organizer, DROP COLUMN category,
        DROP COLUMN format, DROP COLUMN restrictions, DROP COLUMN source_url,
        DROP COLUMN registration_url, DROP COLUMN external_id, DROP COLUMN origin,
        DROP COLUMN participation, DROP COLUMN starts_at, DROP COLUMN ends_at,
        DROP COLUMN registration_deadline, DROP COLUMN checked_at,
        DROP COLUMN recommended_roles, DROP COLUMN required_roles,
        DROP COLUMN mixed_courses, DROP COLUMN single_team""")

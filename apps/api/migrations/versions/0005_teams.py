"""Event teams, active places and bilateral requests."""

from alembic import op

revision = "0005_teams"
down_revision = "0004_discovery"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""ALTER TABLE accounts ADD COLUMN username text,
        ADD COLUMN share boolean NOT NULL DEFAULT true""")
    op.execute("""CREATE TABLE teams (
        id uuid PRIMARY KEY, event_id uuid NOT NULL REFERENCES events ON DELETE CASCADE,
        UNIQUE (id,event_id), name text NOT NULL, idea text NOT NULL, goal text NOT NULL,
        description text NOT NULL DEFAULT '', skills text[] NOT NULL DEFAULT '{}',
        hours smallint CHECK(hours BETWEEN 1 AND 168), logo_url text, chat_url text,
        recruiting boolean NOT NULL DEFAULT true, archived boolean NOT NULL DEFAULT false,
        registered boolean NOT NULL DEFAULT false, needs_review boolean NOT NULL DEFAULT false,
        updated_at timestamptz NOT NULL DEFAULT now()
    )""")
    op.execute("CREATE INDEX teams_event ON teams(event_id,archived,updated_at DESC)")
    op.execute("""CREATE TABLE team_memberships (
        team_id uuid NOT NULL, event_id uuid NOT NULL,
        FOREIGN KEY(team_id,event_id) REFERENCES teams(id,event_id) ON DELETE CASCADE,
        account_id uuid NOT NULL REFERENCES accounts ON DELETE CASCADE,
        PRIMARY KEY (team_id,account_id), role text NOT NULL,
        captain boolean NOT NULL DEFAULT false, active boolean NOT NULL DEFAULT true,
        exclusive boolean NOT NULL, joined_at timestamptz NOT NULL DEFAULT now()
    )""")
    op.execute("""CREATE UNIQUE INDEX one_captain ON team_memberships(team_id)
        WHERE active AND captain""")
    op.execute("""CREATE UNIQUE INDEX one_team ON team_memberships(event_id,account_id)
        WHERE active AND exclusive""")
    op.execute("CREATE INDEX teams_owner ON team_memberships(account_id,event_id)")
    # All writers acquire the event row first. This guard also applies to direct inserts.
    op.execute("""CREATE FUNCTION check_team_capacity() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE capacity integer;
        BEGIN
            SELECT max_size,single_team INTO capacity,NEW.exclusive
                FROM events WHERE id=NEW.event_id FOR UPDATE;
            IF NEW.active AND (SELECT count(*) FROM team_memberships
                WHERE team_id=NEW.team_id AND active AND account_id<>NEW.account_id)>=capacity
            THEN RAISE EXCEPTION 'No places' USING ERRCODE='23514'; END IF;
            RETURN NEW;
        END $$""")
    op.execute("""CREATE TRIGGER membership_capacity BEFORE INSERT OR UPDATE OF active,team_id
        ON team_memberships FOR EACH ROW EXECUTE FUNCTION check_team_capacity()""")
    op.execute("""CREATE TABLE team_positions (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        team_id uuid NOT NULL REFERENCES teams ON DELETE CASCADE, role text NOT NULL
    )""")
    op.execute("CREATE INDEX positions_open ON team_positions(team_id,role)")
    op.execute("""CREATE TABLE team_requests (
        id uuid PRIMARY KEY, team_id uuid NOT NULL REFERENCES teams ON DELETE CASCADE,
        candidate_id uuid NOT NULL REFERENCES accounts ON DELETE CASCADE,
        role text NOT NULL, comment text NOT NULL DEFAULT '',
        direction text NOT NULL CHECK(direction IN ('application','invitation')),
        status text NOT NULL DEFAULT 'pending'
            CHECK(status IN ('pending','accepted','rejected','withdrawn','expired')),
        created_at timestamptz NOT NULL DEFAULT now()
    )""")
    op.execute("""CREATE UNIQUE INDEX pending_pair ON team_requests(team_id,candidate_id)
        WHERE status='pending'""")
    op.execute(
        "CREATE INDEX candidate_inbox ON team_requests(candidate_id,created_at DESC)"
    )
    op.execute("CREATE INDEX team_inbox ON team_requests(team_id,created_at DESC)")
    op.execute("DROP VIEW visible_teams")
    # Keep old fictional examples and their URLs across the P3 upgrade.
    op.execute("""INSERT INTO teams (id,event_id,name,idea,skills,goal,hours,updated_at)
        SELECT id,event_id,name,idea,skills,goal,hours,updated_at FROM demo_recruitments""")
    op.execute("""INSERT INTO team_positions(team_id,role)
        SELECT id,unnest(roles) FROM demo_recruitments""")
    op.execute("""WITH slots AS (
        SELECT gen_random_uuid() AS uid,d.id,d.event_id,c,n
        FROM demo_recruitments d JOIN events e ON e.id=d.event_id,
            unnest(d.cohorts) WITH ORDINALITY AS u(c,n)
        WHERE n<=e.max_size
    ), created AS (
        INSERT INTO accounts(id,subject,demo,email,name,degree,course)
        SELECT uid,CASE WHEN n=1 AND id='91af72c4-ceaa-58e5-ae7f-96bc15f86982'
            THEN 'demo:captain' ELSE 'fixture:'||uid END,true,uid||'@example.invalid','Участник '||n,
            split_part(c,':',1),split_part(c,':',2)::smallint FROM slots
        ON CONFLICT(subject) DO UPDATE SET
            name=coalesce(accounts.name,excluded.name),
            degree=coalesce(accounts.degree,excluded.degree),
            course=coalesce(accounts.course,excluded.course)
        RETURNING id,subject
    ) INSERT INTO team_memberships(team_id,event_id,account_id,role,captain)
        SELECT s.id,s.event_id,a.id,'Участник',n=1 FROM slots s JOIN created a
        ON s.uid=a.id OR (a.subject='demo:captain' AND n=1
            AND s.id='91af72c4-ceaa-58e5-ae7f-96bc15f86982')""")
    op.execute("DROP TABLE demo_recruitments")
    op.execute("""CREATE VIEW team_cards AS
        SELECT t.*,e.demo,e.title AS event_title,e.max_size AS capacity,
            e.min_size,e.required_roles,e.mixed_courses,e.single_team,e.registration_url,
            e.registration_deadline,e.recruitment_deadline AS deadline,
            e.status='published' AND e.archived_at IS NULL
                AND (e.ends_at IS NULL OR e.ends_at>statement_timestamp()) AS live,
            e.archived_at IS NOT NULL OR e.status='cancelled' AS event_archived,
            coalesce(l.recruitment_open,false) AS event_open,
            ARRAY(SELECT role FROM team_positions WHERE team_id=t.id ORDER BY id) AS roles,
            ARRAY(SELECT a.degree||':'||a.course FROM team_memberships m
                JOIN accounts a ON m.account_id=a.id WHERE m.team_id=t.id AND m.active
                AND a.visibility<>'hidden') AS cohorts,
            (SELECT count(*) FROM team_memberships WHERE team_id=t.id AND active) AS filled
        FROM teams t JOIN events e ON t.event_id=e.id LEFT JOIN listed_events l ON l.id=e.id""")
    op.execute("""CREATE VIEW visible_teams AS
        SELECT id,event_id,name,idea,roles,skills,goal,hours,cohorts,updated_at,
            filled,capacity,deadline,demo FROM team_cards
        WHERE NOT archived AND recruiting AND event_open
            AND cardinality(roles)>0 AND filled<capacity""")


def downgrade() -> None:
    op.execute("""DO $$ BEGIN IF EXISTS (SELECT FROM teams)
        OR EXISTS (SELECT FROM accounts WHERE username IS NOT NULL OR NOT share)
        THEN RAISE EXCEPTION 'Cannot discard teams or contacts'; END IF; END $$""")
    op.execute("DROP VIEW visible_teams")
    op.execute("DROP VIEW team_cards")
    op.execute("DROP TABLE team_requests,team_positions,team_memberships,teams")
    op.execute("DROP FUNCTION check_team_capacity()")
    op.execute("ALTER TABLE accounts DROP COLUMN username,DROP COLUMN share")
    op.execute("""CREATE TABLE demo_recruitments (
        id uuid PRIMARY KEY, event_id uuid NOT NULL REFERENCES events ON DELETE CASCADE,
        name text NOT NULL, idea text NOT NULL, roles text[] NOT NULL,
        skills text[] NOT NULL, goal text NOT NULL, hours smallint,
        cohorts text[] NOT NULL, updated_at timestamptz NOT NULL DEFAULT now()
    )""")
    op.execute("CREATE INDEX demo_by_event ON demo_recruitments(event_id)")
    op.execute("""CREATE VIEW visible_teams AS
        SELECT t.*, cardinality(t.cohorts) AS filled, e.max_size AS capacity,
            e.recruitment_deadline AS deadline, e.demo
        FROM demo_recruitments t JOIN listed_events e ON e.id=t.event_id
        WHERE e.demo AND e.recruitment_open AND cardinality(t.roles)>0
            AND cardinality(t.cohorts)<e.max_size""")

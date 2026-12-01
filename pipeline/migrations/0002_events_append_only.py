from django.db import migrations

FORWARD = """
CREATE OR REPLACE FUNCTION forbid_event_changes() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION USING MESSAGE = 'application events are append-only: ' || TG_OP || ' is not allowed';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER application_events_no_update_delete
BEFORE UPDATE OR DELETE ON pipeline_applicationevent
FOR EACH ROW EXECUTE FUNCTION forbid_event_changes();

CREATE TRIGGER application_events_no_truncate
BEFORE TRUNCATE ON pipeline_applicationevent
FOR EACH STATEMENT EXECUTE FUNCTION forbid_event_changes();

CREATE OR REPLACE FUNCTION require_interviewer_role() RETURNS trigger AS $$
BEGIN
    IF (SELECT role FROM accounts_user WHERE id = NEW.interviewer_id) IS DISTINCT FROM 'interviewer' THEN
        RAISE EXCEPTION USING MESSAGE = 'only users with the interviewer role can be assigned';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER assignment_interviewer_only
BEFORE INSERT OR UPDATE ON pipeline_interviewassignment
FOR EACH ROW EXECUTE FUNCTION require_interviewer_role();
"""

REVERSE = """
DROP TRIGGER IF EXISTS assignment_interviewer_only ON pipeline_interviewassignment;
DROP FUNCTION IF EXISTS require_interviewer_role();
DROP TRIGGER IF EXISTS application_events_no_truncate ON pipeline_applicationevent;
DROP TRIGGER IF EXISTS application_events_no_update_delete ON pipeline_applicationevent;
DROP FUNCTION IF EXISTS forbid_event_changes();
"""


class Migration(migrations.Migration):
    dependencies = [("pipeline", "0001_initial")]
    operations = [migrations.RunSQL(FORWARD, REVERSE)]

-- Add Bus 2.0 to the existing private preview. Run as the schema owner in a transaction.
SET LOCAL search_path TO sjce_ride;
CREATE TABLE sjce_ride.service_days(
 day TEXT PRIMARY KEY, label TEXT NOT NULL, college TEXT, home TEXT, reporting TEXT, closed INTEGER NOT NULL);
CREATE TABLE sjce_ride.bus_plans(
 bus TEXT PRIMARY KEY, route TEXT UNIQUE, capacity INTEGER NOT NULL, bay TEXT, lat DOUBLE PRECISION, lon DOUBLE PRECISION);
CREATE TABLE sjce_ride.pass_profiles(
 uid TEXT PRIMARY KEY REFERENCES users, department TEXT, batch TEXT, valid_until TEXT, photo TEXT);
CREATE TABLE sjce_ride.pass_suspensions(
 uid TEXT PRIMARY KEY REFERENCES users);
CREATE TABLE sjce_ride.late_runs(
 trip BIGINT PRIMARY KEY REFERENCES trips, expected BIGINT NOT NULL, actual BIGINT,
 approved TEXT REFERENCES administrators, reason TEXT);
CREATE TABLE sjce_ride.hold_checks(
 hold BIGINT PRIMARY KEY REFERENCES holds ON DELETE CASCADE, method TEXT, stamp BIGINT);
CREATE TABLE sjce_ride.push_devices(
 endpoint TEXT PRIMARY KEY, uid TEXT REFERENCES users, session_hash TEXT, subscription TEXT);

CREATE TABLE sjce_ride.stop_changes(
 report BIGINT PRIMARY KEY REFERENCES reports(id), uid TEXT NOT NULL REFERENCES users(id),
 base_route TEXT NOT NULL, base_stop TEXT NOT NULL, new_route TEXT NOT NULL, new_stop TEXT NOT NULL,
 start_day TEXT NOT NULL, end_day TEXT NOT NULL,
 decision TEXT NOT NULL DEFAULT 'Pending' CHECK(decision IN ('Pending','Approved','Declined')),
 CHECK(start_day<=end_day));
CREATE INDEX IF NOT EXISTS rider_changes ON stop_changes(uid,decision,start_day,end_day);

DO $preview$
DECLARE
  tbl text;
BEGIN
  FOREACH tbl IN ARRAY ARRAY['service_days', 'bus_plans', 'pass_profiles', 'pass_suspensions', 'late_runs', 'hold_checks', 'push_devices', 'stop_changes']
  LOOP
    EXECUTE format('ALTER TABLE sjce_ride.%I ENABLE ROW LEVEL SECURITY', tbl);
    EXECUTE format('REVOKE ALL ON TABLE sjce_ride.%I FROM PUBLIC, anon, authenticated', tbl);
    EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE sjce_ride.%I TO sjce_preview_app', tbl);
    EXECUTE format('CREATE POLICY preview_backend ON sjce_ride.%I FOR ALL TO sjce_preview_app USING (true) WITH CHECK (true)', tbl);
  END LOOP;
END $preview$;

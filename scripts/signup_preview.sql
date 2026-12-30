CREATE TABLE sjce_ride.signup_roster (
  uid TEXT PRIMARY KEY,
  role TEXT NOT NULL CHECK(role IN ('student','teacher','driver')),
  phone TEXT NOT NULL,
  name TEXT NOT NULL,
  route TEXT,
  stop TEXT,
  bus TEXT,
  test_only INTEGER NOT NULL DEFAULT 0 CHECK(test_only IN (0,1)),
  challenge TEXT,
  code_hash TEXT,
  sent_at BIGINT NOT NULL DEFAULT 0,
  expires BIGINT NOT NULL DEFAULT 0,
  attempts INTEGER NOT NULL DEFAULT 0,
  proof TEXT,
  language TEXT CHECK(language IN ('ta','en')),
  registered_at BIGINT
);
ALTER TABLE sjce_ride.signup_roster ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE sjce_ride.signup_roster FROM PUBLIC, anon, authenticated;
GRANT SELECT, UPDATE ON TABLE sjce_ride.signup_roster TO sjce_preview_app;
CREATE POLICY signup_read ON sjce_ride.signup_roster FOR SELECT TO sjce_preview_app USING (true);
CREATE POLICY signup_update ON sjce_ride.signup_roster FOR UPDATE TO sjce_preview_app
  USING (test_only=1 AND registered_at IS NULL) WITH CHECK (test_only=1);

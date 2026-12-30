PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS users(
 id TEXT PRIMARY KEY, role TEXT NOT NULL, name TEXT NOT NULL, hash TEXT NOT NULL,
 route TEXT, stop TEXT, buses TEXT DEFAULT '', email TEXT UNIQUE, active INTEGER DEFAULT 1,
 prefs TEXT DEFAULT '{"enabled":true,"stops":2,"minutes":5,"vibrate":true,"days":[0,1,2,3,4,5,6]}');
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, uid TEXT REFERENCES users, expires INTEGER, created INTEGER, ip TEXT DEFAULT '', device TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS codes(email TEXT PRIMARY KEY, digest TEXT, expires INTEGER, attempts INTEGER);
CREATE TABLE IF NOT EXISTS trips(
 id INTEGER PRIMARY KEY, driver TEXT REFERENCES users, day TEXT, direction TEXT, slot TEXT, bus TEXT,
 path TEXT, idx INTEGER DEFAULT 0, phase TEXT DEFAULT 'moving', started INTEGER,
 arrived INTEGER, deadline INTEGER, ended INTEGER, capacity TEXT DEFAULT 'Not reported',
 lat REAL, lon REAL, gps INTEGER, gps_ts REAL, accuracy REAL, updated INTEGER);
CREATE UNIQUE INDEX IF NOT EXISTS driver_busy ON trips(driver) WHERE ended IS NULL;
CREATE UNIQUE INDEX IF NOT EXISTS bus_busy ON trips(bus) WHERE ended IS NULL;
CREATE TABLE IF NOT EXISTS claims(day TEXT, direction TEXT, slot TEXT, route TEXT, trip INTEGER REFERENCES trips,
 PRIMARY KEY(day,direction,slot,route));
CREATE TABLE IF NOT EXISTS holds(
 id INTEGER PRIMARY KEY, day TEXT, direction TEXT, uid TEXT REFERENCES users, route TEXT, stop TEXT,
 status TEXT, stamp INTEGER, trip INTEGER REFERENCES trips, UNIQUE(day,direction,uid));
CREATE TABLE IF NOT EXISTS messages(
 id INTEGER PRIMARY KEY, uid TEXT REFERENCES users, created INTEGER, body TEXT, kind TEXT, seen INTEGER DEFAULT 0,
 dedup TEXT, UNIQUE(uid,dedup));
CREATE INDEX IF NOT EXISTS inbox ON messages(uid,id);
CREATE TABLE IF NOT EXISTS reports(id INTEGER PRIMARY KEY, uid TEXT REFERENCES users, trip INTEGER REFERENCES trips,
 created INTEGER, kind TEXT, details TEXT, lat REAL, lon REAL, delivery TEXT DEFAULT 'Report received');
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, trip INTEGER REFERENCES trips, stamp INTEGER, stop TEXT, action TEXT);

CREATE TABLE IF NOT EXISTS administrators(
 uid TEXT PRIMARY KEY REFERENCES users, scope TEXT NOT NULL, secret TEXT, last_code INTEGER DEFAULT -1);
CREATE TABLE IF NOT EXISTS case_state(
 report INTEGER PRIMARY KEY REFERENCES reports, status TEXT DEFAULT 'New', urgent INTEGER DEFAULT 0,
 minutes INTEGER, bus TEXT, revision INTEGER DEFAULT 0, replacement TEXT, backup TEXT REFERENCES users,
 verified_by TEXT REFERENCES administrators, verified_at INTEGER);
CREATE UNIQUE INDEX IF NOT EXISTS reserved_bus ON case_state(replacement) WHERE status='Dispatched';
CREATE UNIQUE INDEX IF NOT EXISTS reserved_driver ON case_state(backup) WHERE status='Dispatched';
CREATE TABLE IF NOT EXISTS office_log(
 id INTEGER PRIMARY KEY, created INTEGER NOT NULL, admin TEXT REFERENCES administrators,
 report INTEGER REFERENCES reports, action TEXT NOT NULL, details TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS case_activity ON office_log(report,id);

CREATE TABLE IF NOT EXISTS transport_network (
 id INTEGER PRIMARY KEY CHECK(id=1), config TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS activations (
 token TEXT PRIMARY KEY, uid TEXT UNIQUE NOT NULL REFERENCES users(id), expires INTEGER NOT NULL);

CREATE TABLE IF NOT EXISTS security_log(
 id INTEGER PRIMARY KEY, created INTEGER NOT NULL, severity TEXT NOT NULL,
 event TEXT NOT NULL, actor TEXT DEFAULT '', ip TEXT DEFAULT '',
 target TEXT DEFAULT '', details TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS security_created ON security_log(created);
CREATE TABLE IF NOT EXISTS auth_attempts(
 key TEXT PRIMARY KEY, count INTEGER NOT NULL DEFAULT 0,
 locked_until INTEGER NOT NULL DEFAULT 0, updated INTEGER NOT NULL);

CREATE TABLE IF NOT EXISTS service_days(
 day TEXT PRIMARY KEY, label TEXT NOT NULL, college TEXT, home TEXT, reporting TEXT, closed INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS bus_plans(
 bus TEXT PRIMARY KEY, route TEXT UNIQUE, capacity INTEGER NOT NULL, bay TEXT, lat REAL, lon REAL);
CREATE TABLE IF NOT EXISTS pass_profiles(
 uid TEXT PRIMARY KEY REFERENCES users, department TEXT, batch TEXT, valid_until TEXT, photo TEXT);
CREATE TABLE IF NOT EXISTS pass_suspensions(
 uid TEXT PRIMARY KEY REFERENCES users);
CREATE TABLE IF NOT EXISTS late_runs(
 trip INTEGER PRIMARY KEY REFERENCES trips, expected BIGINT NOT NULL, actual BIGINT,
 approved TEXT REFERENCES administrators, reason TEXT);
CREATE TABLE IF NOT EXISTS hold_checks(
 hold INTEGER PRIMARY KEY REFERENCES holds ON DELETE CASCADE, method TEXT, stamp BIGINT);
CREATE TABLE IF NOT EXISTS push_devices(
 endpoint TEXT PRIMARY KEY, uid TEXT REFERENCES users, session_hash TEXT, subscription TEXT);

CREATE TABLE IF NOT EXISTS stop_changes(
 report INTEGER PRIMARY KEY REFERENCES reports(id), uid TEXT NOT NULL REFERENCES users(id),
 base_route TEXT NOT NULL, base_stop TEXT NOT NULL, new_route TEXT NOT NULL, new_stop TEXT NOT NULL,
 start_day TEXT NOT NULL, end_day TEXT NOT NULL,
 decision TEXT NOT NULL DEFAULT 'Pending' CHECK(decision IN ('Pending','Approved','Declined')),
 CHECK(start_day<=end_day));
CREATE INDEX IF NOT EXISTS rider_changes ON stop_changes(uid,decision,start_day,end_day);

CREATE TABLE IF NOT EXISTS signup_roster (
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

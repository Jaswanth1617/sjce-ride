# Shared resources and server setup

[Project guide](../README.md) · [Student, teacher and driver portal](../student_teacher_driver/) · [Admin portal](../admin_portal/)

Both portals use the same [routes and buses](network.json), [database schema](schema.sql) and [images, fonts and Leaflet files](assets/). The server keeps the local database at `data/ride.sqlite3` in the repository root unless you override `RIDE_DB`.

## Hosted demo

The Vercel function in [api/index.py](../api/index.py) uses an isolated, compressed SQLite snapshot per demo group in a private Vercel Blob store. Writes use conditional updates and request a one-day expiry. The server reads the current snapshot directly for each request. This is temporary demo storage. For local use, the app still runs on SQLite with no cloud credentials. The hosted preview disables account registration. To deploy this build in another Vercel project, connect a private Blob store with `BLOB_READ_WRITE_TOKEN`, use the repository root and the included [vercel.json](../vercel.json), and leave demo mode enabled. Never put the token in browser code.

## Local preview

For a new independent demo on Windows, stop the server and run `$env:RIDE_DB = "data/preview2.sqlite3"` in PowerShell, then `py -3 server.py --open`. On macOS or Linux use `RIDE_DB=data/preview2.sqlite3 python3 server.py --open`. Pick a fresh filename for a clean run. This keeps older data intact.

## Configure an isolated pilot

Use a different database and disable sample mode before entering real data. The local preview server listens only on the same computer. It should stay private. Run the commands below from the repository root.

Set environment variables in the same shell as all server and management commands. Example for Windows PowerShell

```powershell
$env:RIDE_DEMO = "0"
$env:RIDE_DB = "data/pilot.sqlite3"
py -3 manage.py add 24CS0001 student "Example Student" --route 04 --stop "Perumbakkam"
py -3 manage.py add FAC-100 teacher "Example Teacher" --route 04 --stop "Perumbakkam"
py -3 manage.py add 9000000099 driver "Example Driver" --buses 12,08
py -3 server.py --open
```

On macOS or Linux set `export RIDE_DEMO=0 RIDE_DB=data/pilot.sqlite3` and use `python3` in place of `py -3`. The commands prompt for a password privately. Set the correct route names, coordinates, vehicles and slots in [network.json](network.json) before creating records. Avoid changing stops during active trips. Use two-digit route and bus strings, include the campus last and keep shared checkpoints in a consistent order.

| Setting | Meaning |
| --- | --- |
| RIDE_DEMO | Defaults to 1 for local preview. Set 0 with a fresh database for a pilot. |
| RIDE_DB | Writable SQLite path outside the public frontend and asset folders. Keep it private and backed up. |
| PORT | Local port, defaults to 8765. |
| RIDE_DOMAIN | College email domain without @. Required for pilot self-registration. |
| SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_FROM | Optional SMTP over TLS configuration, default port 465. Use environment secrets. |
| RIDE_OFFICE_EMAIL | Transport office recipient for incident and support reports. |
| RIDE_OFFICE_PHONE | Verified office telephone number for the call link. |
| RIDE_TILES | Street tiles are on by default. Set to 0 to start in route-only mode. The browser remembers the user's choice. |

Without SMTP, local sample verification codes appear only in the server terminal. Pilot verification requires email configuration. The code is valid for ten minutes and allows five attempts. With SMTP and an office recipient configured, reports are emailed after the local transaction commits. The interface distinguishes local saving, failed transmission and mail server acceptance. A mail server receipt is not a human response. Follow the college's normal emergency process.

### Local operator commands

After editing stops or routes in `shared/network.json`, run `python -m shared.build_road_routes` from the repository root and include the refreshed `shared/assets/road-routes.js` with the deployment. The builder sends the configured stop coordinates to OSRM and saves the road geometry for both directions of each single or combined trip. Review the generated paths against the college's bus itinerary. [OSRM route service](https://project-osrm.org/docs/v5.24.0/api/#route-service)

Run with the database configuration above. Verify each applicant's identity with the college before approval.

To provision an administrator on the private installation, set `RIDE_DEMO=0`, `RIDE_DB` and `RIDE_DOMAIN`. Use an email matching the configured domain. Run the following command on the database host with the correct values, then enrol the printed setup key in the administrator’s authenticator over a private channel. Keep the key and database private. The public Vercel sandbox is separate from this installation.

```text
python manage.py add-admin ADM-001 "Office Manager" office@example.edu "Super Administrator"
```

```text
python manage.py pending
python manage.py approve FAC-777 --route 04 --stop "Perumbakkam"
python manage.py approve 9000000098 --buses 12,08
python manage.py reset 24CS0001
python manage.py disable FAC-777
python manage.py reports
```

For a private multi-device trial, a WSGI entry point is provided in [wsgi.py](../wsgi.py). It refuses demo mode. For example, install Waitress in a virtual environment and run `waitress-serve --listen=127.0.0.1:8765 wsgi:application` behind a college-controlled HTTPS reverse proxy. Keep registration, access policy, log and GPS retention, backups and incident routing under college control. A public launch needs load testing, validated transport data, monitoring, stronger operational safeguards and a verified emergency escalation process. This local build has not been field tested.

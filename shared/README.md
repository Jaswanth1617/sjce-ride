# Shared resources and server setup

[Project guide](../README.md) · [Student, teacher and driver portal](../student_teacher_driver/) · [Admin portal](../admin_portal/)

Both portals use the same [database schema](schema.sql) and [assets](assets/). [network.json](network.json) contains the empty defaults. The office adds records in **Manage transport**. Automated test fixtures live under [tests](../tests/).

## Hosted storage

Set either `DATABASE_URL` or `SUPABASE_DB_URL` to use PostgreSQL for college records. See [PostgreSQL setup and migration](../SUPABASE_SETUP.md). The optional practice trip still uses a separate private Blob snapshot.

### Default storage without a PostgreSQL URL

[The Vercel API](../api/index.py) uses a single compressed SQLite snapshot in private Blob storage. It uses conditional writes and retries conflicting updates. It has no application-set expiry. Previous temporary workspaces are isolated and never imported. Use a dedicated private Blob store for each independent installation. Keep `BLOB_READ_WRITE_TOKEN` on the server.

Every request reads the snapshot and writes replace the full snapshot. This approach suits small pilots. Set up independent backups, test restoration and move to a transactional database before high-volume fleet use. Verify route data, privacy settings, emergency procedures and access controls with the college.

### Vercel previews

The login page loads its configuration through `POST /api/config`. The [integeration preview](../SUPABASE_SETUP.md#integration-preview) uses a dedicated Supabase database when configured. Other previews use the private Blob path `preview/bus2/transport.bin` and ignore college database URLs. Configure a separate private preview store when available. Previews on one store share the same preview office. Use synthetic data only. Email registration and notification delivery are disabled in preview.

Set a random `RIDE_PREVIEW_SETUP_KEY` of at least 32 characters in the Preview environment for first-time setup at `/admin#setup`. Use a separate `RIDE_PREVIEW_TRIAL` for expiring trip accounts in the format below. Their trips are separate from both offices. The preview health check reads the private storage path. Also test a real sign-in after each deployment.

### Temporary practice trips

The hosted service defaults to college accounts only. An optional sensitive server setting, `RIDE_TRIAL`, enables an isolated trip for three temporary users. Its JSON contains an `expires` Unix timestamp in seconds, a `network` with the same structure as the college network, and `accounts` keyed by uppercase ID. Provide one student, one teacher and one driver with a name, role and salted password hash. Riders need a route and stop. The driver needs a bus assignment in `buses`. Keep credentials out of source control.

The regular sign-in form checks these accounts against a separate private snapshot. Test reports stay there and cannot reach the office. GPS sharing is optional and visible to the other test accounts. Expiry blocks sign-in and existing practice sessions. Remove the setting and redeploy to disable practice access early on the main site.

## Local setup

Run from the repository root. Set `RIDE_SETUP_KEY` privately with a randomly generated value in your server environment. Keep it available until first setup is complete.

On macOS or Linux, run the following in a private terminal.

```sh
export RIDE_SETUP_KEY="$(python3 -c 'import secrets; print(secrets.token_urlsafe(40))')"
printf '%s\n' "$RIDE_SETUP_KEY"
python3 server.py --open
```

On Windows PowerShell, use the following.

```powershell
$env:RIDE_SETUP_KEY = py -3 -c "import secrets; print(secrets.token_urlsafe(40))"
$env:RIDE_SETUP_KEY
py -3 server.py --open
```

Open [local office setup](http://127.0.0.1:8765/admin#setup) and use the private value printed above. The local database defaults to `data/college.sqlite3`. Use the hosted setup link for the hosted installation. Local accounts are separate from the hosted service.

| Setting | Meaning |
| --- | --- |
| RIDE_SETUP_KEY | Private first-run key of at least 32 characters. Accepted only before an administrator exists. |
| RIDE_DB | Writable SQLite path outside the public frontend and asset folders. Keep it private and backed up. |
| PORT | Local port, defaults to 8765. |
| RIDE_DOMAIN | College email domain without @. Required for pilot self-registration. |
| SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_FROM | Optional SMTP over TLS configuration, default port 465. Use environment secrets. |
| RIDE_OFFICE_EMAIL | Transport office recipient for incident and support reports. |
| RIDE_OFFICE_PHONE | Verified office telephone number for the call link. |
| RIDE_TILES | Online layers are on by default. Set to 0 to start with the bundled campus street map only. The browser remembers the user's choice. |

Without SMTP, the office issues activation links directly. Optional teacher and driver self-registration requires the domain and email settings. The code is valid for ten minutes and allows five attempts. With SMTP and an office recipient configured, reports are emailed after the local transaction commits. The interface distinguishes local saving, failed transmission and mail server acceptance. A mail server receipt is not a human response. Follow the college's normal emergency process.

### Local operator commands

After editing stops or routes in `shared/network.json`, run `python -m shared.build_road_routes` from the repository root and include the refreshed `shared/assets/road-routes.js` with the deployment. The builder sends the configured stop coordinates to OSRM and saves the road geometry for both directions of each single or combined trip. Review the generated paths against the college's bus itinerary. [OSRM route service](https://project-osrm.org/docs/v5.24.0/api/#route-service)

Run with the database configuration above. Verify each applicant's identity with the college before approval.

To provision an administrator on the private installation, set `RIDE_DB` and `RIDE_DOMAIN`. Use an email matching the configured domain. Run the following command on the database host with the correct values, then enrol the printed setup key in the administrator’s authenticator over a private channel. Keep the key and database private. The public Vercel sandbox is separate from this installation.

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

For a private multi-device trial, a WSGI entry point is provided in [wsgi.py](../wsgi.py). For example, install Waitress in a virtual environment and run `waitress-serve --listen=127.0.0.1:8765 wsgi:application` behind a college-controlled HTTPS reverse proxy. Keep registration, access policy, log and GPS retention, backups and incident routing under college control. A public launch needs load testing, validated transport data, monitoring, stronger operational safeguards and a verified emergency escalation process. This local build has not been field tested.

## Background notifications

Configure the VAPID public key, private key and subject from `.env.example` in the intended server environment. Use the same key pair on every instance. The subject is a contact URI such as `mailto:transport@example.edu`. Restart the server after configuration. Avoid exposing the private key in client code or logs.

The browser uses a service worker at `/sw.js`. Riders opt in under Home → Reminders. Drivers can opt in on Profile. Practice accounts have no external delivery. A subscription is tied to an active session. Sign in and enable again after logout or expiry. Test with two devices, a closed rider tab and a GPS update from the driver. Notifications are best effort and the in-app inbox remains available. For large fleets, measure push fan-out and move delivery to a durable queue before rollout.

# SJCE Ride

[Open student, teacher and driver portal](https://sjce-ride.vercel.app/) · [Open admin portal](https://sjce-ride.vercel.app/admin)

SJCE Ride helps students and teachers track their college bus and request a pickup at their assigned stop. Drivers see who is waiting. The transport office can monitor the fleet, respond to complaints and coordinate help during a delay or emergency.

## Where to find the code

| Portal | Screens and styles | Backend |
| --- | --- | --- |
| [**Student, teacher and driver**](student_teacher_driver/) | [Sign-in](student_teacher_driver/frontend/views/login.html) · [Rider home](student_teacher_driver/frontend/views/home.html) · [Driver home](student_teacher_driver/frontend/views/driver.html) · [JavaScript](student_teacher_driver/frontend/app.js) · [CSS](student_teacher_driver/frontend/app.css) | [ride.py](student_teacher_driver/ride.py) |
| [**Admin**](admin_portal/) | [Sign-in and dashboard](admin_portal/frontend/admin.html) · [JavaScript](admin_portal/frontend/admin.js) · [CSS](admin_portal/frontend/admin.css) | [admin.py](admin_portal/admin.py) |

Each portal folder has a screen-by-screen guide. Students and teachers share the rider screens. Driver screens live in the same folder. The admin portal has its own interface and permissions.

### Shared files

| If you want to… | Open |
| --- | --- |
| Add buses, routes, stops or schedules | [Manage transport](admin_portal/README.md) |
| Check how trips, pickup requests and reports are stored | [shared/schema.sql](shared/schema.sql) |
| Find fonts, images and maps | [shared/assets](shared/assets/) |
| Trace sign-in or an API request | [server.py](server.py) |
| Manage accounts and access | [manage.py](manage.py) · [Setup guide](shared/README.md) |
| Check the Vercel build and hosted API | [vercel.json](vercel.json) · [api/index.py](api/index.py) |
| Run or update tests | [tests](tests/) |

## First use

SJCE Ride starts with an empty fleet, roster and trip history. All four roles share the same transport records. The transport office controls who can join.

1. The project owner opens [first-time setup](https://sjce-ride.vercel.app/admin#setup) and uses the private setup key from the production environment. Follow the [administrator guide](admin_portal/README.md).
2. In **Manage transport**, add the first route, the assigned buses and the verified accounts. Give each person their private activation link through an approved college channel.
3. Students, teachers and drivers set their own passwords and then use [sign-in](https://sjce-ride.vercel.app/). Each rider sees only the assigned trip. The office can monitor pickups, overcrowding reports and incidents from the [dashboard](https://sjce-ride.vercel.app/admin).

## Run locally

Set up a separate local setup key using the [server guide](shared/README.md). Use Python 3.11 or newer with OpenSSL support. SQLite runs without additional packages. For PostgreSQL, follow the [Supabase guide](SUPABASE_SETUP.md). Run from the repository root.

| Platform | Start the server |
| --- | --- |
| Windows | Double-click [Start-Windows.bat](Start-Windows.bat) or run `py -3 server.py --open` |
| macOS or Linux | Run `sh start.sh` or `python3 server.py --open` |

Open [student, teacher and driver sign-in](http://127.0.0.1:8765/) or [admin sign-in](http://127.0.0.1:8765/admin). Both use the same database, which defaults to local SQLite. Press Ctrl+C to stop the server.

Open [backend health](http://127.0.0.1:8765/api/health) to check that the local server can read its database. The portals send JSON objects to `POST /api/<action>`. For example, `POST /api/config` with `{}` returns the active mode. Sign-in returns a token that the portals send as `Authorization: Bearer <token>` for trip and office operations.

Run the automated tests with `python -m unittest -v`. The tests use isolated databases.

## Guides

- [Rider and driver screens, account activation, pickups and GPS](student_teacher_driver/README.md)
- [Admin screens, permissions and incident handling](admin_portal/README.md)
- [Database setup, private accounts and deployment](shared/README.md)

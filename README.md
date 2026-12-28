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
| Edit buses, routes, stops or schedules | [shared/network.json](shared/network.json) |
| Check how trips, pickup requests and reports are stored | [shared/schema.sql](shared/schema.sql) |
| Find fonts, images and maps | [shared/assets](shared/assets/) |
| Trace sign-in or an API request | [server.py](server.py) |
| Manage accounts and access | [manage.py](manage.py) · [Setup guide](shared/README.md) |
| Check the Vercel build and hosted API | [vercel.json](vercel.json) · [api/index.py](api/index.py) |
| Run or update tests | [tests](tests/) |

## Try all four roles

1. Open the [main portal](https://sjce-ride.vercel.app/) in three tabs in the same browser. Choose a different role in each tab and use its sample account.
2. As a student or teacher, choose **Hold My Place**. As the driver, start **Route 04** towards college. The stop list shows each pickup request at Perumbakkam.
3. Open the [admin portal](https://sjce-ride.vercel.app/admin) in another tab. Choose **Use sample admin account** to see the trip. Send a support request from a rider account and reply from **Queries & Complaints**.

To explore the dashboard first, open a fresh demo and choose **Load example trip** in the admin portal. This creates sample pickups, a complaint, a delay and a tyre puncture.

The hosted demo uses temporary sample data. Use fictional information. Anyone with a demo invite can see GPS coordinates shared in that workspace. The demo does not contact the college or emergency services.

## Run locally

Use Python 3.11 or newer with OpenSSL support. No additional Python packages are required. Run from the repository root.

| Platform | Start the server |
| --- | --- |
| Windows | Double-click [Start-Windows.bat](Start-Windows.bat) or run `py -3 server.py --open` |
| macOS or Linux | Run `sh start.sh` or `python3 server.py --open` |

Open [student, teacher and driver sign-in](http://127.0.0.1:8765/) or [admin sign-in](http://127.0.0.1:8765/admin). Both use the same local SQLite database. Press Ctrl+C to stop the server.

Open [backend health](http://127.0.0.1:8765/api/health) to check that the local server can read its database. The portals send JSON objects to `POST /api/<action>`. For example, `POST /api/config` with `{}` returns the active mode. Sign-in returns a token that the portals send as `Authorization: Bearer <token>` for trip and office operations.

Run the automated tests with `python -m unittest -v`. The tests use isolated databases.

## Guides

- [Rider and driver screens, sample accounts, pickups and GPS](student_teacher_driver/README.md)
- [Admin screens, permissions and incident handling](admin_portal/README.md)
- [Database setup, private accounts and deployment](shared/README.md)

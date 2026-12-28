# Student, teacher and driver portal

[Open the portal](https://sjce-ride.vercel.app/) · [Project guide](../README.md) · [Admin portal code](../admin_portal/)

Students and teachers use the same rider screens. Their accounts have separate pickup stops, reminders and inboxes. Drivers use the same sign-in page and have their own trip screens. The driver's stop list counts student and teacher requests separately.

## Find a screen

| Task | Source |
| --- | --- |
| Sign in or register | [Login](frontend/views/login.html) |
| Track a bus and request pickup | [Home](frontend/views/home.html) · [Hold My Place](frontend/views/hold.html) |
| Configure reminders and permissions | [Alarms](frontend/views/alarm.html) · [GPS](frontend/views/gps.html) · [Language](frontend/views/language.html) |
| View a rider profile or report an issue | [Profile](frontend/views/profile.html) · [Support](frontend/views/support.html) |
| Choose a bus and route | [Driver home](frontend/views/driver.html) · [Routes](frontend/views/routes.html) |
| Run a trip and confirm the bus is empty | [Live trip](frontend/views/live.html) · [End trip](frontend/views/end.html) |
| Change screen behaviour, driver profile or API calls | [app.js](frontend/app.js) |
| Change the shared layout | [app.css](frontend/app.css) · [Screen styles](frontend/views/) |
| Change pickup rules, alerts, GPS or trip logic | [ride.py](ride.py) · [Trip tests](../tests/test_ride.py) |

Each HTML screen has a matching CSS file. The driver’s **Ride** and **Profile** tabs share a running trip, so switching between them keeps the GPS watch and wait timer active.

## Sample accounts

All local sample accounts use `RideDemo!26`. Use fictional information only in this mode.

| Role | ID or phone | Record |
| --- | --- | --- |
| Student | 22CS1048 | Route 04 · Perumbakkam |
| Teacher | FAC-402 | Route 04 · Perumbakkam |
| Driver | 9000000012 | Bus 12 or 08 |
| Second student | 22CS1049 | Route 07 · Pallikaranai |
| Second driver | 9000000008 | Bus 08 or 12 |

## Test one trip

1. On the student home screen scroll down and open **Hold My Place**. Press the mint button for about a second. The request is stored even before a driver starts. On desktop you can focus the same button and press Enter.
2. In the driver tab choose **Towards College**, check **Route 04** and tap **Start Trip**. If the slot is already taken, use a fresh demo database or the alternative trip direction in every tab. In the teacher tab request a pickup. The driver's **Stop list** will show both requests at Perumbakkam. Allow up to three seconds for an open tab to refresh.
3. Tap **Arrive** and **Depart** at Tambaram, then at Medavakkam. At Perumbakkam tap **Arrive**. Two requests share one 60-second window. The rider sees no countdown. Each rider can confirm **I have boarded** from the pickup details. The driver can also confirm **All boarded**. When the timer runs out pending requests expire, and the driver can depart. Expiry is evaluated on server access, independently of the phone's clock.
4. Try **Capacity**, the notification bell, and the reminder rules. With no email setup, a test emergency creates a local report and informs assigned riders in the app. It does not call anyone. Never use the demo to summon emergency assistance.
5. Finish the remaining stops and confirm the vehicle is empty before ending the trip. The slot stays claimed for that date in India. Active trips resume when the driver signs back in.

## What is connected

- Sign-in checks credentials and role on the server. Passwords use salted scrypt. Sessions expire after 12 hours and logout revokes the token. No passwords are persisted in the browser by the app.
- The server uses the assigned stop from each rider’s college record. A rider can ask the transport office to change it through Support.
- Registration for teachers and drivers verifies an email code then requires local approval. A student account comes from a provisioned record. The sample roster replaces the ERP for local testing. Use the admin portal for application approvals and ticket review. Password resets remain local operator commands.
- Requests are unique per person, date and direction. Request order at a stop is chronological. A hold requests a pickup, with no guaranteed seat or automatic priority for faculty. Bus capacity is reported by the driver. Full buses refuse new holds.
- A driver claims one or two available route slots atomically. The ordered itinerary comes from the configured routes. Duplicate shared checkpoints are collapsed. A second driver cannot claim a taken slot or the same active bus. The rider sees a single journey. Review the combined order before starting.
- Pickups, boardings, skipped stops, reports, notifications, capacity changes, arrival and completion events persist across server restarts. There is no simulated transport office chat or false replacement confirmation.

## Location and reminders

- Select **Share GPS** on the live driver screen. Give permission and keep the page open. Use **Stop GPS** to stop sharing. The driver can also step through the sample stops manually while parked. GPS on a rider device is optional and stays local. Geolocation on other devices needs a secure origin and a shared server.
- Locations become stale after 45 seconds. Fixes with reported accuracy within 50 m can trigger the next arrival inside 85 m. After a GPS arrival, moving more than 180 m away with no remaining hold can advance the stop. These are test parameters, to be calibrated on site. Only a device test with your vehicles can validate them.
- Leaflet shows the planned driving path through the scheduled stops. Each direction has its own road geometry, including combined trips. Stop pins mark the nearest routed road positions. The live bus marker uses the driver's reported GPS. The sample Chennai stops and schedules in [network.json](../shared/network.json) are illustrative. Times use Indian Standard Time. ETA is a rough distance-based estimate at about 20 km/h.
- The map defaults to **Esri World Imagery** satellite view with road and place labels, plus a **Street map** / **Satellite** toggle on the map (using the full-color Liberty style from [OpenFreeMap](https://openfreemap.org/) with a CARTO Voyager raster fallback). Choose **Route only** to see the same road path without requesting tiles. The bundled road geometry also works offline once loaded.
- Default reminders use two stops and five minutes. Enable alerts, pick weekdays and test the sound while the page is open. Audio, Tamil voice support and vibration depend on the browser and device. Rider and driver pages poll the backend every three seconds. Mobile background GPS, closed-app notifications and wake-up alarms require separate platform integration. No native app, SMS service or push credentials are bundled.

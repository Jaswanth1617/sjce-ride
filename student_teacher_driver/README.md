# Student, teacher and driver portal

[Open the portal](https://sjce-ride.vercel.app/) · [Project guide](../README.md) · [Admin portal code](../admin_portal/)

Students and teachers use the same rider screens. Their accounts have separate pickup stops, reminders and inboxes. Drivers use the same sign-in page and have their own trip screens. The driver's stop list counts student and teacher requests separately.

On the first visit, choose language and optional GPS access before signing in. The browser remembers these preferences. Use the settings button at the top of sign-in to reopen them. Disabling GPS here leaves bus tracking available. Drivers can still enable GPS manually for a trip.

## Find a screen

| Task | Source |
| --- | --- |
| Sign in or register | [Login](frontend/views/login.html) |
| Browse all pickup stops and morning times | [Bus routes](frontend/views/timetable.html) next to the notification bell on Home |
| Track a bus and request pickup | [Home](frontend/views/home.html) · [Hold My Place](frontend/views/hold.html) |
| Configure reminders and permissions | [Alarms](frontend/views/alarm.html) · [Language and GPS](frontend/views/login.html) |
| View a rider profile or report an issue | [Profile](frontend/views/profile.html) · [Support](frontend/views/support.html) |
| Choose a bus and route | [Driver home](frontend/views/driver.html) · [Routes](frontend/views/routes.html) |
| Run a trip and confirm the bus is empty | [Live trip](frontend/views/live.html) · [End trip](frontend/views/end.html) |
| Change screen behaviour, driver profile or API calls | [app.js](frontend/app.js) |
| Change the shared layout | [app.css](frontend/app.css) · [Screen styles](frontend/views/) |
| Change pickup rules, alerts, GPS or trip logic | [ride.py](ride.py) · [Trip tests](../tests/test_ride.py) |

Each HTML screen has a matching CSS file. The driver’s **Ride** and **Profile** tabs share a running trip, so switching between them keeps the GPS watch and wait timer active.

## Activate an account

Open the private activation link from the transport office, or select your role on the sign-in screen and tap **New user? Register**. On the live site, enter your ID or driver phone number and paste the link. Set a password of at least 15 characters. The link is valid for 24 hours and works once. Contact the office for a replacement if needed.

Sign in with a register number for students, a teacher ID for teachers or a ten-digit phone number for drivers.

## Daily trip

1. A student or teacher confirms pickup with **Hold My Place** at the assigned stop. Drivers see requests by stop.
2. The driver starts the assigned bus on the correct route and direction. Riders can see the trip and set reminders.
3. The first arrival at a stop with pending requests starts one shared 60-second waiting window. **I have boarded** and **All boarded** record boarding. Remaining requests expire at the deadline.
4. Submit concerns including overcrowding to the transport office. Call emergency services directly for urgent assistance.
5. The driver confirms the bus is empty at the destination before ending the trip.

## What is connected

- Sign-in checks credentials and role on the server. Passwords use salted scrypt. Sessions expire after 12 hours and logout revokes the token. No passwords are persisted in the browser by the app.
- Tap **Bus routes** on Home to open the published timetable. Search by route code or stop, or tap **Show all** on mobile. Browsing does not change your bus pass. Tap **My ride** to return.
- Teachers can use **Change stop** on Home or Support once per selected period without approval. Starting today opens the updated pass immediately. For another change before the period ends, use the same button to request admin approval. Cancel any open pickup before changing today's stop.
- Students use **Trip change** on Home or Support. Select a listed stop and route, set both dates and submit. Track the decision in **Support → My reports**. An approved change applies to morning pickup and evening drop-off for the selected dates, inclusive in India time. The regular assignment resumes automatically afterward. Practice requests stay in the test trip.
- The transport office provisions accounts. When college email registration is configured, teachers and drivers can also apply with email verification and office approval. Use the admin portal for application approvals and ticket review. Password resets remain local operator commands.
- Requests are unique per person, date and direction. Request order at a stop is chronological. A hold requests a pickup, with no guaranteed seat or automatic priority for faculty. Bus capacity is reported by the driver. Full buses refuse new holds.
- A driver claims one or two available route slots atomically. The ordered itinerary comes from the configured routes. Duplicate shared checkpoints are collapsed. A second driver cannot claim a taken slot or the same active bus. The rider sees a single journey. Review the combined order before starting.
- Pickups, boardings, skipped stops, reports, notifications, capacity changes, arrival and completion events persist across server restarts. There is no simulated transport office chat or false replacement confirmation.

## Location and reminders

- Select **Share GPS** on the live driver screen. Give permission and keep the page open. Use **Stop GPS** to stop sharing. The driver can also step through the assigned stops manually while parked. Local rider map positioning stays on the device. An optional one-time proximity check sends a fix to the server. It stores only the result and time. Manual check-in works without GPS. Geolocation on other devices needs a secure origin and a shared server.
- Locations become stale after 45 seconds. Fixes with reported accuracy within 50 m can trigger the next arrival inside 85 m. After a GPS arrival, moving more than 180 m away with no remaining hold can advance the stop. These are test parameters, to be calibrated on site. Only a device test with your vehicles can validate them.
- The transport office supplies coordinates and departure times. Times use Indian Standard Time. ETA is a rough distance-based estimate at about 20 km/h, without live traffic. Leaflet shows the planned driving path through scheduled stops when precomputed road geometry is available in `shared/assets/road-routes.js`.
- Maps start with streets and offer a Satellite toggle. The bundled Chennai street map sits below online layers so stops stay visible when WebGL or a tile provider is unavailable. Select **Local map** to stop requesting external layers. The local map covers the current campus routes at a fixed level of detail. Other regions and satellite imagery need the online providers.
- The bundled tiles were rendered from [OpenFreeMap](https://openfreemap.org/) © [OpenMapTiles](https://openmaptiles.org/) data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) (ODbL). To update them from the repository root, install the build-only dependency `mapbox-vector-tile==2.3.0`, then run `python -m shared.build_campus_map`. Keep its coverage and the bounds in `shared/assets/ride-map.js` aligned.
- Riders can set a walking time under **Home → Reminders**. Departure advice requires a fresh bus position, uses the route ETA and includes a two-minute buffer. Walking time of zero turns advice off.
- Homebound holds apply to campus boarding. The home stop remains the destination for drop-off reminders. Hold requests trigger the shared wait. Checking in adds a readiness count without adding waiting time.
- The assigned parking bay comes from the office plan. An active bus takes priority. Bay coordinates are separate from live GPS.
- Default reminders use two stops and five minutes. The tab must remain open for in-app audio. Opt-in [Web Push](../shared/README.md#background-notifications) can deliver alerts on supported devices. Phone power settings and browser permissions affect delivery. The optional [Android driver app](../mobile/README.md) supports sharing while backgrounded.

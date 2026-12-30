# SJCE Ride on Android

The optional driver build packages the same web screens locally and sends requests through native HTTPS to the configured college API. Choose an HTTPS origin running this branch that accepts the app's normal authentication. The Android build cannot sign through Vercel Deployment Protection. Never point a pilot at production or embed an API secret.

From this directory with Node 22+, the Android SDK and Android Studio installed, run the following in a terminal. Replace the example origin with the approved deployment.

```sh
export RIDE_API_ORIGIN=https://ride.example.edu
npm ci
npm run prepare:android
npx cap add android
npm run sync
npx cap open android
```

Add Android once. After subsequent web changes, repeat the export and sync steps. Generated web assets and the Android build directory are ignored by Git.

## Vehicle test

1. Use a test driver and a separate rider phone. Start an assigned trip while parked. Tap **Share GPS**, confirm, grant location access and allow the ongoing notification.
2. Confirm fresh updates on the rider phone. Lock the driver screen and check again after five minutes. Test denied permissions, lost connectivity, stop arrival and recovery. Verify the phone's power settings on each supported model.
3. **Stop GPS**, trip completion and logout must end tracking. Background monitoring requires an active app process. Force-stopping the app ends updates. Never rely on browser GPS after the page is hidden.

A successful Capacitor sync checks packaging only. Validate the signed Android build on physical devices before rollout. The web notification subscription is separate from the Android driver's ongoing location notification.

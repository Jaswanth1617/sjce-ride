// Bundled in Android only. Requests stay pinned to the origin chosen at build time.
import { registerPlugin, CapacitorHttp } from "@capacitor/core";
import { LocalNotifications } from "@capacitor/local-notifications";
const locationPlugin = registerPlugin("BackgroundGeolocation");
window.rideNative = {
  async post(action, headers, body) {
    if (!/^[a-z-]+$/.test(action)) throw Error("Unsupported request");
    const result = await CapacitorHttp.post({
      url: RIDE_API_ORIGIN + "/api/" + action,
      headers,
      data: body,
      disableRedirects: true,
      connectTimeout: 8000,
      readTimeout: 15000,
    });
    if (typeof result.data !== "object" || !result.data)
      throw Error("Invalid API response");
    return new Response(JSON.stringify(result.data), {
      status: result.status,
      headers: { "Content-Type": "application/json" },
    });
  },
  async start(next, fail) {
    const permissions = await LocalNotifications.requestPermissions();
    if (permissions.display !== "granted")
      throw Error("Allow the ongoing GPS notification before sharing.");
    return locationPlugin.addWatcher(
      {
        backgroundTitle: "SJCE Ride · Live trip",
        backgroundMessage: "Location sharing is on. Open the trip to stop GPS.",
        requestPermissions: true,
        stale: false,
        distanceFilter: 0,
      },
      (position, error) => {
        if (error || !position) return fail({ code: 1 });
        next({ coords: position, timestamp: position.time });
      },
    );
  },
  stop(id) {
    return locationPlugin.removeWatcher({ id });
  },
  office: RIDE_API_ORIGIN + "/admin",
};

self.addEventListener("push", (event) => {
  event.waitUntil(
    self.registration.showNotification("SJCE Ride", {
      body: event.data?.text() || "Check your trip for updates.",
      icon: "/assets/898418.png",
      tag: "sjce-ride",
      renotify: true,
    }),
  );
});
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  event.waitUntil(
    (async () => {
      const tabs = await clients.matchAll({
        type: "window",
        includeUncontrolled: true,
      });
      const rider = tabs.find(
        (t) => !new URL(t.url).pathname.includes("admin"),
      );
      return rider ? rider.focus() : clients.openWindow("/");
    })(),
  );
});

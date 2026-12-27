// Shows the notifications that the site sends, and opens the right page when one is tapped. It keeps no copies of pages.
"use strict";
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (ev) => ev.waitUntil(self.clients.claim()));

self.addEventListener("push", (ev) => {
  let m = {};
  try { m = ev.data.json(); } catch (e) { /* shown with the name alone */ }
  const rtl = /[\u0600-\u06ff]/.test(m.title || "");
  ev.waitUntil(self.registration.showNotification(m.title || "ملفى", {
    body: m.body || "", tag: m.tag || undefined, renotify: !!m.tag, data: { url: m.url || "/" }, dir: rtl ? "rtl" : "ltr", lang: rtl ? "ar" : "en",
    icon: "/static/shared/icon-192.png", badge: "/static/shared/badge-96.png",
  }));
});

self.addEventListener("notificationclick", (ev) => {
  ev.notification.close();
  const url = new URL((ev.notification.data || {}).url || "/", self.location.origin), side = url.pathname.startsWith("/admin");
  ev.waitUntil((async () => {
    for (const c of await self.clients.matchAll({ type: "window", includeUncontrolled: true })) {
      const at = new URL(c.url);
      if (at.pathname.startsWith("/admin") !== side || at.pathname.startsWith("/api/")) continue;
      await c.focus().catch(() => {});
      return c.postMessage({ open: url.hash || "#/" });
    }
    return self.clients.openWindow(url.href);
  })());
});

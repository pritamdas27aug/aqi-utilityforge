/* UtilityForge notification service worker.
 * It only displays notifications created by the open application; it does not
 * poll locations or contact an AI provider in the background.
 */
self.addEventListener('install', () => {
  self.skipWaiting();
});

self.addEventListener('activate', event => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener('notificationclick', event => {
  event.notification.close();
  event.waitUntil((async () => {
    const windows = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
    for (const client of windows) {
      if ('focus' in client) {
        await client.focus();
        client.postMessage({ type: 'utilityforge:open-notifications' });
        return;
      }
    }
    await self.clients.openWindow('/?page=notifications');
  })());
});

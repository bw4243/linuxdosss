import { precacheAndRoute } from 'workbox-precaching';
import { NavigationRoute, registerRoute, setCatchHandler } from 'workbox-routing';
import { NetworkOnly } from 'workbox-strategies';

declare const self: {
  __WB_MANIFEST: Array<{ revision: string | null; url: string }>;
  skipWaiting: () => void;
  clients: {
    claim: () => Promise<void>;
  };
  addEventListener: (
    type: 'install' | 'activate',
    listener: (event: { waitUntil: (promise: Promise<unknown>) => void }) => void,
  ) => void;
};

const backendDenylist = [
  /^\/api\//,
  /^\/auth\//,
  // Keep exact /admin and /watch available for SPA pages; deny API subpaths.
  /^\/admin\//,
  /^\/watch\//,
  /^\/health(?:\/|$)/,
  /^\/metrics(?:\/|$)/,
  /^\/me\//,
];

precacheAndRoute(self.__WB_MANIFEST);

registerRoute(
  new NavigationRoute(new NetworkOnly(), {
    denylist: backendDenylist,
  }),
);

setCatchHandler(async ({ event }) => {
  if (event.request.mode === 'navigate') {
    const cached = await caches.match('/offline.html');
    if (cached) return cached;
  }
  return Response.error();
});

self.addEventListener('install', () => {
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(self.clients.claim());
});

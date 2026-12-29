import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { createRequire } from "node:module";
import { describe, it } from "node:test";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const ts = require("typescript");

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const FRONTEND_ROOT = path.resolve(__dirname, "..");

function transpileAndLoad(relPath, mocks = {}, globals = {}) {
  const fullPath = path.join(FRONTEND_ROOT, relPath);
  const source = fs.readFileSync(fullPath, "utf8");
  const { outputText } = ts.transpileModule(source, {
    fileName: fullPath,
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2020,
      esModuleInterop: true,
    },
  });

  const mod = { exports: {} };
  const localRequire = (specifier) => {
    if (Object.prototype.hasOwnProperty.call(mocks, specifier)) {
      return mocks[specifier];
    }
    return require(specifier);
  };

  const sandbox = {
    exports: mod.exports,
    require: localRequire,
    module: mod,
    __filename: fullPath,
    __dirname: path.dirname(fullPath),
    Buffer,
    URL,
    setTimeout,
    clearTimeout,
    atob,
    btoa,
    ...globals,
  };
  const context = vm.createContext(sandbox);
  vm.runInContext(outputText, context, { filename: fullPath });
  return mod.exports;
}

function loadServiceWorker(hostname) {
  const swPath = path.join(FRONTEND_ROOT, "public/sw.js");
  const source = fs.readFileSync(swPath, "utf8");
  const origin = `https://${hostname}`;

  const listeners = new Map();
  const shownNotifications = [];
  let existingNotifications = [];
  const openedUrls = [];
  const navigated = [];
  let focusedCount = 0;
  let windowClients = [];
  const cachePuts = [];

  const selfMock = {
    location: { hostname, origin },
    addEventListener(type, fn) {
      listeners.set(type, fn);
    },
    skipWaiting: async () => undefined,
    registration: {
      async showNotification(title, options) {
        shownNotifications.push({ title, options });
      },
      async getNotifications() {
        return existingNotifications;
      },
    },
    clients: {
      claim: async () => undefined,
      async matchAll() {
        return windowClients;
      },
      async openWindow(url) {
        openedUrls.push(url);
      },
    },
  };

  const sandbox = {
    self: selfMock,
    URL,
    Date,
    Map,
    Set,
    Promise,
    Response,
    caches: {
      async open() {
        return {
          async put(req, res) {
            cachePuts.push({ req, res });
          },
          async match() {
            return undefined;
          },
        };
      },
      async keys() {
        return [];
      },
      async delete() {
        return true;
      },
      async match() {
        return undefined;
      },
    },
    fetch: async () => ({ ok: true, redirected: false, clone: () => ({ ok: true }) }),
  };

  const context = vm.createContext(sandbox);
  vm.runInContext(source, context, { filename: swPath });

  async function dispatch(type, eventInit = {}) {
    const fn = listeners.get(type);
    assert.ok(fn, `listener '${type}' must exist`);
    const promises = [];
    const ev = {
      ...eventInit,
      waitUntil(p) {
        promises.push(p);
      },
      respondWith(p) {
        promises.push(p);
      },
    };
    fn(ev);
    await Promise.all(promises);
  }

  return {
    dispatch,
    shownNotifications,
    openedUrls,
    navigated,
    cachePuts,
    get focusedCount() {
      return focusedCount;
    },
    setExistingNotifications(list) {
      existingNotifications = list;
    },
    setWindowClients(list) {
      windowClients = list.map((c) => ({
        ...c,
        async focus() {
          focusedCount += 1;
        },
        async navigate(url) {
          navigated.push(url);
        },
      }));
    },
  };
}

function makeFakeSubscription(
  endpoint = "https://fcm.googleapis.com/fcm/send/sub-abc-1234567890",
  { applicationServerKey = null, unsubscribeResult = true } = {}
) {
  const p256dhBytes = new Uint8Array(65);
  p256dhBytes[0] = 0x04;
  p256dhBytes[1] = 0x12;
  const authBytes = new Uint8Array(16);
  authBytes[0] = 0x34;
  let unsubscribed = false;

  return {
    endpoint,
    options: {
      userVisibleOnly: true,
      applicationServerKey,
    },
    getKey(name) {
      if (name === "p256dh") return p256dhBytes.buffer;
      if (name === "auth") return authBytes.buffer;
      return null;
    },
    async unsubscribe() {
      unsubscribed = true;
      return unsubscribeResult;
    },
    get wasUnsubscribed() {
      return unsubscribed;
    },
  };
}

function createWebPushModule({
  hostname = "reisen.youthempowerment.in",
  permission = "default",
  requestPermissionResult = "granted",
  configResponse = {
    fcm_enabled: false,
    web_push_enabled: true,
    vapid_public_key: Buffer.concat([Buffer.from([4]), Buffer.alloc(64, 7)])
      .toString("base64url"),
    environment: "preview",
  },
  initialSub = null,
  registrationOverride = undefined,
  neverResolvingReady = false,
  subscribeError = null,
  supported = true,
} = {}) {
  const calls = {
    permissionRequests: 0,
    gets: [],
    posts: [],
    subscribes: 0,
    getRegistrations: 0,
    readyAccessed: 0,
  };
  let currentSub = initialSub;
  let currentPermission = permission;

  const notificationMock = {
    get permission() {
      return currentPermission;
    },
    async requestPermission() {
      calls.permissionRequests += 1;
      currentPermission = requestPermissionResult;
      return currentPermission;
    },
  };

  const regMock = {
    pushManager: {
      async getSubscription() {
        return currentSub;
      },
      async subscribe(opts) {
        calls.subscribes += 1;
        if (subscribeError) {
          throw subscribeError;
        }
        const keyBuf = opts?.applicationServerKey
          ? opts.applicationServerKey.buffer.slice(
              opts.applicationServerKey.byteOffset,
              opts.applicationServerKey.byteOffset + opts.applicationServerKey.byteLength
            )
          : null;
        currentSub = makeFakeSubscription(
          "https://fcm.googleapis.com/fcm/send/sub-fresh-9876543210",
          { applicationServerKey: keyBuf }
        );
        return currentSub;
      },
    },
  };

  const effectiveReg = registrationOverride === undefined ? regMock : registrationOverride;
  const swObj = {
    async getRegistration() {
      calls.getRegistrations += 1;
      return effectiveReg;
    },
    async register() {
      return regMock;
    },
    get ready() {
      calls.readyAccessed += 1;
      return neverResolvingReady ? new Promise(() => {}) : Promise.resolve(regMock);
    },
  };

  const navMock = supported ? { serviceWorker: swObj } : {};

  const winMock = supported
    ? {
        location: { hostname },
        isSecureContext: true,
        PushManager: function PushManager() {},
        Notification: notificationMock,
      }
    : { location: { hostname }, isSecureContext: true };

  const apiClientMock = {
    async get(url) {
      calls.gets.push(url);
      return configResponse;
    },
    async post(url, payload) {
      calls.posts.push({ url, payload });
      return { id: "sub-id-1" };
    },
  };

  const routing = transpileAndLoad("src/lib/captain-routing.ts");
  const mod = transpileAndLoad(
    "src/lib/web-push.ts",
    {
      "@/lib/api-client": { apiClient: apiClientMock },
      "@/lib/captain-routing": routing,
    },
    {
      window: winMock,
      navigator: navMock,
      Notification: notificationMock,
    }
  );

  return { mod, calls, getCurrentSub: () => currentSub };
}

describe("Web Push client library (src/lib/web-push.ts)", () => {
  it("enforces strict role <-> host <-> app_scope isolation", () => {
    const { mod } = createWebPushModule();
    assert.equal(mod.resolveExpectedAppScope("passenger", "reisen.youthempowerment.in"), "customer");
    assert.equal(mod.resolveExpectedAppScope("captain", "reisen.youthempowerment.in"), "captain");
    assert.equal(mod.resolveExpectedAppScope("captain", "captain.reisen.youthempowerment.in"), "captain");
    assert.equal(mod.resolveExpectedAppScope("passenger", "captain.reisen.youthempowerment.in"), null);
    assert.equal(mod.resolveExpectedAppScope("admin", "reisen.youthempowerment.in"), null);
    assert.equal(mod.resolveExpectedAppScope("car_provider", "reisen.youthempowerment.in"), null);
    assert.equal(mod.resolveExpectedAppScope("captain", "evil.example.com"), null);
    assert.equal(mod.resolveExpectedAppScope("captain", "localhost"), "captain");
    assert.equal(mod.resolveExpectedAppScope("passenger", "localhost"), "customer");
  });

  it("allows Captain notification activation on the main domain with app_scope=captain", async () => {
    const { mod, calls } = createWebPushModule({
      hostname: "reisen.youthempowerment.in",
      permission: "default",
      requestPermissionResult: "granted",
    });

    const statusBefore = await mod.getPushStatus("captain");
    assert.equal(statusBefore.supported, true);
    assert.equal(statusBefore.backendEnabled, true);
    assert.equal(statusBefore.appScope, "captain");
    assert.equal(statusBefore.reason, null);
    assert.equal(calls.permissionRequests, 0);

    const statusAfter = await mod.subscribeToWebPush("captain");
    assert.equal(calls.permissionRequests, 1);
    assert.equal(statusAfter.subscribed, true);
    assert.equal(statusAfter.appScope, "captain");
    assert.equal(calls.posts.length, 1);
    assert.equal(calls.posts[0].url, "/notifications/push/subscriptions");
    assert.equal(calls.posts[0].payload.device_label, "Reisen Captain Web");
  });

  it("reads status without requesting permission and subscribes only on user action", async () => {
    const { mod, calls } = createWebPushModule({ permission: "default", requestPermissionResult: "granted" });

    const statusBefore = await mod.getPushStatus("passenger");
    assert.equal(statusBefore.supported, true);
    assert.equal(statusBefore.backendEnabled, true);
    assert.equal(statusBefore.permission, "default");
    assert.equal(statusBefore.subscribed, false);
    assert.equal(calls.permissionRequests, 0);

    const statusAfter = await mod.subscribeToWebPush("passenger");
    assert.equal(calls.permissionRequests, 1);
    assert.equal(calls.subscribes, 1);
    assert.equal(statusAfter.subscribed, true);
    assert.equal(statusAfter.appScope, "customer");
    assert.equal(calls.posts.length, 1);
    assert.equal(calls.posts[0].url, "/notifications/push/subscriptions");
    assert.equal(calls.posts[0].payload.provider, "web_push");
    assert.equal(calls.posts[0].payload.platform, "web");
    assert.equal(calls.posts[0].payload.android_package, undefined);
    assert.ok(calls.posts[0].payload.p256dh.length > 0);
    assert.ok(calls.posts[0].payload.auth_secret.length > 0);
  });

  it("refuses cross-role subscription, denied permission, and disabled backend", async () => {
    const cross = createWebPushModule({ hostname: "captain.reisen.youthempowerment.in" });
    const crossRes = await cross.mod.subscribeToWebPush("passenger");
    assert.equal(crossRes.subscribed, false);
    assert.equal(crossRes.reason, "scope_mismatch");
    assert.equal(cross.calls.permissionRequests, 0);
    assert.equal(cross.calls.posts.length, 0);

    const denied = createWebPushModule({ permission: "denied" });
    const deniedRes = await denied.mod.subscribeToWebPush("passenger");
    assert.equal(deniedRes.subscribed, false);
    assert.equal(deniedRes.reason, "permission_denied");
    assert.equal(denied.calls.permissionRequests, 0);

    const disabled = createWebPushModule({
      configResponse: {
        fcm_enabled: false,
        web_push_enabled: false,
        vapid_public_key: null,
        environment: "development",
      },
    });
    const disabledRes = await disabled.mod.subscribeToWebPush("passenger");
    assert.equal(disabledRes.subscribed, false);
    assert.equal(disabledRes.reason, "disabled_on_server");
    assert.equal(disabled.calls.permissionRequests, 0);
  });

  it("syncs existing subscriptions silently after login and unsubscribes on logout", async () => {
    const sub = makeFakeSubscription();
    const { mod, calls } = createWebPushModule({
      hostname: "captain.reisen.youthempowerment.in",
      permission: "granted",
      initialSub: sub,
    });

    const synced = await mod.syncExistingPushSubscription("captain");
    assert.equal(synced, true);
    assert.equal(calls.permissionRequests, 0);
    assert.equal(calls.subscribes, 0);
    assert.equal(calls.posts.length, 1);

    // No existing sub -> never silently creates one
    const empty = createWebPushModule({
      hostname: "captain.reisen.youthempowerment.in",
      permission: "granted",
      initialSub: null,
    });
    assert.equal(await empty.mod.syncExistingPushSubscription("captain"), false);
    assert.equal(empty.calls.subscribes, 0);

    // Logout helper reads endpoint and unsubscribes locally
    assert.equal(await mod.getCurrentPushEndpoint(), sub.endpoint);
    await mod.unsubscribeLocalPushSubscription();
    assert.equal(sub.wasUnsubscribed, true);
  });

  it("handles VAPID key rotation, matching keys, missing keys, and resubscribe failures", async () => {
    const keyA = Buffer.concat([Buffer.from([4]), Buffer.alloc(64, 7)]);
    const keyB = Buffer.concat([Buffer.from([4]), Buffer.alloc(64, 9)]);
    const cfgB = {
      fcm_enabled: false,
      web_push_enabled: true,
      vapid_public_key: keyB.toString("base64url"),
      environment: "production",
    };

    // Matching key -> reuses existing subscription without unsubscribing or re-subscribing
    const matchingSub = makeFakeSubscription("https://fcm.googleapis.com/fcm/send/match-1234567890", {
      applicationServerKey: keyB.buffer.slice(keyB.byteOffset, keyB.byteOffset + keyB.byteLength),
    });
    const matched = createWebPushModule({
      permission: "granted",
      configResponse: cfgB,
      initialSub: matchingSub,
    });
    const matchedRes = await matched.mod.subscribeToWebPush("passenger");
    assert.equal(matchedRes.subscribed, true);
    assert.equal(matchingSub.wasUnsubscribed, false);
    assert.equal(matched.calls.subscribes, 0);
    assert.equal(matched.calls.permissionRequests, 0);
    assert.equal(matched.calls.posts.length, 1);

    // Changed key -> unsubscribes stale sub and creates/registers fresh sub with new key
    const staleSub = makeFakeSubscription("https://fcm.googleapis.com/fcm/send/stale-1234567890", {
      applicationServerKey: keyA.buffer.slice(keyA.byteOffset, keyA.byteOffset + keyA.byteLength),
    });
    const rotated = createWebPushModule({
      permission: "granted",
      configResponse: cfgB,
      initialSub: staleSub,
    });
    const rotatedRes = await rotated.mod.subscribeToWebPush("passenger");
    assert.equal(rotatedRes.subscribed, true);
    assert.equal(staleSub.wasUnsubscribed, true);
    assert.equal(rotated.calls.subscribes, 1);
    assert.equal(rotated.calls.permissionRequests, 0);
    assert.equal(rotated.calls.posts.length, 1);
    assert.equal(
      rotated.calls.posts[0].payload.endpoint_or_token,
      "https://fcm.googleapis.com/fcm/send/sub-fresh-9876543210"
    );

    // Missing applicationServerKey -> treated as stale, unsubscribed and replaced
    const noKeySub = makeFakeSubscription("https://fcm.googleapis.com/fcm/send/nokey-1234567890", {
      applicationServerKey: null,
    });
    const noKey = createWebPushModule({
      permission: "granted",
      configResponse: cfgB,
      initialSub: noKeySub,
    });
    const noKeyRes = await noKey.mod.subscribeToWebPush("passenger");
    assert.equal(noKeyRes.subscribed, true);
    assert.equal(noKeySub.wasUnsubscribed, true);
    assert.equal(noKey.calls.subscribes, 1);

    // Unsubscribe failure -> fails cleanly without registering stale key
    const stuckSub = makeFakeSubscription("https://fcm.googleapis.com/fcm/send/stuck-1234567890", {
      applicationServerKey: keyA.buffer.slice(keyA.byteOffset, keyA.byteOffset + keyA.byteLength),
      unsubscribeResult: false,
    });
    const stuck = createWebPushModule({
      permission: "granted",
      configResponse: cfgB,
      initialSub: stuckSub,
    });
    const stuckRes = await stuck.mod.subscribeToWebPush("passenger");
    assert.equal(stuckRes.subscribed, false);
    assert.equal(stuckRes.reason, "resubscribe_failed");
    assert.equal(stuck.calls.posts.length, 0);

    // Subscribe error after unsubscribe -> returns clean failure snapshot
    const oldSub2 = makeFakeSubscription("https://fcm.googleapis.com/fcm/send/old2-1234567890", {
      applicationServerKey: keyA.buffer.slice(keyA.byteOffset, keyA.byteOffset + keyA.byteLength),
    });
    const failSub = createWebPushModule({
      permission: "granted",
      configResponse: cfgB,
      initialSub: oldSub2,
      subscribeError: new Error("push service error"),
    });
    const failRes = await failSub.mod.subscribeToWebPush("passenger");
    assert.equal(failRes.subscribed, false);
    assert.equal(failRes.reason, "subscribe_failed");
    assert.equal(oldSub2.wasUnsubscribed, true);
    assert.equal(failSub.calls.posts.length, 0);

    // Unsupported browser -> returns unsupported_browser without throwing
    const unsup = createWebPushModule({ supported: false });
    const unsupRes = await unsup.mod.subscribeToWebPush("passenger");
    assert.equal(unsupRes.subscribed, false);
    assert.equal(unsupRes.reason, "unsupported_browser");
  });

  it("skips Service Worker ready wait during logout when permission is not granted or SW missing", async () => {
    for (const perm of ["default", "denied"]) {
      const ctx = createWebPushModule({
        permission: perm,
        registrationOverride: null,
        neverResolvingReady: true,
      });
      assert.equal(await ctx.mod.getCurrentPushEndpoint(), null);
      await ctx.mod.unsubscribeLocalPushSubscription();
      assert.equal(ctx.calls.getRegistrations, 0);
      assert.equal(ctx.calls.readyAccessed, 0);
    }

    // Granted permission but no registered SW -> returns immediately without waiting on ready
    const noSw = createWebPushModule({
      permission: "granted",
      registrationOverride: null,
      neverResolvingReady: true,
    });
    assert.equal(await noSw.mod.getCurrentPushEndpoint(), null);
    await noSw.mod.unsubscribeLocalPushSubscription();
    assert.equal(noSw.calls.getRegistrations, 2);
    assert.equal(noSw.calls.readyAccessed, 0);
  });
});

describe("WebSocket reconnect policy (src/hooks/useReisenSocket.ts)", () => {
  function runSocketHarness() {
    const sockets = [];
    const scheduled = [];
    const listeners = new Map();
    let refreshCount = 0;
    const refs = [];
    let effectCleanup = null;

    class FakeWebSocket {
      static OPEN = 1;
      static CLOSED = 3;
      constructor(url) {
        this.url = url;
        this.readyState = FakeWebSocket.OPEN;
        this.sent = [];
        sockets.push(this);
      }
      send(data) {
        this.sent.push(data);
      }
      close() {
        this.readyState = FakeWebSocket.CLOSED;
      }
    }

    const reactMock = {
      useState(init) {
        return [init, () => {}];
      },
      useRef(init) {
        const ref = { current: init };
        refs.push(ref);
        return ref;
      },
      useCallback(fn) {
        return fn;
      },
      useEffect(fn) {
        effectCleanup = fn();
      },
    };

    const hookMod = transpileAndLoad(
      "src/hooks/useReisenSocket.ts",
      {
        react: reactMock,
        "@tanstack/react-query": {
          useQueryClient: () => ({
            invalidateQueries() {},
            refetchQueries() {},
            setQueryData() {},
          }),
        },
        "@/lib/api-client": {
          apiClient: {
            getAccessToken: () => "synth-access-token",
            refreshSession: async () => {
              refreshCount += 1;
              return "synth-refreshed-token";
            },
          },
          getWsBaseUrl: () => "wss://api.reisen.example",
        },
      },
      {
        WebSocket: FakeWebSocket,
        window: {
          addEventListener(name, fn) {
            listeners.set(`window:${name}`, fn);
          },
          removeEventListener() {},
        },
        document: {
          hidden: false,
          addEventListener(name, fn) {
            listeners.set(`document:${name}`, fn);
          },
          removeEventListener() {},
        },
        setTimeout(fn, delay) {
          scheduled.push({ fn, delay });
          return scheduled.length;
        },
        clearTimeout() {},
        setInterval() {
          return 1;
        },
        clearInterval() {},
      }
    );

    hookMod.useReisenSocket({ enabled: true });
    return {
      sockets,
      scheduled,
      listeners,
      getRefreshCount: () => refreshCount,
      cleanup: () => effectCleanup?.(),
    };
  }

  it("does not reconnect on permanent close code 4003 even on visibility/online events", async () => {
    const h = runSocketHarness();
    assert.equal(h.sockets.length, 1);
    h.sockets[0].readyState = 3;
    await h.sockets[0].onclose({ code: 4003 });
    assert.equal(h.scheduled.length, 0);
    assert.equal(h.getRefreshCount(), 0);
    h.listeners.get("document:visibilitychange")?.();
    h.listeners.get("window:online")?.();
    assert.equal(h.sockets.length, 1);
    h.cleanup();
  });

  it("refreshes token once on 4001 and retries with backoff on recoverable 1006", async () => {
    const h4001 = runSocketHarness();
    await h4001.sockets[0].onclose({ code: 4001 });
    assert.equal(h4001.getRefreshCount(), 1);
    assert.equal(h4001.scheduled.length, 1);
    assert.equal(h4001.scheduled[0].delay, 250);
    h4001.scheduled[0].fn();
    assert.equal(h4001.sockets.length, 2);
    // Second 4001 stops refreshing
    await h4001.sockets[1].onclose({ code: 4001 });
    assert.equal(h4001.getRefreshCount(), 1);
    assert.equal(h4001.scheduled.length, 1);
    h4001.cleanup();

    const h1006 = runSocketHarness();
    await h1006.sockets[0].onclose({ code: 1006 });
    assert.equal(h1006.scheduled.length, 1);
    assert.equal(h1006.scheduled[0].delay, 1000);
    h1006.scheduled[0].fn();
    await h1006.sockets[1].onclose({ code: 1006 });
    assert.equal(h1006.scheduled.length, 2);
    assert.equal(h1006.scheduled[1].delay, 2000);
    h1006.cleanup();
  });
});

describe("Service Worker Web Push & Host Isolation (public/sw.js)", () => {
  it("uses host-specific branding and urgent offer flags on Captain vs Customer", async () => {
    const capSw = loadServiceWorker("captain.reisen.youthempowerment.in");
    await capSw.dispatch("push", {
      data: {
        json: () => ({
          body: "Pickup nearby",
          tag: "offer:1",
          data: { event_type: "new_ride_offer", delivery_id: "d-cap-1", route: "/captain" },
        }),
      },
    });
    assert.equal(capSw.shownNotifications.length, 1);
    assert.equal(capSw.shownNotifications[0].title, "Reisen Captain");
    assert.equal(capSw.shownNotifications[0].options.icon, "/icons/captain-icon-192.png");
    assert.equal(capSw.shownNotifications[0].options.requireInteraction, true);
    assert.equal(capSw.shownNotifications[0].options.data.route, "/captain");

    const custSw = loadServiceWorker("reisen.youthempowerment.in");
    await custSw.dispatch("push", {
      data: {
        json: () => ({
          body: "Captain assigned",
          tag: "ride:1",
          data: { event_type: "ride_accepted", delivery_id: "d-cust-1", route: "/ride" },
        }),
      },
    });
    assert.equal(custSw.shownNotifications.length, 1);
    assert.equal(custSw.shownNotifications[0].title, "Reisen");
    assert.equal(custSw.shownNotifications[0].options.icon, "/icons/icon-192.png");
    assert.equal(custSw.shownNotifications[0].options.requireInteraction, false);
    assert.equal(custSw.shownNotifications[0].options.data.route, "/ride");
  });

  it("ignores expired offers and suppresses duplicate delivery IDs", async () => {
    const capSw = loadServiceWorker("captain.reisen.youthempowerment.in");

    // Expired ISO timestamp
    await capSw.dispatch("push", {
      data: {
        json: () => ({
          title: "Stale Offer",
          body: "Expired",
          data: {
            event_type: "new_ride_offer",
            delivery_id: "d-exp-1",
            expires_at: new Date(Date.now() - 5000).toISOString(),
          },
        }),
      },
    });
    assert.equal(capSw.shownNotifications.length, 0);

    // Same delivery_id sent twice -> displayed once
    const validOffer = {
      data: {
        json: () => ({
          title: "Live Offer",
          body: "Fresh",
          tag: "offer:live",
          data: {
            event_type: "new_ride_offer",
            delivery_id: "d-dup-1",
            expires_at: new Date(Date.now() + 60000).toISOString(),
          },
        }),
      },
    };
    await capSw.dispatch("push", validOffer);
    await capSw.dispatch("push", validOffer);
    assert.equal(capSw.shownNotifications.length, 1);

    // Duplicate already visible via registration.getNotifications()
    capSw.setExistingNotifications([{ data: { delivery_id: "d-already-shown" } }]);
    await capSw.dispatch("push", {
      data: {
        json: () => ({
          title: "Already Shown",
          data: { delivery_id: "d-already-shown" },
        }),
      },
    });
    assert.equal(capSw.shownNotifications.length, 1);
  });

  it("sanitizes notificationclick routes to prevent open redirects and cross-portal hops", async () => {
    const capSw = loadServiceWorker("captain.reisen.youthempowerment.in");
    for (const maliciousRoute of [
      "https://evil.example.com/steal",
      "//evil.example.com/steal",
      "/ride",
      "/admin",
      "javascript:alert(1)",
    ]) {
      capSw.openedUrls.length = 0;
      await capSw.dispatch("notificationclick", {
        notification: { close() {}, data: { route: maliciousRoute } },
      });
      assert.deepEqual(capSw.openedUrls, ["https://captain.reisen.youthempowerment.in/captain"]);
    }

    // Valid Captain route focuses existing client window and navigates
    capSw.setWindowClients([{ url: "https://captain.reisen.youthempowerment.in/captain" }]);
    await capSw.dispatch("notificationclick", {
      notification: { close() {}, data: { route: "/captain/rides" } },
    });
    assert.equal(capSw.focusedCount, 1);
    assert.deepEqual(capSw.navigated, ["https://captain.reisen.youthempowerment.in/captain/rides"]);

    // Customer host rejects /captain click route and defaults to /ride
    const custSw = loadServiceWorker("reisen.youthempowerment.in");
    await custSw.dispatch("notificationclick", {
      notification: { close() {}, data: { route: "/captain/earnings" } },
    });
    assert.deepEqual(custSw.openedUrls, ["https://reisen.youthempowerment.in/ride"]);
  });

  it("handles Captain and Customer notifications separately on the shared main domain", async () => {
    const mainSw = loadServiceWorker("reisen.youthempowerment.in");

    // Captain ride offer with explicit app_scope=captain gets Captain branding, urgent flags & /captain route
    await mainSw.dispatch("push", {
      data: {
        json: () => ({
          body: "New bike ride nearby",
          tag: "offer:main-1",
          data: {
            app_scope: "captain",
            event_type: "new_ride_offer",
            delivery_id: "d-main-cap-1",
            route: "/captain",
          },
        }),
      },
    });
    assert.equal(mainSw.shownNotifications.length, 1);
    assert.equal(mainSw.shownNotifications[0].title, "Reisen Captain");
    assert.equal(mainSw.shownNotifications[0].options.icon, "/icons/captain-icon-192.png");
    assert.equal(mainSw.shownNotifications[0].options.requireInteraction, true);
    assert.equal(mainSw.shownNotifications[0].options.data.app_scope, "captain");
    assert.equal(mainSw.shownNotifications[0].options.data.route, "/captain");

    // Legacy ride-offer payload without app_scope still resolves to Captain
    await mainSw.dispatch("push", {
      data: {
        json: () => ({
          body: "Legacy offer",
          tag: "offer:main-legacy",
          data: { event_type: "new_ride_offer", delivery_id: "d-main-cap-2", route: "/ride" },
        }),
      },
    });
    assert.equal(mainSw.shownNotifications[1].title, "Reisen Captain");
    assert.equal(mainSw.shownNotifications[1].options.requireInteraction, true);
    assert.equal(mainSw.shownNotifications[1].options.data.route, "/captain");

    // Customer push on main domain rejects /captain route and keeps Customer branding
    await mainSw.dispatch("push", {
      data: {
        json: () => ({
          body: "Captain arrived",
          tag: "ride:main-1",
          data: {
            app_scope: "customer",
            event_type: "captain_arrived",
            delivery_id: "d-main-cust-1",
            route: "/captain",
          },
        }),
      },
    });
    assert.equal(mainSw.shownNotifications[2].title, "Reisen");
    assert.equal(mainSw.shownNotifications[2].options.icon, "/icons/icon-192.png");
    assert.equal(mainSw.shownNotifications[2].options.requireInteraction, false);
    assert.equal(mainSw.shownNotifications[2].options.data.app_scope, "customer");
    assert.equal(mainSw.shownNotifications[2].options.data.route, "/ride");

    // Clicking a Captain notification on main domain ignores open /ride tab and opens /captain
    mainSw.setWindowClients([{ url: "https://reisen.youthempowerment.in/ride" }]);
    await mainSw.dispatch("notificationclick", {
      notification: {
        close() {},
        data: { app_scope: "captain", event_type: "new_ride_offer", route: "/captain/rides" },
      },
    });
    assert.equal(mainSw.focusedCount, 0);
    assert.deepEqual(mainSw.openedUrls, ["https://reisen.youthempowerment.in/captain/rides"]);

    // Dedicated Captain subdomain still rejects spoofed app_scope=customer payloads
    const subSw = loadServiceWorker("captain.reisen.youthempowerment.in");
    await subSw.dispatch("push", {
      data: {
        json: () => ({
          body: "Attempted cross-scope",
          tag: "spoof:1",
          data: { app_scope: "customer", event_type: "ride_accepted", delivery_id: "d-spoof-1", route: "/ride" },
        }),
      },
    });
    assert.equal(subSw.shownNotifications[0].title, "Reisen Captain");
    assert.equal(subSw.shownNotifications[0].options.data.app_scope, "captain");
    assert.equal(subSw.shownNotifications[0].options.data.route, "/captain");
  });
});

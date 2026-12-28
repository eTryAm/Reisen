import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { createRequire } from "node:module";
import { describe, it, beforeEach, afterEach } from "node:test";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const ts = require("typescript");
const nextServer = require("next/server");

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const FRONTEND_ROOT = path.resolve(__dirname, "..");

function transpileAndLoad(relPath, mocks = {}) {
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

  const wrapped = vm.runInThisContext(
    `(function (exports, require, module, __filename, __dirname) { ${outputText}\n})`,
    { filename: fullPath }
  );
  wrapped(mod.exports, localRequire, mod, fullPath, path.dirname(fullPath));
  return mod.exports;
}

const routing = transpileAndLoad("src/lib/captain-routing.ts");
const { middleware } = transpileAndLoad("src/middleware.ts", {
  "next/server": nextServer,
  "@/lib/captain-routing": routing,
});

const { NextRequest } = nextServer;

// Synthetic test-only SHA-256 fixtures (not real signing certificates).
const FP_CUSTOMER_A =
  "11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11";
const FP_CUSTOMER_B =
  "aa:bb:cc:dd:ee:ff:00:11:22:33:44:55:66:77:88:99:aa:bb:cc:dd:ee:ff:00:11:22:33:44:55:66:77:88:99";
const FP_CAPTAIN_A =
  "22:22:22:22:22:22:22:22:22:22:22:22:22:22:22:22:22:22:22:22:22:22:22:22:22:22:22:22:22:22:22:22";

function makeRequest(
  host,
  pathname = "/.well-known/assetlinks.json",
  extraHeaders = {},
  method = "GET"
) {
  const headers = new Headers(extraHeaders);
  if (host !== null) {
    headers.set("host", host);
  }
  const hasBadUrlHost =
    !host ||
    /[,@\\\s]/.test(host) ||
    host.endsWith(".") ||
    host.includes(":") && !/^[^:]+:(?:[1-9]\d{0,3}|[1-5]\d{4}|6[0-4]\d{3}|65[0-4]\d{2}|655[0-2]\d|6553[0-5])$/.test(host);
  const urlHost = hasBadUrlHost ? "placeholder.local" : host;
  return new NextRequest(`https://${urlHost}${pathname}`, {
    method,
    headers,
  });
}

describe("Digital Asset Links per-host handler", () => {
  let prevCustomer;
  let prevCaptain;

  beforeEach(() => {
    prevCustomer = process.env.CUSTOMER_ASSETLINKS_SHA256;
    prevCaptain = process.env.CAPTAIN_ASSETLINKS_SHA256;
    delete process.env.CUSTOMER_ASSETLINKS_SHA256;
    delete process.env.CAPTAIN_ASSETLINKS_SHA256;
  });

  afterEach(() => {
    if (prevCustomer === undefined) {
      delete process.env.CUSTOMER_ASSETLINKS_SHA256;
    } else {
      process.env.CUSTOMER_ASSETLINKS_SHA256 = prevCustomer;
    }
    if (prevCaptain === undefined) {
      delete process.env.CAPTAIN_ASSETLINKS_SHA256;
    } else {
      process.env.CAPTAIN_ASSETLINKS_SHA256 = prevCaptain;
    }
  });

  it("returns the Customer assetlinks JSON with proper headers and no redirects", async () => {
    process.env.CUSTOMER_ASSETLINKS_SHA256 = FP_CUSTOMER_A;
    process.env.CAPTAIN_ASSETLINKS_SHA256 = FP_CAPTAIN_A;

    const res = middleware(makeRequest("reisen.youthempowerment.in"));
    assert.equal(res.status, 200);
    assert.equal(res.headers.get("location"), null);
    assert.equal(res.headers.get("content-type"), "application/json; charset=utf-8");
    assert.equal(res.headers.get("cache-control"), "public, max-age=300");
    assert.equal(res.headers.get("vary"), "Host");
    assert.equal(res.headers.get("x-content-type-options"), "nosniff");
    assert.equal(res.headers.get("x-robots-tag"), null);

    const body = await res.json();
    assert.deepEqual(body, [
      {
        relation: ["delegate_permission/common.handle_all_urls"],
        target: {
          namespace: "android_app",
          package_name: "in.youthempowerment.reisen",
          sha256_cert_fingerprints: [FP_CUSTOMER_A],
        },
      },
    ]);
    assert.equal(JSON.stringify(body).includes(FP_CAPTAIN_A), false);
  });

  it("returns the Captain assetlinks JSON isolated from Customer fingerprints", async () => {
    process.env.CUSTOMER_ASSETLINKS_SHA256 = FP_CUSTOMER_A;
    process.env.CAPTAIN_ASSETLINKS_SHA256 = FP_CAPTAIN_A;

    const res = middleware(makeRequest("captain.reisen.youthempowerment.in"));
    assert.equal(res.status, 200);
    assert.equal(res.headers.get("location"), null);
    assert.equal(res.headers.get("content-type"), "application/json; charset=utf-8");
    assert.equal(res.headers.get("cache-control"), "public, max-age=300");
    assert.equal(res.headers.get("vary"), "Host");
    assert.equal(res.headers.get("x-content-type-options"), "nosniff");
    assert.equal(res.headers.get("x-robots-tag"), "noindex, nofollow");

    const body = await res.json();
    assert.deepEqual(body, [
      {
        relation: ["delegate_permission/common.handle_all_urls"],
        target: {
          namespace: "android_app",
          package_name: "in.youthempowerment.reisen.captain",
          sha256_cert_fingerprints: [FP_CAPTAIN_A],
        },
      },
    ]);
    assert.equal(JSON.stringify(body).includes(FP_CUSTOMER_A), false);
  });

  it("supports multiple valid comma-separated fingerprints, normalizes case, and deduplicates", async () => {
    process.env.CUSTOMER_ASSETLINKS_SHA256 = ` ${FP_CUSTOMER_A} , ${FP_CUSTOMER_B} , ${FP_CUSTOMER_B.toUpperCase()} `;

    const res = middleware(makeRequest("reisen.youthempowerment.in"));
    assert.equal(res.status, 200);
    const body = await res.json();
    assert.deepEqual(body[0].target.sha256_cert_fingerprints, [
      FP_CUSTOMER_A,
      FP_CUSTOMER_B.toUpperCase(),
    ]);
  });

  it("accepts valid ports (1-65535) and preserves uppercase hostname normalization", async () => {
    process.env.CUSTOMER_ASSETLINKS_SHA256 = FP_CUSTOMER_A;
    process.env.CAPTAIN_ASSETLINKS_SHA256 = FP_CAPTAIN_A;

    const validHosts = [
      ["reisen.youthempowerment.in:1", "in.youthempowerment.reisen"],
      ["reisen.youthempowerment.in:80", "in.youthempowerment.reisen"],
      ["REISEN.YOUTHEMPOWERMENT.IN:443", "in.youthempowerment.reisen"],
      ["reisen.youthempowerment.in:65535", "in.youthempowerment.reisen"],
      ["CAPTAIN.REISEN.YOUTHEMPOWERMENT.IN:443", "in.youthempowerment.reisen.captain"],
    ];

    for (const [host, expectedPackage] of validHosts) {
      const res = middleware(makeRequest(host));
      assert.equal(res.status, 200, `Expected 200 for Host: ${host}`);
      assert.equal(res.headers.get("location"), null);
      const body = await res.json();
      assert.equal(body[0].target.package_name, expectedPackage);
    }
  });

  it("returns 404 JSON for null, empty, trailing-dot, and invalid-port Host headers", async () => {
    process.env.CUSTOMER_ASSETLINKS_SHA256 = FP_CUSTOMER_A;
    process.env.CAPTAIN_ASSETLINKS_SHA256 = FP_CAPTAIN_A;

    const rejectedHosts = [
      null,
      "",
      "   ",
      "reisen.youthempowerment.in.",
      "captain.reisen.youthempowerment.in.",
      "reisen.youthempowerment.in:0",
      "reisen.youthempowerment.in:080",
      "reisen.youthempowerment.in:65536",
      "reisen.youthempowerment.in:99999",
      "reisen.youthempowerment.in:abc",
      "reisen.youthempowerment.in:",
      "reisen.youthempowerment.in:443:80",
      ":443",
    ];

    for (const badHost of rejectedHosts) {
      const res = middleware(makeRequest(badHost));
      assert.equal(res.status, 404, `Expected 404 for Host: ${String(badHost)}`);
      assert.equal(res.headers.get("location"), null);
      assert.equal(res.headers.get("content-type"), "application/json; charset=utf-8");
      assert.equal(res.headers.get("cache-control"), "no-store");
      assert.equal(res.headers.get("vary"), "Host");
      const text = await res.text();
      assert.equal(text.includes(FP_CUSTOMER_A), false);
      assert.equal(text.includes(FP_CAPTAIN_A), false);
    }
  });

  it("allows GET and HEAD and rejects POST and DELETE with 405", async () => {
    process.env.CUSTOMER_ASSETLINKS_SHA256 = FP_CUSTOMER_A;
    process.env.CAPTAIN_ASSETLINKS_SHA256 = FP_CAPTAIN_A;

    for (const [host, robots] of [
      ["reisen.youthempowerment.in", null],
      ["captain.reisen.youthempowerment.in", "noindex, nofollow"],
    ]) {
      for (const method of ["GET", "HEAD"]) {
        const res = middleware(
          makeRequest(host, "/.well-known/assetlinks.json", {}, method)
        );
        assert.equal(res.status, 200, `Expected 200 for ${method} ${host}`);
        assert.equal(res.headers.get("content-type"), "application/json; charset=utf-8");
        assert.equal(res.headers.get("cache-control"), "public, max-age=300");
        assert.equal(res.headers.get("vary"), "Host");
        assert.equal(res.headers.get("x-robots-tag"), robots);
      }

      for (const method of ["POST", "PUT", "PATCH", "DELETE", "OPTIONS"]) {
        const res = middleware(
          makeRequest(host, "/.well-known/assetlinks.json", {}, method)
        );
        assert.equal(res.status, 405, `Expected 405 for ${method} ${host}`);
        assert.equal(res.headers.get("allow"), "GET, HEAD");
        assert.equal(res.headers.get("cache-control"), "no-store");
        assert.equal(res.headers.get("vary"), "Host");
        assert.equal(res.headers.get("content-type"), "application/json; charset=utf-8");
        assert.equal(res.headers.get("x-content-type-options"), "nosniff");
        assert.equal(res.headers.get("x-robots-tag"), robots);
        assert.equal(res.headers.get("location"), null);
        const text = await res.text();
        assert.equal(text.includes(FP_CUSTOMER_A), false);
        assert.equal(text.includes(FP_CAPTAIN_A), false);
      }
    }
  });

  it("returns 404 JSON with no-store when env var is missing or blank", async () => {
    // Only Captain configured -> Customer must return 404 JSON (not fall through to HTML).
    process.env.CAPTAIN_ASSETLINKS_SHA256 = FP_CAPTAIN_A;

    const custRes = middleware(makeRequest("reisen.youthempowerment.in"));
    assert.equal(custRes.status, 404);
    assert.equal(custRes.headers.get("location"), null);
    assert.equal(custRes.headers.get("content-type"), "application/json; charset=utf-8");
    assert.equal(custRes.headers.get("cache-control"), "no-store");
    assert.equal(custRes.headers.get("vary"), "Host");
    const custBody = await custRes.json();
    assert.equal(typeof custBody.error, "string");
    assert.equal(JSON.stringify(custBody).includes(FP_CAPTAIN_A), false);

    // Blank Captain env var -> 404 JSON with noindex preserved.
    process.env.CAPTAIN_ASSETLINKS_SHA256 = "   ";
    const capRes = middleware(makeRequest("captain.reisen.youthempowerment.in"));
    assert.equal(capRes.status, 404);
    assert.equal(capRes.headers.get("location"), null);
    assert.equal(capRes.headers.get("content-type"), "application/json; charset=utf-8");
    assert.equal(capRes.headers.get("cache-control"), "no-store");
    assert.equal(capRes.headers.get("vary"), "Host");
    assert.equal(capRes.headers.get("x-robots-tag"), "noindex, nofollow");
  });

  it("fails closed with 404 JSON for malformed fingerprints", async () => {
    const invalidValues = [
      "NOT_A_FINGERPRINT",
      "11".repeat(32), // missing colons
      "11:11:11", // too short
      `${FP_CUSTOMER_A}:11`, // too long
      `ZZ:${FP_CUSTOMER_A.slice(3)}`, // non-hex byte
      `"${FP_CUSTOMER_A}"`, // wrapped in quotes
      `${FP_CUSTOMER_A},`, // trailing comma / empty entry
      `${FP_CUSTOMER_A}, , ${FP_CUSTOMER_B}`, // empty middle entry
      `${FP_CUSTOMER_A}, INVALID`, // valid mixed with invalid
    ];

    for (const bad of invalidValues) {
      process.env.CUSTOMER_ASSETLINKS_SHA256 = bad;
      const res = middleware(makeRequest("reisen.youthempowerment.in"));
      assert.equal(res.status, 404, `Expected 404 for value: ${bad}`);
      assert.equal(res.headers.get("content-type"), "application/json; charset=utf-8");
      assert.equal(res.headers.get("cache-control"), "no-store");
      assert.equal(res.headers.get("vary"), "Host");
      assert.equal(res.headers.get("x-content-type-options"), "nosniff");
      assert.equal(res.headers.get("location"), null);
      const text = await res.text();
      assert.equal(text.includes(FP_CUSTOMER_A), false);
    }
  });

  it("returns 404 JSON for mismatched, forged, or multi-value Host headers", async () => {
    process.env.CUSTOMER_ASSETLINKS_SHA256 = FP_CUSTOMER_A;
    process.env.CAPTAIN_ASSETLINKS_SHA256 = FP_CAPTAIN_A;

    const badHosts = [
      "example.com",
      "localhost:3000",
      "reisen-preview.vercel.app",
      "evil.reisen.youthempowerment.in",
      "reisen.youthempowerment.in, evil.com",
      "reisen.youthempowerment.in@evil.com",
    ];

    for (const badHost of badHosts) {
      const res = middleware(
        makeRequest(badHost, "/.well-known/assetlinks.json", {
          "x-forwarded-host": "reisen.youthempowerment.in",
        })
      );
      assert.equal(res.status, 404, `Expected 404 for Host: ${badHost}`);
      assert.equal(res.headers.get("location"), null);
      assert.equal(res.headers.get("content-type"), "application/json; charset=utf-8");
      assert.equal(res.headers.get("cache-control"), "no-store");
      assert.equal(res.headers.get("vary"), "Host");
      assert.equal(res.headers.get("x-content-type-options"), "nosniff");
      const text = await res.text();
      assert.equal(text.includes(FP_CUSTOMER_A), false);
      assert.equal(text.includes(FP_CAPTAIN_A), false);
    }
  });

  it("preserves existing Captain redirect and Customer pass-through behavior", () => {
    const capRoot = middleware(makeRequest("captain.reisen.youthempowerment.in", "/"));
    assert.equal(capRoot.status, 307);
    assert.equal(
      capRoot.headers.get("location"),
      "https://captain.reisen.youthempowerment.in/captain"
    );
    assert.equal(capRoot.headers.get("x-robots-tag"), "noindex, nofollow");

    for (const custPath of ["/", "/ride"]) {
      const custRes = middleware(makeRequest("reisen.youthempowerment.in", custPath));
      assert.equal(custRes.status, 200);
      assert.equal(custRes.headers.get("x-middleware-next"), "1");
      assert.equal(custRes.headers.get("x-robots-tag"), null);
    }
  });
});

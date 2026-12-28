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

const helpers = transpileAndLoad("src/lib/customer-assetlinks.ts");
const { middleware, config } = transpileAndLoad("src/middleware.ts", {
  "next/server": nextServer,
  "@/lib/customer-assetlinks": helpers,
});

const { NextRequest } = nextServer;

// Synthetic test-only SHA-256 fixtures (no real signing fingerprints).
const FP_A =
  "11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11:11";
const FP_B =
  "aa:bb:cc:dd:ee:ff:00:11:22:33:44:55:66:77:88:99:aa:bb:cc:dd:ee:ff:00:11:22:33:44:55:66:77:88:99";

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
    (host.includes(":") &&
      !/^[^:]+:(?:[1-9]\d{0,3}|[1-5]\d{4}|6[0-4]\d{3}|65[0-4]\d{2}|655[0-2]\d|6553[0-5])$/.test(
        host
      ));
  const urlHost = hasBadUrlHost ? "placeholder.local" : host;
  return new NextRequest(`https://${urlHost}${pathname}`, {
    method,
    headers,
  });
}

describe("Customer-only Digital Asset Links middleware", () => {
  let prevCustomer;

  beforeEach(() => {
    prevCustomer = process.env.CUSTOMER_ASSETLINKS_SHA256;
    delete process.env.CUSTOMER_ASSETLINKS_SHA256;
  });

  afterEach(() => {
    if (prevCustomer === undefined) {
      delete process.env.CUSTOMER_ASSETLINKS_SHA256;
    } else {
      process.env.CUSTOMER_ASSETLINKS_SHA256 = prevCustomer;
    }
  });

  it("scopes middleware matcher strictly to /.well-known/assetlinks.json", () => {
    assert.deepEqual(config.matcher, ["/.well-known/assetlinks.json"]);
  });

  it("returns valid Customer assetlinks JSON with required headers on GET and HEAD", async () => {
    process.env.CUSTOMER_ASSETLINKS_SHA256 = FP_A;

    for (const method of ["GET", "HEAD"]) {
      const res = middleware(
        makeRequest("reisen.youthempowerment.in", "/.well-known/assetlinks.json", {}, method)
      );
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
            sha256_cert_fingerprints: [FP_A],
          },
        },
      ]);
    }
  });

  it("supports multiple valid comma-separated fingerprints, normalizes case, and deduplicates", async () => {
    process.env.CUSTOMER_ASSETLINKS_SHA256 = ` ${FP_A} , ${FP_B} , ${FP_B.toUpperCase()} `;

    const res = middleware(makeRequest("reisen.youthempowerment.in"));
    assert.equal(res.status, 200);
    const body = await res.json();
    assert.deepEqual(body[0].target.sha256_cert_fingerprints, [
      FP_A,
      FP_B.toUpperCase(),
    ]);
  });

  it("accepts uppercase hostname and valid ports (1-65535)", async () => {
    process.env.CUSTOMER_ASSETLINKS_SHA256 = FP_A;

    for (const host of [
      "REISEN.YOUTHEMPOWERMENT.IN",
      "reisen.youthempowerment.in:1",
      "reisen.youthempowerment.in:80",
      "REISEN.YOUTHEMPOWERMENT.IN:443",
      "reisen.youthempowerment.in:65535",
    ]) {
      const res = middleware(makeRequest(host));
      assert.equal(res.status, 200, `Expected 200 for Host: ${host}`);
      assert.equal(res.headers.get("location"), null);
    }
  });

  it("fails closed with 404 JSON when env var is missing or blank", async () => {
    for (const val of [undefined, "", "   "]) {
      if (val === undefined) {
        delete process.env.CUSTOMER_ASSETLINKS_SHA256;
      } else {
        process.env.CUSTOMER_ASSETLINKS_SHA256 = val;
      }
      const res = middleware(makeRequest("reisen.youthempowerment.in"));
      assert.equal(res.status, 404);
      assert.equal(res.headers.get("content-type"), "application/json; charset=utf-8");
      assert.equal(res.headers.get("cache-control"), "no-store");
      assert.equal(res.headers.get("vary"), "Host");
      assert.equal(res.headers.get("x-content-type-options"), "nosniff");
      assert.equal(res.headers.get("location"), null);
    }
  });

  it("fails closed with 404 JSON for malformed fingerprints and never leaks them", async () => {
    const invalidValues = [
      "NOT_A_FINGERPRINT",
      "11".repeat(32),
      "11:11:11",
      `${FP_A}:11`,
      `ZZ:${FP_A.slice(3)}`,
      `"${FP_A}"`,
      `${FP_A},`,
      `${FP_A}, , ${FP_B}`,
      `${FP_A}, INVALID`,
    ];

    for (const bad of invalidValues) {
      process.env.CUSTOMER_ASSETLINKS_SHA256 = bad;
      const res = middleware(makeRequest("reisen.youthempowerment.in"));
      assert.equal(res.status, 404, `Expected 404 for value: ${bad}`);
      assert.equal(res.headers.get("content-type"), "application/json; charset=utf-8");
      assert.equal(res.headers.get("cache-control"), "no-store");
      assert.equal(res.headers.get("vary"), "Host");
      const text = await res.text();
      assert.equal(text.includes(FP_A), false);
    }
  });

  it("rejects unknown, malformed, and spoofed hosts without leaking the fingerprint", async () => {
    process.env.CUSTOMER_ASSETLINKS_SHA256 = FP_A;

    const badHosts = [
      null,
      "",
      "   ",
      "example.com",
      "localhost:3000",
      "reisen-preview.vercel.app",
      "captain.reisen.youthempowerment.in",
      "evil.reisen.youthempowerment.in",
      "reisen.youthempowerment.in.",
      "reisen.youthempowerment.in, evil.com",
      "reisen.youthempowerment.in@evil.com",
      "reisen.youthempowerment.in:0",
      "reisen.youthempowerment.in:080",
      "reisen.youthempowerment.in:65536",
      "reisen.youthempowerment.in:99999",
      "reisen.youthempowerment.in:abc",
      "reisen.youthempowerment.in:",
      "reisen.youthempowerment.in:443:80",
      ":443",
    ];

    for (const badHost of badHosts) {
      const res = middleware(
        makeRequest(badHost, "/.well-known/assetlinks.json", {
          "x-forwarded-host": "reisen.youthempowerment.in",
        })
      );
      assert.equal(res.status, 404, `Expected 404 for Host: ${String(badHost)}`);
      assert.equal(res.headers.get("content-type"), "application/json; charset=utf-8");
      assert.equal(res.headers.get("cache-control"), "no-store");
      assert.equal(res.headers.get("vary"), "Host");
      assert.equal(res.headers.get("x-content-type-options"), "nosniff");
      assert.equal(res.headers.get("location"), null);
      const text = await res.text();
      assert.equal(text.includes(FP_A), false);
    }
  });

  it("rejects non-GET/HEAD methods with 405, Allow: GET, HEAD, and no-store", async () => {
    process.env.CUSTOMER_ASSETLINKS_SHA256 = FP_A;

    for (const method of ["POST", "PUT", "PATCH", "DELETE", "OPTIONS"]) {
      const res = middleware(
        makeRequest("reisen.youthempowerment.in", "/.well-known/assetlinks.json", {}, method)
      );
      assert.equal(res.status, 405, `Expected 405 for method: ${method}`);
      assert.equal(res.headers.get("allow"), "GET, HEAD");
      assert.equal(res.headers.get("cache-control"), "no-store");
      assert.equal(res.headers.get("vary"), "Host");
      assert.equal(res.headers.get("content-type"), "application/json; charset=utf-8");
      assert.equal(res.headers.get("x-content-type-options"), "nosniff");
      assert.equal(res.headers.get("location"), null);
      const text = await res.text();
      assert.equal(text.includes(FP_A), false);
    }
  });

  it("passes non-assetlinks paths through untouched if ever invoked", () => {
    const res = middleware(makeRequest("reisen.youthempowerment.in", "/ride"));
    assert.equal(res.status, 200);
    assert.equal(res.headers.get("x-middleware-next"), "1");
  });
});

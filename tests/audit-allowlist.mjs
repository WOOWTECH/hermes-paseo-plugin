#!/usr/bin/env node
// Locked dependency audit with a narrow, expiring allowlist.
//
// Usage: node tests/audit-allowlist.mjs <prefix>
//   Runs `npm audit --omit=dev --json --prefix <prefix>` and fails on every
//   finding except the advisories listed below, and only before their expiry.
//   Pass --report <file> to judge a saved `npm audit --json` report instead.
//
// Each entry must name the advisory, the only package it may hit, why the
// plugin is not affected, and an expiry. After the expiry the advisory counts
// as a normal finding again. Do not add entries without the owner's approval.
import { spawnSync } from 'node:child_process';
import { readFileSync, realpathSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

export const ALLOWLIST = [
  {
    advisory: 'GHSA-fchq-xxfc-3c5m',
    package: 'hono',
    expires: '2027-01-31',
    reason:
      'Low severity; affects only hono/aws-lambda and hono/lambda-edge Host handling. ' +
      'Nothing in the runtime imports those adapters (hono is pulled in by @hono/node-server ' +
      'for the MCP SDK). Fix is hono 4.13.26, which needs a new runtime revision; tracked ' +
      'as a follow-up. Approved by the owner on 2026-12-23 for 0.1.5-rc.5.',
  },
];

const advisoryId = (via) => {
  const url = typeof via.url === 'string' ? via.url : '';
  const m = url.match(/\/(GHSA-[0-9a-z]{4}-[0-9a-z]{4}-[0-9a-z]{4})$/);
  return m ? m[1] : null;
};

// Returns { ok, allowed: [...], blocking: [...] } for an `npm audit --json` report.
export function judge(report, today = new Date().toISOString().slice(0, 10), allowlist = ALLOWLIST) {
  const vulns = report?.vulnerabilities;
  if (report?.auditReportVersion !== 2 || !vulns || typeof vulns !== 'object' || Array.isArray(vulns)) {
    return { ok: false, allowed: [], blocking: ['report has no vulnerabilities map (unexpected npm audit format)'] };
  }
  const active = allowlist.filter((e) => today <= e.expires);
  const isAllowedAdvisory = (pkg, via) =>
    active.some((e) => e.package === pkg && e.advisory === advisoryId(via));

  // A package is tolerated when every direct advisory on it is allowlisted and
  // every package it inherits from (string `via`) is itself tolerated.
  const tolerated = new Set();
  let changed = true;
  while (changed) {
    changed = false;
    for (const [name, v] of Object.entries(vulns)) {
      if (tolerated.has(name)) continue;
      const via = Array.isArray(v.via) ? v.via : [];
      if (via.length === 0) continue;
      const fine = via.every((x) => (typeof x === 'string' ? tolerated.has(x) : isAllowedAdvisory(name, x)));
      if (fine) {
        tolerated.add(name);
        changed = true;
      }
    }
  }
  const allowed = [];
  const blocking = [];
  for (const [name, v] of Object.entries(vulns)) {
    const ids = (v.via || []).map((x) => (typeof x === 'string' ? `via ${x}` : advisoryId(x) || x.title || '?'));
    (tolerated.has(name) ? allowed : blocking).push(`${name} (${v.severity}): ${ids.join(', ')}`);
  }
  return { ok: blocking.length === 0, allowed, blocking };
}

function main(argv) {
  const ri = argv.indexOf('--report');
  let report;
  if (ri !== -1) {
    report = JSON.parse(readFileSync(argv[ri + 1], 'utf8'));
  } else {
    const prefix = argv[0];
    if (!prefix) {
      console.error('usage: audit-allowlist.mjs <prefix> | --report <file>');
      return 2;
    }
    const r = spawnSync('npm', ['audit', '--omit=dev', '--json', '--prefix', prefix], { encoding: 'utf8' });
    try {
      report = JSON.parse(r.stdout);
    } catch {
      console.error(r.stderr || r.error?.message || 'npm audit produced no JSON');
      return 2;
    }
  }
  const { ok, allowed, blocking } = judge(report);
  for (const line of allowed) console.log(`allowed (listed, not expired): ${line}`);
  for (const line of blocking) console.log(`BLOCKING: ${line}`);
  for (const e of ALLOWLIST) console.log(`allowlist: ${e.advisory} on ${e.package} until ${e.expires}`);
  console.log(ok ? 'audit ok' : 'audit failed');
  return ok ? 0 : 1;
}

if (process.argv[1] && realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)) {
  process.exitCode = main(process.argv.slice(2));
}

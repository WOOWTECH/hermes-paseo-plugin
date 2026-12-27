import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, writeFileSync, copyFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { judge, ALLOWLIST } from './audit-allowlist.mjs';

const SCRIPT = join(dirname(fileURLToPath(import.meta.url)), 'audit-allowlist.mjs');

const adv = (id, name, severity = 'low') => ({
  source: 1, name, title: 't', url: `https://github.com/advisories/${id}`, severity, range: '<9',
});
const report = (vulns) => ({ auditReportVersion: 2, vulnerabilities: vulns });
const HONO = { severity: 'low', via: [adv('GHSA-fchq-xxfc-3c5m', 'hono')], effects: [] };
// The production list is empty since rc.6; judge() is exercised against this fixture entry.
const FIXTURE = [{ advisory: 'GHSA-fchq-xxfc-3c5m', package: 'hono', expires: '2027-01-31', reason: 'fixture entry shaped like the retired rc.5 exemption' }];
const judgeFixture = (rep, day) => judge(rep, day, FIXTURE);

test('rc.6 runtime audit needs no exception: the production allowlist is empty', () => {
  assert.deepEqual(ALLOWLIST, []);
  assert.equal(judge(report({ hono: HONO }), '2026-12-27').ok, false, 'the retired hono exemption no longer applies');
});

test('allowlist entries are narrow and expiring', () => {
  for (const e of [...ALLOWLIST, ...FIXTURE]) {
    assert.match(e.advisory, /^GHSA-[0-9a-z]{4}-[0-9a-z]{4}-[0-9a-z]{4}$/);
    assert.match(e.expires, /^\d{4}-\d{2}-\d{2}$/);
    assert.ok(e.package && e.reason.length > 40);
    assert.ok(e.expires <= '2027-01-31', 'no entry may outlive the approved expiry');
  }
});

test('the approved hono advisory passes before expiry', () => {
  const r = judgeFixture(report({ hono: HONO }), '2026-12-23');
  assert.equal(r.ok, true);
  assert.equal(r.allowed.length, 1);
});

test('the same advisory fails after expiry', () => {
  const r = judgeFixture(report({ hono: HONO }), '2027-02-01');
  assert.equal(r.ok, false);
  assert.match(r.blocking[0], /hono/);
});

test('packages that only inherit the allowed advisory pass', () => {
  const r = judgeFixture(report({ hono: HONO, '@hono/node-server': { severity: 'low', via: ['hono'] } }), '2026-12-23');
  assert.equal(r.ok, true);
});

test('any other advisory on hono still fails', () => {
  const r = judgeFixture(report({
    hono: { severity: 'moderate', via: [adv('GHSA-fchq-xxfc-3c5m', 'hono'), adv('GHSA-aaaa-bbbb-cccc', 'hono', 'moderate')] },
  }), '2026-12-23');
  assert.equal(r.ok, false);
});

test('the allowed id on a different package fails', () => {
  const r = judgeFixture(report({ express: { severity: 'low', via: [adv('GHSA-fchq-xxfc-3c5m', 'express')] } }), '2026-12-23');
  assert.equal(r.ok, false);
});

test('an unrelated package and its dependants fail', () => {
  const r = judgeFixture(report({
    hono: HONO,
    qs: { severity: 'high', via: [adv('GHSA-zzzz-yyyy-xxxx', 'qs', 'high')] },
    express: { severity: 'high', via: ['qs'] },
  }), '2026-12-23');
  assert.equal(r.ok, false);
  assert.equal(r.blocking.length, 2);
});

test('a clean report passes and a malformed one fails', () => {
  assert.equal(judgeFixture(report({}), '2026-12-23').ok, true);
  assert.equal(judge({}, '2026-12-23').ok, false);
  assert.equal(judge({ auditReportVersion: 2, vulnerabilities: [] }, '2026-12-23').ok, false);
  assert.equal(judge({ auditReportVersion: 1, vulnerabilities: {} }, '2026-12-23').ok, false);
});

test('the CLI exits nonzero on a blocking report, also from an unusual path', (t) => {
  const dir = mkdtempSync(join(tmpdir(), 'audit allow #%20 中文-'));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  const copy = join(dir, 'audit-allowlist.mjs');
  copyFileSync(SCRIPT, copy);
  const bad = join(dir, 'bad.json');
  writeFileSync(bad, JSON.stringify(report({ qs: { severity: 'high', via: [adv('GHSA-zzzz-yyyy-xxxx', 'qs', 'high')] } })));
  const good = join(dir, 'good.json');
  writeFileSync(good, JSON.stringify(report({})));
  for (const script of [SCRIPT, copy]) {
    const b = spawnSync(process.execPath, [script, '--report', bad], { encoding: 'utf8' });
    assert.equal(b.status, 1, b.stdout + b.stderr);
    assert.match(b.stdout, /BLOCKING: qs/);
    const g = spawnSync(process.execPath, [script, '--report', good], { encoding: 'utf8' });
    assert.equal(g.status, 0, g.stdout + g.stderr);
    assert.match(g.stdout, /audit ok/);
  }
});

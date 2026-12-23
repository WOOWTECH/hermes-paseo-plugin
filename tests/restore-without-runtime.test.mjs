// A backup that leaves out the installed Paseo runtime (HERMES_HOME/plugin-data/hermes-paseo/runtime), as the
// Woow HA add-on's backup_exclude does from 0.1.19 on, restores to a profile that installs the runtime again on its
// next start and keeps everything else: state, choices, daemon identity. The runtime holds node_modules/.bin links,
// and the PaaS import refuses any backup that carries a link.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { runtimeDirectory, runtimeReady, RUNTIME_REVISION } from '../src/runtime-layout.mjs';
import { locations, readState } from '../src/state.mjs';
import { activate, status } from '../src/runtime.mjs';
import { fixture } from './runtime-fixtures.mjs';
import { installingNpm, stopFakeDaemons } from './fake-runtime.mjs';
import { BRAND_SERVER_PATH } from '../src/brand-identity-patch.mjs';
import { isolateFixtureProcesses, SCOPE_ENV } from './fixture-processes.mjs';

// The profile layout of the add-on: nothing but HOME and HERMES_HOME is set, so every path is the default one.
// Processes outside the fixture (a CI runner's own same-UID services) are not looked at, as in release-fixtures.mjs:
// the plugin rightly refuses to remove a runtime it cannot prove unused, and such a process would make it refuse here.
function addonProfile(t) {
  const f = fixture();
  delete process.env.HERMES_PASEO_STATE_DIR; delete process.env.HERMES_PASEO_RUNTIME_DIR;
  const savedScope = process.env[SCOPE_ENV];
  process.env[SCOPE_ENV] = f.dir;
  const processes = isolateFixtureProcesses(f.dir);
  const trace = path.join(f.dir, 'trace.log');
  const marker = installingNpm(f.dir, trace), loc = locations();
  process.env.FAKE_PASEO_SERVER_FILE = path.join(runtimeDirectory(loc), BRAND_SERVER_PATH);
  t.after(() => {
    stopFakeDaemons(loc); processes.close();
    savedScope === undefined ? delete process.env[SCOPE_ENV] : process.env[SCOPE_ENV] = savedScope;
    f.close();
  });
  return { f, loc, marker };
}
const npmRuns = marker => fs.existsSync(marker) ? fs.readFileSync(marker, 'utf8').trim().split('\n').filter(Boolean).length : 0;
const gone = pid => !fs.existsSync(`/proc/${pid}`);

/** What a cold backup sees: the add-on container stops (s6 sends SIGTERM first) without the plugin being stopped, so
 * the state still says running. A record from an earlier container whose PID is alive in the new one is covered by
 * runtime.test.mjs ('stale lock from an earlier container ...'). */
async function containerStops(loc) {
  const { pid } = JSON.parse(fs.readFileSync(path.join(loc.paseoHome, 'paseo.pid'), 'utf8'));
  process.kill(pid, 'SIGTERM');
  for (let i = 0; i < 400 && !gone(pid); i++) await new Promise(resolve => setTimeout(resolve, 10));
  assert.equal(gone(pid), true);
  assert.equal(readState().phase, 'running');
}

/** Every file below `root` with its bytes, except the runtime directory: what the backup carries. */
function backedUp(root, runtime) {
  const result = {};
  const walk = dir => {
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const file = path.join(dir, entry.name);
      if (file === runtime) continue;
      assert.equal(entry.isSymbolicLink(), false, `a link outside the runtime would still be refused: ${file}`);
      if (entry.isDirectory()) walk(file);
      else if (!/\.(lock|guard)$/.test(entry.name) && entry.name !== 'paseo.pid') result[path.relative(root, file)] = fs.readFileSync(file, 'utf8');
    }
  };
  walk(root);
  return result;
}

test('the add-on excludes exactly the directory where the plugin installs its runtime', t => {
  const { loc } = addonProfile(t);
  assert.equal(loc.runtimeDir, path.join(process.env.HERMES_HOME, 'plugin-data/hermes-paseo/runtime'));
  assert.equal(loc.stateDir, path.join(process.env.HERMES_HOME, 'plugin-data/hermes-paseo'));
  assert.equal(path.dirname(path.dirname(runtimeDirectory(loc))), loc.runtimeDir);
  // The daemon's own home sits beside it, not below it: it is member data and stays in the backup.
  assert.equal(path.relative(loc.runtimeDir, loc.paseoHome).startsWith('..'), true);
});

test('restored without its runtime, the plugin installs it again on the next start and keeps the rest', async t => {
  const { loc, marker } = addonProfile(t);
  await activate();
  assert.equal(npmRuns(marker), 1);
  assert.equal(runtimeReady(loc), true);
  // Member data that lives beside the runtime: the daemon identity, a name choice.
  fs.writeFileSync(path.join(loc.paseoHome, 'daemon-keypair.json'), '{"fixture":"identity"}\n', { mode: 0o600 });
  fs.writeFileSync(path.join(loc.stateDir, 'preferences.json'), '{"name":"Living room"}\n', { mode: 0o600 });
  const before = readState();
  await containerStops(loc);
  const carried = backedUp(process.env.HERMES_HOME, loc.runtimeDir);
  assert.ok(Object.keys(carried).some(name => name.endsWith('daemon-keypair.json')));

  // Restore: the same files, no runtime.
  fs.rmSync(loc.runtimeDir, { recursive: true, force: true });
  const restored = await status();
  assert.equal(restored.installed, false);
  assert.equal(restored.prepare.stage, 'pending');
  assert.equal(restored.enabled, true);
  // The host adapter starts a plugin by itself only from these two phases.
  assert.ok(['not_installed', 'stopped'].includes(restored.phase), restored.phase);
  assert.equal(restored.daemon.running, false);

  const started = await activate();
  assert.equal(npmRuns(marker), 2, 'the runtime is installed again');
  assert.equal(runtimeReady(loc), true);
  assert.equal(started.daemon.running, true);
  assert.equal(started.phase, 'running');
  assert.equal(readState().installationId, before.installationId);
  assert.equal(readState().installedRuntimeRevision, RUNTIME_REVISION);
  const after = backedUp(process.env.HERMES_HOME, loc.runtimeDir);
  for (const name of ['plugin-data/hermes-paseo/daemon/daemon-keypair.json', 'plugin-data/hermes-paseo/preferences.json']) {
    assert.equal(typeof carried[name], 'string', name);
    assert.equal(after[name], carried[name], name);
  }
});

test('without network the reinstall fails cleanly, leaves nothing that looks ready, and a later start recovers', async t => {
  // First install with a working npm, then lose the runtime as a restore does.
  const { f, loc } = addonProfile(t);
  const npm = path.join(f.dir, 'bin/npm'), working = fs.readFileSync(npm);
  await activate();
  await containerStops(loc);
  fs.rmSync(loc.runtimeDir, { recursive: true, force: true });
  const installationId = readState().installationId;
  // npm ci fails (no registry): the start reports it and keeps the state.
  fs.writeFileSync(npm, '#!/bin/sh\nexit 1\n');
  await assert.rejects(activate(), error => error.code === 'RUNTIME_INSTALL_FAILED');
  const failed = await status();
  assert.equal(failed.installed, false);
  assert.equal(failed.prepare.stage, 'failed');
  assert.equal(failed.prepare.code, 'RUNTIME_INSTALL_FAILED');
  assert.equal(fs.existsSync(runtimeDirectory(loc)), false, 'a failed attempt is removed');
  assert.equal(readState().installationId, installationId);
  // Network back: the next start installs and runs.
  fs.writeFileSync(npm, working);
  const started = await activate();
  assert.equal(started.daemon.running, true);
  assert.equal(runtimeReady(loc), true);
  assert.equal(readState().runtimeInstall, null);
});

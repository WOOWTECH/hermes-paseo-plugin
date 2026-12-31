// The rc.2/rc.3 (r3) and rc.4/rc.5 (r4) runtimes must remain controllable while their replacement is prepared.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {prepare,status,deactivate} from '../src/runtime.mjs';
import {processIdentity} from '../src/state.mjs';
import {priorRuntimeDirectory,pruneUnusedPriorReleases,runtimeDirectory} from '../src/runtime-layout.mjs';
import {fixture,ownedHome,writeCurrentTree,seedPriorRelease,fakeSupervisor,lifecycleModules,handled,fakeNpm} from './release-fixtures.mjs';

const previousLock='523d451cc096c7ded2e8a92c3107021d48fc6768cdfc543e94b68a134649f240';
const previousRevision='0.11.2-r3-'+previousLock.slice(0,12);
function previousRuntime(loc) {
 const root=path.join(loc.runtimeDir,'releases',previousRevision);
 writeCurrentTree(root,{modules:lifecycleModules('previous-r3')});
 fs.writeFileSync(path.join(root,'.hermes-paseo-runtime.json'),JSON.stringify({revision:previousRevision,lockSha256:previousLock}));
 return root;
}

test('rc.3 daemon keeps its own control modules and identity through security-runtime preparation and stop',async t=>{
 const f=fixture();t.after(()=>f.close());const loc=ownedHome(),oldRoot=previousRuntime(loc);
 fakeNpm(f,{tree:{modules:lifecycleModules('replacement')}});
 const {child}=await fakeSupervisor(f,loc.paseoHome,{HERMES_PASEO_RUNTIME_REVISION:previousRevision});
 const files=['config.json','server-id','keys.json'].map(name=>path.join(loc.paseoHome,name));
 files.push(path.join(loc.stateDir,'connection.json'));
 const bytes=['{"version":1}','fixture-server-id','fixture-key-material','{"target":"woowtech"}'];
 files.forEach((file,i)=>fs.writeFileSync(file,bytes[i]));
 for(const prepared of [false,true]) {
  if(prepared)assert.equal((await prepare()).installed,true);
  const shown=await status();
  assert.equal(shown.daemon.running,true);
  assert.equal(shown.diagnosticCode,'RESTART_REQUIRED');
  assert.equal(priorRuntimeDirectory(loc,previousRevision),oldRoot);
  assert.ok(processIdentity(child.pid));
  files.forEach((file,i)=>assert.equal(fs.readFileSync(file,'utf8'),bytes[i]));
 }
 assert.notEqual(oldRoot,runtimeDirectory(loc));
 assert.doesNotMatch(handled(loc,'read-by')+handled(loc,'client-by'),/replacement/);
 await deactivate();assert.equal(handled(loc,'stopped-by'),'previous-r3');
 assert.equal(fs.existsSync(oldRoot),true);
});

test('security refresh retains r3 and r2 rollback releases; forged r3 receipts cannot authorize control',t=>{
 const f=fixture();t.after(()=>f.close());const loc=ownedHome(),r3=previousRuntime(loc);
 const r2=seedPriorRelease(loc);
 assert.equal(priorRuntimeDirectory(loc,previousRevision),r3);
 pruneUnusedPriorReleases(loc);
 for(const root of [r2.root,r3])assert.equal(fs.existsSync(root),true);
 fs.writeFileSync(path.join(r3,'.hermes-paseo-runtime.json'),JSON.stringify({revision:previousRevision,lockSha256:'0'.repeat(64)}));
 assert.equal(priorRuntimeDirectory(loc,previousRevision),null);
 assert.deepEqual(pruneUnusedPriorReleases(loc),[]);
 assert.equal(fs.existsSync(r3),true);
});

// 0.1.5-rc.6 (r5, hono 4.13.28 / @hono/node-server 2.1.13): an rc.4/rc.5 daemon keeps its own r4 modules.
const r4Lock='6ed7631fdc1bcceb45c5e58602d223c2c29f981b1a07decbd5f469f614bbd380';
const r4Revision='0.11.2-r4-'+r4Lock.slice(0,12);
function r4Runtime(loc) {
 const root=path.join(loc.runtimeDir,'releases',r4Revision);
 writeCurrentTree(root,{modules:lifecycleModules('previous-r4')});
 fs.writeFileSync(path.join(root,'.hermes-paseo-runtime.json'),JSON.stringify({revision:r4Revision,lockSha256:r4Lock}));
 return root;
}

test('rc.5 daemon keeps its own r4 control modules and identity through r5 preparation and stop',async t=>{
 const f=fixture();t.after(()=>f.close());const loc=ownedHome(),oldRoot=r4Runtime(loc);
 fakeNpm(f,{tree:{modules:lifecycleModules('replacement')}});
 const {child}=await fakeSupervisor(f,loc.paseoHome,{HERMES_PASEO_RUNTIME_REVISION:r4Revision});
 const files=['config.json','server-id','keys.json'].map(name=>path.join(loc.paseoHome,name));
 files.push(path.join(loc.stateDir,'connection.json'));
 const bytes=['{"version":1}','fixture-server-id','fixture-key-material','{"target":"woowtech"}'];
 files.forEach((file,i)=>fs.writeFileSync(file,bytes[i]));
 for(const prepared of [false,true]) {
  if(prepared)assert.equal((await prepare()).installed,true);
  const shown=await status();
  assert.equal(shown.daemon.running,true);
  assert.equal(shown.diagnosticCode,'RESTART_REQUIRED');
  assert.equal(priorRuntimeDirectory(loc,r4Revision),oldRoot);
  assert.ok(processIdentity(child.pid));
  files.forEach((file,i)=>assert.equal(fs.readFileSync(file,'utf8'),bytes[i]));
 }
 assert.notEqual(oldRoot,runtimeDirectory(loc));
 assert.match(runtimeDirectory(loc),/0\.11\.2-r6-[0-9a-f]{12}$/);
 assert.doesNotMatch(handled(loc,'read-by')+handled(loc,'client-by'),/replacement/);
 await deactivate();assert.equal(handled(loc,'stopped-by'),'previous-r4');
 assert.equal(fs.existsSync(oldRoot),true);
});

test('r5 refresh retains r4, r3 and r2 rollback releases; forged r4 receipts cannot authorize control',t=>{
 const f=fixture();t.after(()=>f.close());const loc=ownedHome(),r4=r4Runtime(loc),r3=previousRuntime(loc);
 const r2=seedPriorRelease(loc);
 assert.equal(priorRuntimeDirectory(loc,r4Revision),r4);
 pruneUnusedPriorReleases(loc);
 for(const root of [r2.root,r3,r4])assert.equal(fs.existsSync(root),true);
 fs.writeFileSync(path.join(r4,'.hermes-paseo-runtime.json'),JSON.stringify({revision:r4Revision,lockSha256:'0'.repeat(64)}));
 assert.equal(priorRuntimeDirectory(loc,r4Revision),null);
 assert.deepEqual(pruneUnusedPriorReleases(loc),[]);
 assert.equal(fs.existsSync(r4),true);
});

// 0.1.5-rc.7 (r6, ws 8.23.4): an rc.6 daemon keeps its own r5 modules; r5, r4, r3 and r2 stay for rollback.
const r5Lock='fbfb054550590e629cb13dbf80aa98002d6bb674bf612687b0da9e2df5a4d8d7';
const r5Revision='0.11.2-r5-'+r5Lock.slice(0,12);
function r5Runtime(loc) {
 const root=path.join(loc.runtimeDir,'releases',r5Revision);
 writeCurrentTree(root,{modules:lifecycleModules('previous-r5')});
 fs.writeFileSync(path.join(root,'.hermes-paseo-runtime.json'),JSON.stringify({revision:r5Revision,lockSha256:r5Lock}));
 return root;
}

test('rc.6 daemon keeps its own r5 control modules and identity through r6 preparation and stop',async t=>{
 const f=fixture();t.after(()=>f.close());const loc=ownedHome(),oldRoot=r5Runtime(loc);
 fakeNpm(f,{tree:{modules:lifecycleModules('replacement')}});
 const {child}=await fakeSupervisor(f,loc.paseoHome,{HERMES_PASEO_RUNTIME_REVISION:r5Revision});
 const files=['config.json','server-id','keys.json'].map(name=>path.join(loc.paseoHome,name));
 files.push(path.join(loc.stateDir,'connection.json'));
 const bytes=['{"version":1}','fixture-server-id','fixture-key-material','{"target":"woowtech"}'];
 files.forEach((file,i)=>fs.writeFileSync(file,bytes[i]));
 for(const prepared of [false,true]) {
  if(prepared)assert.equal((await prepare()).installed,true);
  const shown=await status();
  assert.equal(shown.daemon.running,true);
  assert.equal(shown.diagnosticCode,'RESTART_REQUIRED');
  assert.equal(priorRuntimeDirectory(loc,r5Revision),oldRoot);
  assert.ok(processIdentity(child.pid));
  files.forEach((file,i)=>assert.equal(fs.readFileSync(file,'utf8'),bytes[i]));
 }
 assert.notEqual(oldRoot,runtimeDirectory(loc));
 assert.match(runtimeDirectory(loc),/0\.11\.2-r6-[0-9a-f]{12}$/);
 assert.doesNotMatch(handled(loc,'read-by')+handled(loc,'client-by'),/replacement/);
 await deactivate();assert.equal(handled(loc,'stopped-by'),'previous-r5');
 assert.equal(fs.existsSync(oldRoot),true);
});

test('r6 refresh retains r5, r4, r3 and r2 rollback releases; forged r5 receipts cannot authorize control',t=>{
 const f=fixture();t.after(()=>f.close());const loc=ownedHome(),r5=r5Runtime(loc),r4=r4Runtime(loc),r3=previousRuntime(loc);
 const r2=seedPriorRelease(loc);
 assert.equal(priorRuntimeDirectory(loc,r5Revision),r5);
 pruneUnusedPriorReleases(loc);
 for(const root of [r2.root,r3,r4,r5])assert.equal(fs.existsSync(root),true);
 fs.writeFileSync(path.join(r5,'.hermes-paseo-runtime.json'),JSON.stringify({revision:r5Revision,lockSha256:'0'.repeat(64)}));
 assert.equal(priorRuntimeDirectory(loc,r5Revision),null);
 assert.deepEqual(pruneUnusedPriorReleases(loc),[]);
 assert.equal(fs.existsSync(r5),true);
});

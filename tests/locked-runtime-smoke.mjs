// Run after a real `npm ci --prefix runtime --omit=dev`. Loopback/fixtures only.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {createRequire} from 'node:module';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {spawnSync} from 'node:child_process';
import {once} from 'node:events';
import {applyBrandIdentityPatch,ORIGINAL_BRAND_SERVER_SHA256} from '../src/brand-identity-patch.mjs';
import {createHash} from 'node:crypto';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../runtime');
const require=createRequire(path.join(root,'package.json'));
const lock=JSON.parse(fs.readFileSync(path.join(root,'package-lock.json')));
for(const [name,version] of Object.entries({'@getpaseo/cli':'0.11.2','@getpaseo/server':'0.11.2','cross-spawn':'7.1.1','semver':'7.8.6','ws':'8.23.4','hono':'4.13.28','@hono/node-server':'2.1.13'})) {
 assert.equal(JSON.parse(fs.readFileSync(path.join(root,'node_modules',name,'package.json'))).version,version);
 assert.equal(lock.packages['node_modules/'+name].version,version);
}
console.log('locked package versions verified');
const cli=spawnSync(process.execPath,[path.join(root,'node_modules/@getpaseo/cli/bin/paseo'),'--version'],{encoding:'utf8',timeout:30000});
assert.equal(cli.status,0,cli.stderr);assert.equal(cli.stdout.trim(),'0.11.2');
console.log('CLI version verified');
for(const file of ['@getpaseo/cli/dist/utils/client.js','@getpaseo/server/dist/server/server/config.js','@getpaseo/server/dist/server/server/daemon-instance.js','@getpaseo/server/dist/server/server/pid-lock.js']) {
 await import(pathToFileURL(path.join(root,'node_modules',file)).href);
}
console.log('real control modules imported');
const crossSpawn=require('cross-spawn');
const child=crossSpawn.sync(process.execPath,['-e','process.stdout.write(process.argv[1])','fixture literal $HOME'],{encoding:'utf8',timeout:10000});
assert.equal(child.status,0,child.stderr);assert.equal(child.stdout,'fixture literal $HOME');
const semver=require('semver');assert.equal(semver.satisfies('0.23.6','>=0.23.6'),true);assert.equal(semver.satisfies('0.22.5','>=0.23.6'),false);
console.log('cross-spawn and semver verified');
const {WebSocket,WebSocketServer}=require('ws');
const server=new WebSocketServer({host:'127.0.0.1',port:0});
let client;
try {
 server.on('connection',socket=>socket.on('message',data=>socket.send(data)));
 await once(server,'listening');client=new WebSocket('ws://127.0.0.1:'+server.address().port);
 await once(client,'open');const reply=once(client,'message');client.send(JSON.stringify({type:'fixture',payload:'roundtrip'}));
 assert.deepEqual(JSON.parse(String((await reply)[0])),{type:'fixture',payload:'roundtrip'});
} finally {
 if(client){client.terminate();await once(client,'close');}
 for(const socket of server.clients)socket.terminate();
 await new Promise((resolve,reject)=>server.close(error=>error?reject(error):resolve()));
}
console.log('ws loopback verified');
// hono 4.13.28 / @hono/node-server 2.1.13 (GHSA-fchq-xxfc-3c5m and later fixes): loopback only.
{
 const {Hono}=require('hono');const {serve}=require('@hono/node-server');
 const app=new Hono();app.get('/fixture',c=>c.json({ok:true}));
 const http=serve({fetch:app.fetch,hostname:'127.0.0.1',port:0});
 try {
  if(!http.listening)await once(http,'listening');
  const base='http://127.0.0.1:'+http.address().port;
  const got=await fetch(base+'/fixture');assert.equal(got.status,200);assert.deepEqual(await got.json(),{ok:true});
  const head=await fetch(base+'/fixture',{method:'HEAD'});assert.equal(head.status,200);assert.equal(await head.text(),'');
 } finally {await new Promise(resolve=>http.close(()=>resolve()));}
}
console.log('hono node-server loopback verified');
const fixture=fs.mkdtempSync(path.join(os.tmpdir(),'hermes-locked-runtime-'));
try {
 const relative='node_modules/@getpaseo/server/dist/server/server/websocket-server.js';
 const bytes=fs.readFileSync(path.join(root,relative));
 assert.equal(createHash('sha256').update(bytes).digest('hex'),ORIGINAL_BRAND_SERVER_SHA256);
 const file=path.join(fixture,relative);fs.mkdirSync(path.dirname(file),{recursive:true});fs.writeFileSync(file,bytes);
 applyBrandIdentityPatch(fixture);const patched=fs.readFileSync(file,'utf8');
 assert.ok(patched.includes('brand: agentConnectBrand,'));
 assert.equal(fs.readFileSync(path.join(root,relative)).equals(bytes),true);
} finally {fs.rmSync(fixture,{recursive:true,force:true});}
console.log('Locked Paseo 0.11.2: CLI, control imports, cross-spawn literal arguments, semver, ws loopback, hono node-server loopback, exact brand patch passed. No daemon, pairing, relay or model calls.');

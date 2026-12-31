import test, { afterEach } from 'node:test';
import assert from 'node:assert/strict';
import { Session, session } from './src/auth/session.ts';
import { completeKeycloakCallback, startKeycloakLogin, refreshKeycloakToken, buildKeycloakLogoutUrl } from './src/auth/pkce.ts';
import { LatestRequest, scopeKey, declaration } from './src/api/scope.ts';
import { createClient } from './src/api/client.ts';

const originalFetch = globalThis.fetch;
afterEach(() => {
  globalThis.fetch = originalFetch;
  session.reset();
  session.onRejected = undefined;
  delete globalThis.window;
  delete globalThis.sessionStorage;
});

test('logout aborts refresh and drops even a late success', async () => {
  const auth = new Session();
  const delayed = Promise.withResolvers();
  const signal = auth.signal;
  const flight = auth.refresh(() => delayed.promise, assert.fail, assert.fail);
  auth.reset();
  assert.ok(signal.aborted);
  delayed.resolve('old');
  await flight;
});

test('single flight refresh rotates tokens and ignores ID token data', async () => {
  const auth = new Session();
  let calls = 0;
  globalThis.fetch = async (_, init) => {
    calls++;
    assert.equal(init.body.get('grant_type'), 'refresh_token');
    return Response.json({access_token:'next', refresh_token:'rotated', expires_in:60, id_token:'unused'});
  };
  let accepted;
  const run = () => auth.refresh(signal => refreshKeycloakToken('old', signal), v => { accepted = v; }, assert.fail);
  const flight = run();
  assert.equal(run(), flight);
  await flight;
  assert.equal(calls, 1);
  assert.equal(accepted.accessToken, 'next');
  assert.equal(accepted.refreshToken, 'rotated');
  assert.ok(!('idToken' in accepted));
});

test('terminal refresh failure clears the current generation', async () => {
  const auth = new Session();
  globalThis.fetch = async () => Response.json({error_description:'private'}, {status:400});
  const signal = auth.signal;
  await auth.refresh(s => refreshKeycloakToken('old', s), assert.fail, () => auth.reset());
  assert.ok(signal.aborted);
});

test('old failure cannot reject a new session or clear its flight', async () => {
  const auth = new Session();
  const old = Promise.withResolvers();
  const next = Promise.withResolvers();
  const first = auth.refresh(() => old.promise, assert.fail, assert.fail);
  auth.reset();
  let result;
  const second = auth.refresh(() => next.promise, v => { result = v; }, assert.fail);
  old.reject(Error());
  await first;
  assert.equal(auth.refresh(assert.fail, assert.fail, assert.fail), second);
  next.resolve('current');
  await second;
  assert.equal(result, 'current');
});

async function login() {
  const store = new Map();
  globalThis.sessionStorage = {
    getItem: k => store.get(k), setItem: (k,v) => store.set(k,v), removeItem: k => store.delete(k),
  };
  let url;
  globalThis.window = {location:{origin:'http://localhost:5173', assign: value => { url = new URL(value); }}};
  await startKeycloakLogin(session.signal);
  assert.equal(url.searchParams.get('code_challenge_method'), 'S256');
  assert.ok(!new URL(buildKeycloakLogoutUrl()).searchParams.has('id_token_hint'));
  return {store, state:url.searchParams.get('state')};
}

const callback = query => completeKeycloakCallback(query, session.signal);
test('state is checked for success and error, provider details stay private', async () => {
  const {store,state} = await login();
  globalThis.fetch = assert.fail;
  for (const query of ['code=a&state=bad','error=failed&state=bad','code=a&state='+state+'&state=bad']) {
    await assert.rejects(callback(query), /Invalid or expired/);
    assert.equal(store.size, 1);
  }
  await assert.rejects(callback('state='+state+'&error=failed&error_description=private'),
    e => !e.message.includes('private'));
  assert.equal(store.size, 0);
});

test('expired callback cannot exchange a code', async () => {
  const {store,state} = await login();
  const [key,value] = [...store][0];
  store.set(key, JSON.stringify({...JSON.parse(value),created:Date.now()-601000}));
  globalThis.fetch = assert.fail;
  await assert.rejects(callback('state='+state+'&code=a'), /expired/);
  assert.equal(store.size,0);
});

test('concurrent duplicate callbacks exchange only once', async () => {
  const {state} = await login();
  let calls = 0;
  globalThis.fetch = async () => {
    calls++;
    return Response.json({access_token:'value',expires_in:60});
  };
  const query = 'state='+state+'&code=a';
  const first = callback(query);
  await assert.rejects(callback(query), /expired/);
  assert.equal((await first).accessToken, 'value');
  assert.equal(calls,1);
});

test('superseded callback drops a delayed token exchange', async () => {
  const {state} = await login();
  const delayed = Promise.withResolvers();
  globalThis.fetch = () => delayed.promise;
  const pending = callback('state='+state+'&code=a');
  session.reset();
  delayed.resolve(Response.json({access_token:'old',expires_in:60}));
  await assert.rejects(pending, {name:'AbortError'});
});

test('snapshot switch rejects delayed graph response even when transport ignores abort', async () => {
  const request = new LatestRequest();
  const delayed = Promise.withResolvers();
  globalThis.fetch = () => delayed.promise;
  const pending = createClient(request.begin()).graph('t','org','a');
  globalThis.fetch = async () => Response.json({snapshot:{organization_id:'org',snapshot_id:'b'}});
  const current = await createClient(request.begin()).graph('t','org','b');
  assert.equal(current.snapshot.snapshot_id,'b');
  delayed.resolve(Response.json({snapshot:{organization_id:'org',snapshot_id:'a'}}));
  await assert.rejects(pending,{name:'AbortError'});
});

test('rejects wrong organization, inventory rows and hybrid snapshot', async () => {
  const api = createClient();
  globalThis.fetch = async () => Response.json({organization_id:'other',snapshot_id:'a'});
  await assert.rejects(api.risks('t','org','a'), /workspace/);
  globalThis.fetch = async () => Response.json({snapshot_id:'a',items:[{organization_id:'org',snapshot_id:'b'}]});
  await assert.rejects(api.identities('t','org','a'), /workspace/);
  globalThis.fetch = async () => Response.json({rules:{organization_id:'org',snapshot_id:'b'}});
  await assert.rejects(api.hybridRisks('t','org','a'), /workspace/);
});

test('scenario remount key changes with session, organization or snapshot', () => {
  const keys = [[1,'o','a'],[2,'o','a'],[1,'p','a'],[1,'o','b']].map(args => scopeKey(...args));
  assert.equal(new Set(keys).size,4);
});

test('editing a scenario invalidates pending simulation and recommendation results', async () => {
  for (const method of ['simulate','recommend']) {
    const delayed = Promise.withResolvers();
    globalThis.fetch = () => delayed.promise;
    const submission = new LatestRequest();
    const pending = createClient(submission.begin())[method]('t','org','a',{});
    submission.cancel();
    delayed.resolve(Response.json({organization_id:'org',snapshot_id:'a'}));
    await assert.rejects(pending, {name:'AbortError'});
  }
});

test('unknown, declined, explicitly empty and nonempty declarations stay distinct', () => {
  assert.deepEqual(declaration('id',[],false,assert.fail),{});
  assert.equal(declaration('id',[],true,()=>false),null);
  assert.deepEqual(declaration('id',[],true,()=>true),{id:[]});
  assert.deepEqual(declaration('id',['role'],true,assert.fail),{id:['role']});
});

test('validation errors expose only allowed fields and safe messages', async () => {
  globalThis.fetch = async () => Response.json({detail:[
    {loc:['body','required','private'],msg:'private',input:'private',type:'missing'},
    {loc:['private'],msg:'private'},
  ]},{status:422});
  await assert.rejects(createClient().me('t'), {message:'Required access is required. Request is invalid.'});
});

test('only current authenticated 401 triggers centralized rejection', async () => {
  let rejected = 0;
  session.onRejected = () => { rejected++; session.reset(); };
  globalThis.fetch = async () => new Response(null,{status:401});
  const old = createClient().me('old');
  session.reset();
  await assert.rejects(old);
  assert.equal(rejected,0);
  await assert.rejects(createClient().me('new'));
  assert.equal(rejected,1);
});

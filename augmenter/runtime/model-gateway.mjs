import http from 'node:http';
import fs from 'node:fs/promises';
import https from 'node:https';
import tls from 'node:tls';
import { randomBytes } from 'node:crypto';
import { StringDecoder } from 'node:string_decoder';
import { once } from 'node:events';
import { assert, sha256, appendEvent } from './io.mjs';

// A response may drain repeatedly. Remove the losing close/error listeners on
// every settlement; Promise.race(events.once(...)) retains them until close.
export function waitForDrainOrClose(response) {
  if (response.destroyed || response.writableFinished) return Promise.resolve();
  return new Promise((resolve, reject) => {
    const cleanup = () => {
      response.off('drain', done); response.off('close', done); response.off('error', failed);
    };
    const done = () => { cleanup(); resolve(); };
    const failed = error => { cleanup(); reject(error); };
    response.once('drain', done); response.once('close', done); response.once('error', failed);
    if (response.destroyed || response.writableFinished) done();
  });
}

function proxyFor(url) {
  const noProxy = process.env.no_proxy ?? process.env.NO_PROXY ?? '';
  if (noProxy.split(',').some(s => s.trim() && (s.trim() === '*' || url.hostname === s.trim() || url.hostname.endsWith('.' + s.trim().replace(/^\./, ''))))) return null;
  const raw = url.protocol === 'https:' ? process.env.https_proxy ?? process.env.HTTPS_PROXY : process.env.http_proxy ?? process.env.HTTP_PROXY;
  return raw ? new URL(raw) : null;
}
export async function forwardRequest(url, { headers, body, signal }) {
  const proxy = proxyFor(url);
  let agent;
  if (proxy && url.protocol === 'https:') {
    assert(['http:', 'https:'].includes(proxy.protocol), 'only HTTP(S) forward proxies supported');
    const transport = proxy.protocol === 'https:' ? https : http;
    const socket = await new Promise((resolve, reject) => {
      const request = transport.request({ hostname: proxy.hostname, port: proxy.port || (proxy.protocol === 'https:' ? 443 : 80),
        method: 'CONNECT', path: `${url.hostname}:${url.port || 443}`, signal, headers: proxy.username ? { 'Proxy-Authorization': 'Basic ' + Buffer.from(decodeURIComponent(proxy.username) + ':' + decodeURIComponent(proxy.password)).toString('base64') } : {} });
      request.once('connect', (response, raw) => { if (response.statusCode === 200) resolve(raw); else { raw.destroy(); reject(new Error('proxy CONNECT rejected')); } });
      request.once('error', reject); request.end();
    });
    const secure = tls.connect({ socket, servername: url.hostname, signal }); await once(secure, 'secureConnect');
    agent = new https.Agent({ keepAlive: false }); agent.createConnection = () => secure;
  }
  return new Promise((resolve, reject) => {
    const viaHttpProxy = proxy && url.protocol === 'http:';
    const transport = viaHttpProxy ? (proxy.protocol === 'https:' ? https : http) : (url.protocol === 'https:' ? https : http);
    const request = transport.request({ hostname: viaHttpProxy ? proxy.hostname : url.hostname,
      port: viaHttpProxy ? proxy.port || 80 : url.port || (url.protocol === 'https:' ? 443 : 80),
      path: viaHttpProxy ? url.href : url.pathname, method: 'POST', agent, signal,
      headers: { ...headers, host: url.host, 'content-length': Buffer.byteLength(body) } }, resolve);
    request.once('error', reject); request.end(body);
  });
}

// The model process receives scoped gateway tokens, never the provider key.
// Only the fixed provider/model and Messages route are available. Failed upstream
// attempts and compaction count; local policy denials are infrastructure events.
export async function startModelGateway({ ledger, model, apiKey, baseURL = 'https://api.deepseek.com/anthropic', maxTokens = 32768, auditFile,
  forward = forwardRequest, test_only = false, malformedToolRetries = 2, retryOutputLimit = false, requestTimeoutMs = 600000 }) {
  // Reject local configuration errors before binding a gateway or admitting any
  // paid request. Never turn missing credentials into a misleading HTTP 502.
  assert(typeof apiKey === 'string' && apiKey.trim().length > 0 && !/[\r\n]/.test(apiKey), 'model gateway requires a nonempty valid API key');
  assert(Number.isInteger(malformedToolRetries)&&malformedToolRetries>=0&&malformedToolRetries<=2,'at most two malformed-tool retries');
  assert(Number.isSafeInteger(requestTimeoutMs)&&requestTimeoutMs>0,'finite model request timeout required');
  const root = new URL(baseURL);
  assert(['https:', 'http:'].includes(root.protocol) && !root.username && !root.password && !root.search && !root.hash, 'invalid fixed upstream URL');
  assert(test_only || (root.protocol === 'https:' && root.origin === 'https://api.deepseek.com'), 'production gateway requires the pinned HTTPS DeepSeek origin');
  const upstream = new URL(root.href.replace(/\/$/, '').replace(/\/v1$/, '') + '/v1/messages');
  const grants = new Map(), active = new Set();
  const server = http.createServer(async (request, response) => {
    const reject = async (status, reason) => {
      await appendEvent(auditFile, { type: 'gateway_policy_denied', reason, path: request.url });
      response.writeHead(status, { 'content-type': 'application/json' }); response.end(JSON.stringify({ type: 'gateway_policy_error', reason }));
    };
    const bearer = request.headers.authorization?.replace(/^Bearer\s+/i, '') ?? request.headers['x-api-key'];
    const grant = grants.get(bearer);
    if (!grant || request.method !== 'POST' || !['/anthropic/v1/messages', '/v1/messages'].includes(request.url)) return reject(403, 'route_or_scope_denied');
    const abort = new AbortController(); active.add(abort);
    let terminal = false, input = null, output = null, cacheRead = null, cacheWrite = null, status = null;
    response.on('close', () => { if (!response.writableEnded && !terminal) abort.abort(); });
    let admitted,recorded=false,started=Date.now(),timing={},blocks=new Map();
    const recordAttempt=async(error=null)=>{
      if(!admitted||recorded)return;
      await ledger.usage(admitted.ordinal,{http_status:status,input_tokens:terminal?input:null,output_tokens:terminal?output:null,
        cache_read_input_tokens:terminal?cacheRead:null,cache_creation_input_tokens:terminal?cacheWrite:null,
        token_measurement:terminal&&input!==null&&output!==null?'provider_usage':'unmeasured',stream_complete:terminal,...(error?{error}:{})});
      await appendEvent(auditFile,{type:'gateway_timing',ordinal:admitted.ordinal,account:grant.account,...timing,duration_ms:Date.now()-started,stream_complete:terminal});
      recorded=true;
    };
    try {
      const chunks = []; let bytes = 0;
      for await (const part of request) { bytes += part.length; assert(bytes <= 16 * 1024 * 1024, 'model body too large'); chunks.push(part); }
      const body = Buffer.concat(chunks).toString('utf8'), payload = JSON.parse(body);
      assert(payload.model === model && Number.isInteger(payload.max_tokens) && payload.max_tokens > 0 && payload.max_tokens <= maxTokens, 'model_or_token_policy_denied');
      const lastAttempt=Math.max(malformedToolRetries,retryOutputLimit?1:0);
      let outputRetried=false;
      for(let attempt=0;attempt<=lastAttempt;attempt++){
      if(response.destroyed)return;
      admitted=null;terminal=false;input=output=cacheRead=cacheWrite=status=null;recorded=false;
      started=Date.now();timing={started_at:new Date(started).toISOString(),retry_attempt:attempt};blocks=new Map();
      admitted = await ledger.admit(grant.account, sha256(body));
      const attemptSignal=AbortSignal.any([abort.signal,AbortSignal.timeout(requestTimeoutMs)]);
      try {
      const result = await forward(upstream, { headers: { 'content-type': 'application/json', accept: 'text/event-stream',
        'anthropic-version': '2023-06-01', 'x-api-key': apiKey, authorization: 'Bearer ' + apiKey,
        ...(request.headers['anthropic-beta'] ? { 'anthropic-beta': request.headers['anthropic-beta'] } : {}) }, body, signal: attemptSignal });
      status = result.statusCode ?? result.status;
      timing.headers_ms = Date.now() - started;
      const buffered=[];let bufferedBytes=0,buffer='',stopReason=null;const decoder=new StringDecoder('utf8');
      for await (const part of result) {
        // Parse before delivery: SDK clients may close immediately after the
        // terminal SSE event, before the provider closes its HTTP stream.
        const bytes=Buffer.isBuffer(part)?part:Buffer.from(part);buffered.push(bytes);bufferedBytes+=bytes.length;
        assert(bufferedBytes<=16*1024*1024,'upstream response too large');
        buffer += decoder.write(bytes);
        let end;
        while ((end = buffer.indexOf('\n')) >= 0) {
          const line = buffer.slice(0, end); buffer = buffer.slice(end + 1);
          if (line.startsWith('data: ')) {
            try { const event = JSON.parse(line.slice(6)), usage = event.message?.usage ?? event.usage;
              const elapsed = Date.now() - started;
              if (event.type === 'content_block_start') blocks.set(event.index, { type:event.content_block?.type,start:elapsed,input:event.content_block?.input,json:'' });
              if (event.type === 'content_block_delta') {
                if(event.delta?.type==='input_json_delta'){const block=blocks.get(event.index);if(block)block.json+=event.delta.partial_json??'';}
                timing.first_delta_ms ??= elapsed;
                const kind = event.delta?.type === 'thinking_delta' ? 'reasoning' : event.delta?.type === 'text_delta' ? 'text' : event.delta?.type === 'input_json_delta' ? 'tool_arguments' : null;
                if (kind) { timing[kind + '_first_ms'] ??= elapsed; timing[kind + '_last_ms'] = elapsed; }
              }
              if (event.type === 'content_block_stop') {
                const block = blocks.get(event.index);
                if (block) { const key = block.type + '_block_ms'; timing[key] = (timing[key] ?? 0) + elapsed - block.start; }
              }
              if(event.type==='message_delta')stopReason=event.delta?.stop_reason??stopReason;
              if (event.type === 'message_stop') { terminal = true; timing.message_stop_ms = elapsed; }
              if (Number.isInteger(usage?.input_tokens)) input = usage.input_tokens;
              if (Number.isInteger(usage?.output_tokens)) output = usage.output_tokens;
              if (Number.isInteger(usage?.cache_read_input_tokens)) cacheRead = usage.cache_read_input_tokens;
              if (Number.isInteger(usage?.cache_creation_input_tokens)) cacheWrite = usage.cache_creation_input_tokens;
            } catch { /* Non-JSON SSE control lines have no usage. */ }
          }
        }
        assert(buffer.length < 4 * 1024 * 1024, 'upstream SSE frame too large');
        if (terminal) break;
      }
      if(status===429||[500,502,503,504].includes(status))throw Object.assign(new Error('transient upstream HTTP '+status),{retryable:true});
      if(status>=200&&status<300&&!terminal)throw Object.assign(new Error('upstream stream missing message_stop'),{retryable:true});
      let malformed=false;
      if(terminal&&status>=200&&status<300&&stopReason!=='max_tokens'){
        for(const block of blocks.values()){
          if(block.type!=='tool_use')continue;
          try{const value=block.json?JSON.parse(block.json):block.input;if(!value||typeof value!=='object'||Array.isArray(value))malformed=true;}
          catch{malformed=true;}
        }
      }
      const truncated=terminal&&status>=200&&status<300&&stopReason==='max_tokens';
      await recordAttempt(malformed?'malformed_tool_json':truncated?'max_tokens':null);
      if(retryOutputLimit&&truncated&&!outputRetried&&attempt<lastAttempt&&!response.destroyed&&
        await ledger.remaining(grant.account)>0){
        outputRetried=true;
        const artifact=auditFile+'.max-tokens-'+admitted.ordinal+'.sse';
        await fs.writeFile(artifact,Buffer.concat(buffered),{flag:'wx',mode:0o600,flush:true});
        await appendEvent(auditFile,{type:'gateway_output_limit_retry',ordinal:admitted.ordinal,account:grant.account,retry_attempt:attempt+1,artifact});
        continue;
      }
      if(malformed&&attempt<malformedToolRetries){
        await appendEvent(auditFile,{type:'gateway_malformed_tool_retry',ordinal:admitted.ordinal,account:grant.account,retry_attempt:attempt+1});
        continue;
      }
      if(malformed)await appendEvent(auditFile,{type:'gateway_malformed_tool_exhausted',ordinal:admitted.ordinal,account:grant.account,attempts:attempt+1});
      // Deliver one response only. No tool from a rejected attempt reaches DSH.
      response.writeHead(status,{'content-type':result.headers?.['content-type']??'text/event-stream','cache-control':'no-cache'});
      for(const part of buffered){if(response.destroyed)break;if(!response.write(part))await waitForDrainOrClose(response);}
      response.end();
      await appendEvent(auditFile,{type:'gateway_forwarded',ordinal:admitted.ordinal,account:grant.account,http_status:status});
      break;
      } catch(error) {
        await recordAttempt(error.message);
        const retryable=(attemptSignal.aborted&&!abort.signal.aborted)||error.retryable||['ECONNRESET','ECONNREFUSED','ETIMEDOUT','EAI_AGAIN','UND_ERR_SOCKET','UND_ERR_CONNECT_TIMEOUT'].includes(error.code);
        if(response.headersSent||!retryable||abort.signal.aborted||attempt>=malformedToolRetries)throw error;
        await appendEvent(auditFile,{type:'gateway_transient_retry',ordinal:admitted.ordinal,account:grant.account,retry_attempt:attempt+1,reason:error.message});
        await new Promise(resolve=>setTimeout(resolve,250*(attempt+1)));
      }
      }
    } catch (error) {
      await recordAttempt(error.message).catch(()=>{});
      if (!response.headersSent) await reject(['model_request_budget_exhausted', 'model_or_token_policy_denied', 'model body too large'].includes(error.message) ? 403 : 502, error.message);
      else response.destroy();
    } finally {
      active.delete(abort);
    }
  });
  server.on('connect', (_, socket) => socket.destroy());
  await new Promise((resolve, reject) => { server.once('error', reject); server.listen(0, '127.0.0.1', resolve); });
  return {
    async grant(account, limit, metadata = {}) {
      await ledger.account(account, limit, metadata);
      const remaining = await ledger.remaining(account);
      const token = randomBytes(32).toString('hex'); grants.set(token, { account });
      return { base_url: `http://127.0.0.1:${server.address().port}/anthropic`, api_key: token, account, remaining };
    },
    revoke(token) { grants.delete(token); },
    async close() { for (const item of active) item.abort(); server.closeAllConnections(); await new Promise(resolve => server.close(resolve)); },
  };
}

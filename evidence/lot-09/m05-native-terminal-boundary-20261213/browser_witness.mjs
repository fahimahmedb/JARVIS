import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
const fragment=readFileSync(new URL('./browser_fragment.ts',import.meta.url),'utf8');
let h=14695981039346656037n;
for(let i=0;i<fragment.length;i++)h=BigInt.asUintN(64,(h^BigInt(fragment.charCodeAt(i)))*1099511628211n);
assert.equal(fragment.length,2026);assert.equal(h.toString(16),'6b3eaafcd859b965');
console.log('PIN_FRAGMENT_OK',fragment.length,h.toString(16),createHash('sha256').update(fragment).digest('hex'));
const dir=mkdtempSync(join(tmpdir(),'m05-client-'));
try {
 const stub=`type BrowserBootstrap={basePath:string};
 const BROWSER_NATIVE_DIAL='synthetic-native-dial';
 export const calls:any[]=[];
 export let missing=false;
 export function setMissing(value:boolean){missing=value;}
 async function browserApi<T>(bootstrap:any, request:any, options:any):Promise<T>{
 calls.push({request,options});
 if(request.path.endsWith('=host-terminal'))throw new Error('synthetic HTTP 404');
 if(missing)return {ticket:''} as T;
 return {ticket:' synthetic-ticket '} as T;
 }
 function websocketUrl(base:string,path:string,params:any,profile:any){const url=new URL(path,base); for(const [k,v] of Object.entries(params))url.searchParams.set(k,String(v));if(profile)url.searchParams.set('profile',profile);return url.toString();}
 `;
 const path=join(dir,'native.ts');writeFileSync(path,stub+fragment);
 const m=await import(pathToFileURL(path).href);
 const boot={basePath:'https://fixture.invalid'};
 const [gw,term]=await Promise.allSettled([m.ticketedWebsocketUrl(boot,'/api/ws','p'),m.ticketedWebsocketUrl(boot,'/api/host-terminal','p')]);
 assert.equal(gw.status,'fulfilled');assert.equal(term.status,'rejected');assert.match(term.reason.message,/404/);
 assert.equal(m.calls.length,2);
 assert.equal(m.calls[0].request.path,'/api/webapp/socket-ticket?socket=gateway');
 assert.equal(m.calls[1].request.path,'/api/webapp/socket-ticket?socket=host-terminal');
 assert.equal(m.calls[0].request.profile,'p');assert.equal(m.calls[1].request.profile,undefined);
 for(const c of m.calls){assert.equal(c.request.method,'POST');assert.equal('body' in c.request,false)}
 assert.equal(new URL(gw.value).searchParams.get('ticket'),'synthetic-ticket');
 console.log('PASS_CONCURRENT_GATEWAY_TERMINAL_REFUSAL_ISOLATED');
 const second=await m.ticketedWebsocketUrl(boot,'/api/ws','p');assert.equal(new URL(second).searchParams.get('ticket'),'synthetic-ticket');assert.equal(m.calls.length,3);
 console.log('PASS_GATEWAY_NEXT_DIAL_AFTER_TERMINAL_REFUSAL');
 m.setMissing(true);await assert.rejects(m.ticketedWebsocketUrl(boot,'/api/ws','p'),/did not return a ticket/);assert.equal(m.calls.length,4);
 console.log('PASS_MISSING_TICKET_REFUSED_NO_RETRY');
 console.log('PASS_SCOPE_M05_NATIVE_CLIENT_SINGLE_MINT_ADAPTERS_ONLY');
} finally {rmSync(dir,{recursive:true,force:true})}

// Actual upstream pane, screen-state, connection logic, noVNC and live WebSocket.
// Substitute the app shell only; forward SDK requests over stdio to the real handlers.
import {createInterface} from 'node:readline';
import {build} from 'esbuild';
import chromium from '@sparticuz/chromium';
import {chromium as pw} from 'playwright-core';
const path='/core/apps/desktop/src/plugins/hermes-bots';
const fixtures={
 '@hermes/plugin-sdk':`import React from 'react';export {useStore as useValue} from '@nanostores/react';
 export const EmptyState=()=>null,host={onEvent:()=>()=>{},requestProfile:(_,method,args)=>window.rpc(method,args)},resolveSiblingWsUrl=()=> 'ws://127.0.0.1:8769/api/display/ws',onBrowserZoomSettled=()=>()=>{},Codicon=()=>null,GlyphSpinner=()=>null,Tip=({children})=>children,Button=({children,onClick,disabled})=>React.createElement('button',{onClick,disabled},children)`,
 './route-lease':'export const retainRouteSocket=()=>()=>{}',
 './routing':`export const resolveBotConnectionRoute=()=>({status:'not_scoped'})`,
 './data':'export const botSelectionKey=b=>b.name',
 './screen-install':'export const ScreenNotInstalled=()=>null',
 './i18n':`export const useBots=()=>({screen:new Proxy({title:'Screen',youControl:'You control',takeOver:'Take over',handBack:'Hand back',start:'Start screen'}, {get:(t,k)=>t[k]??k})})`
};
const {outputFiles}=await build({stdin:{contents:`import {createRoot} from 'react-dom/client'; import {BotScreenPane} from '${path}/screen-pane.tsx'; createRoot(document.querySelector('#root')).render(<BotScreenPane bot={{name:'default'}}/>);`,loader:'tsx',resolveDir:process.cwd()},nodePaths:[process.cwd()+'/node_modules'],jsx:'automatic',bundle:true,format:'esm',write:false,plugins:[{name:'shell',setup(b){b.onResolve({filter:/.*/},a=>Object.hasOwn(fixtures,a.path)?{path:a.path,namespace:'fixture'}:null);b.onLoad({filter:/.*/,namespace:'fixture'},a=>({contents:fixtures[a.path],resolveDir:process.cwd()}))}}]});
const input=createInterface({input:process.stdin})[Symbol.asyncIterator]();
const browser=await pw.launch({args:chromium.args,executablePath:await chromium.executablePath()});
try{
 const p=await browser.newPage({viewport:{width:960,height:584}});p.setDefaultTimeout(8500);
 p.on('pageerror',err=>console.error(err.message));
 await p.exposeFunction('rpc',async (method,args)=>{console.log(JSON.stringify([method,args]));return JSON.parse((await input.next()).value)});
 await p.route('http://127.0.0.1:8769/view',r=>r.fulfill({contentType:'text/html',body:`<style>body{margin:0;background:#161a22;color:white;font:15px sans-serif} [data-slot=bot-screen-header]{display:flex;gap:16px;align-items:center;padding:0 12px;height:44px} .grow{flex:1} button{padding:5px 12px} [data-remote-screen]{width:960px;height:540px}</style><div id="root"></div>`}));
 await p.goto('http://127.0.0.1:8769/view');await p.addScriptTag({type:'module',content:outputFiles[0].text});
 await p.getByText('Start screen',{exact:true}).click();
 await p.waitForFunction(()=>{const c=document.querySelector('canvas');if(!c||c.width<500)return false;const d=c.getContext('2d').getImageData(c.width*.3,c.height*.4,1,1).data;return Math.abs(d[0]-19)<6&&Math.abs(d[1]-73)<6&&Math.abs(d[2]-171)<6});
 await p.getByText('Take over',{exact:true}).click();
 await p.locator('[data-holding=true]').waitFor();
 await p.screenshot({path:'/work/pane.png'});
 await p.getByText('Hand back',{exact:true}).click();
 await p.locator('[data-holding=true]').waitFor({state:'detached'});
 console.log('PASS');
}finally{await browser.close()}
process.exit(0);

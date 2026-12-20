import {createInterface} from 'node:readline';
import {build} from 'esbuild';
import chromium from '@sparticuz/chromium';
import {chromium as pw} from 'playwright-core';
const {outputFiles} = await build({stdin:{contents:`import RFB from '@novnc/novnc';window.RFB=RFB`,resolveDir:process.cwd()},bundle:true,format:'esm',write:false});
const browser=await pw.launch({args:chromium.args,executablePath:await chromium.executablePath()});
try {
 const p=await browser.newPage({viewport:{width:960,height:540}});
 p.on('pageerror', err=>console.error(err.message));
 await p.route('http://127.0.0.1:8769/view',route=>route.fulfill({contentType:'text/html',body:'<style>body{margin:0}#screen{width:960px;height:540px}</style><div id="screen"></div>'}));
 await p.goto('http://127.0.0.1:8769/view');
 await p.addScriptTag({type:'module',content:outputFiles[0].text});
 await p.waitForFunction(()=>!!window.RFB);
 for await(const msg of createInterface({input:process.stdin})) {
  if(msg==='quit'){await p.evaluate(()=>window.rfb.disconnect());console.log('ok');break;}
  if(msg==='focus'){
   const point=await p.evaluate(()=>{const c=document.querySelector('canvas'),ctx=c.getContext('2d'),box=c.getBoundingClientRect();const d=ctx.getImageData(0,0,c.width,c.height).data;
    for(let y=180;y<c.height-20;y+=4)for(let x=12;x<c.width-100;x+=4){let i=(y*c.width+x)*4;if(d[i]>245&&d[i+1]>245&&d[i+2]>245&&d[i+4*100]>245)return [box.x+(x+50)*box.width/c.width,box.y+(y+20)*box.height/c.height]}
   });
   await p.mouse.click(...point);console.log('ok focus');continue;
  }
  if(msg.startsWith('ws:')){
   await p.evaluate(url=>{const r=window.rfb=new RFB(document.querySelector('#screen'),url);r.scaleViewport=true;r.viewOnly=false;},msg);
   await p.waitForTimeout(1500);
   await p.screenshot({path:'/work/diagnostic.png'});
   console.error(await p.evaluate(()=>[window.rfb._rfbConnectionState,document.querySelector('canvas')?.width]));
   await p.waitForFunction(()=>{const c=document.querySelector('canvas');if(!c||c.width<500)return false;const d=c.getContext('2d').getImageData(c.width*.3,c.height*.4,1,1).data;return Math.abs(d[0]-19)<6&&Math.abs(d[1]-73)<6&&Math.abs(d[2]-171)<6;},null,{timeout:10000});
   await p.screenshot({path:'/work/preview.png'});
   console.log('ok noVNC decoded #1349ab test page in Chromium');
  } else {
   await p.evaluate(k=>window.rfb.sendKey(k.charCodeAt(0),'Key'+k.toUpperCase()),msg);
   console.log('ok');
  }
 }
}finally{await browser.close();}
process.exit(0);

import asyncio
import os
import subprocess
import threading
import time
import json
import requests
import uvicorn
from websockets.sync.client import connect
from websockets.exceptions import ConnectionClosed
from probe import load, rpc, name, claimed, home
from hermes_cli.web_server import app

base = 'http://' + os.environ['FOX'] + ':9377'

def tab_id():
    tabs = requests.get(base+'/tabs?userId=bench',timeout=5).json()['tabs']
    return next(t['tabId'] for t in tabs if t['listItemId']=='proof')


def dom(expression):
    data = requests.post(f'{base}/tabs/{tab}/evaluate', json={'userId':'bench','expression':expression},timeout=5).json()
    assert data['ok'],data
    return data['result']


def observe():
    p = rpc('observe')
    return 'ws://127.0.0.1:8769'+p['path']+'?display_ticket='+p['ticket'],p['viewer_id']


def refuses(url, code):
    with connect(url,proxy=None) as sock:
        try:
            sock.recv(timeout=4)
        except ConnectionClosed as exc:
            assert exc.rcvd and exc.rcvd.code==code,exc
        else:
            raise AssertionError('unexpected access')


if __name__ == '__main__':
    manager = load()
    app.state.bound_host='127.0.0.1'
    server = uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=8769,access_log=False,log_level='error',lifespan='off',ws='websockets-sansio'))
    thread = threading.Thread(target=server.run,daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if server.started: break
            time.sleep(.05)
        assert server.started
        url,viewer=observe()
        with connect(url,proxy=None) as sock:
            assert sock.recv(timeout=5).startswith(b'RFB 003.008')
        refuses(url,4401)
        print('PASS real display.observe -> HTTP upgrade -> RFB; replay refused')
        first, one = observe()
        second, two = observe()
        with connect(first,proxy=None) as old:
            assert old.recv(timeout=5).startswith(b'RFB')
            rpc('lease.acquire',viewer_id=one)
            try:
                rpc('lease.acquire',viewer_id=two)
                try:
                    old.recv(timeout=4)
                except ConnectionClosed as exc:
                    assert exc.rcvd and exc.rcvd.code==4000
                else:
                    raise AssertionError('old viewer not evicted')
            finally:
                rpc('lease.release',viewer_id=two)
        with connect(second,proxy=None) as live:
            assert live.recv(timeout=5).startswith(b'RFB')
            rpc('stop')
            try:
                live.recv(timeout=5)
            except ConnectionClosed as exc:
                assert exc.rcvd and exc.rcvd.code==1000
            else:
                raise AssertionError('detach did not disconnect')
        rpc('start')
        print('PASS viewer eviction and active detach')
        url,_=observe()
        rpc('stop')
        refuses(url,4001)
        assert rpc('start')['running']
        tab=tab_id()
        assert requests.post(f'{base}/tabs/{tab}/activate',json={'userId':'bench'},timeout=5).json()['ok']
        dom('''(()=>{document.body.innerHTML='<input id="proof" style="font-size:40px" placeholder="RFB handoff test">';document.body.style='background:#1349ab;display:grid;place-items:center;min-height:100vh;margin:0';document.documentElement.style.background='#1349ab';document.querySelector('input').focus();return true})()''')
        url,viewer=observe()
        proc=subprocess.Popen(['node','viewer.mjs'],cwd='/work/ui',env=dict(os.environ,TMPDIR='/tmp'),stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        def ask(msg):
            proc.stdin.write(msg+'\n');proc.stdin.flush()
            line=proc.stdout.readline().strip()
            assert line.startswith('ok'),line
            return line
        try:
            print(ask(url))
            for key,expected in [('a',''),('b','b'),('c','b')]:
                if key=='b':
                    rpc('lease.acquire',viewer_id=viewer)
                    ask('focus')
                if key=='c': rpc('lease.release',viewer_id=viewer)
                time.sleep(.35)
                ask(key)
                time.sleep(.45)
                actual=dom('document.querySelector("input").value')
                print(key,repr(actual),flush=True)
                assert actual==expected
            ask('quit')
            assert proc.wait(timeout=10)==0
        finally:
            if proc.poll() is None: proc.kill();proc.wait()
            rpc('lease.release',viewer_id=viewer)
        rpc('stop')
        assert tab_id()==tab and dom('document.querySelector("input").value')=='b'
        assert dom('document.title="Resumed"')=='Resumed'
        rpc('start')
        with connect(observe()[0],proxy=None) as sock:
            assert sock.recv(timeout=5).startswith(b'RFB')
        rpc('stop')
        with subprocess.Popen(['node','pane.mjs'],cwd='/work/ui',env=dict(os.environ,TMPDIR='/tmp'),stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as ui:
            seen=[]
            for line in ui.stdout:
                if line.strip()=='PASS': break
                method,args=json.loads(line)
                assert method in {'display.status','display.start','display.observe','display.lease.acquire','display.lease.release'}
                seen.append(method)
                print(json.dumps(rpc(method.removeprefix('display.'),**args)),file=ui.stdin,flush=True)
            assert ui.wait(timeout=10)==0 and 'display.lease.release' in seen,seen
            print('PASS upstream BotScreenPane',seen)
        assert manager.unload(name) and not claimed(home)
        print('PASS viewer keys gated before/during/after, DOM, same tab resume, reconnect and unload')
    finally:
        server.should_exit=True
        thread.join(5)

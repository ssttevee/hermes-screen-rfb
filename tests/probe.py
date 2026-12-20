"""Run only in the disposable test container; uses the PR's real plugin loader."""
import os
import json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

assert os.environ['HERMES_HOME'] == '/work/a'
home = Path('/work/a')
other = Path('/work/b')
other.mkdir(exist_ok=True)
plugins = home / 'plugins'
plugins.mkdir(parents=True, exist_ok=True)
link = plugins / 'hermes-screen-rfb'
if not link.exists():
    link.symlink_to('/plugin')
name = link.name
url = 'ws://' + os.environ['FOX'] + ':6080/websockify'
(home/'config.yaml').write_text(json.dumps({'plugins': {'enabled': [name], 'entries': {name: {'settings': {'profile_home': str(home), 'url':url, 'geometry':'1920x1080'}}}}}))
from hermes_cli.plugins import PluginManager
from bots.desktop import runtime, screen_registry
from agent.runtime_scope import bind_profile_scope
from tui_gateway import server


def claimed(path):
    with bind_profile_scope(path, hydrate_secrets=False):
        p = screen_registry.active()
        return p.name if p else None


def rpc(op, **args):
    response = server._methods['display.'+op](1, args)
    assert 'result' in response, response.get('error')
    return response['result']


def load():
    assert not claimed(home)
    manager = PluginManager()
    manager.discover_and_load()
    assert claimed(home) == name, 'configured screen was not registered'
    assert claimed(other) is None and claimed(home) == name
    with ThreadPoolExecutor(2) as pool:
        assert list(pool.map(claimed,[home,other]*5)) == [name,None]*5
    assert not rpc('status')['running']
    assert rpc('start')['running']
    assert runtime.rfb_socket_path() is None
    return manager


if __name__ == '__main__':
    mgr = load()
    assert rpc('status')['geometry'] == '1920x1080'
    assert rpc('stop')['running'] is False
    assert mgr.unload(name) and not claimed(home)
    print('PASS discovery, profile A/B/A + concurrency, attach, detach, unload')

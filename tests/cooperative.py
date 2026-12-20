"""Isolated contract experiment only. No runtime provider imports or production credentials."""
import threading
from concurrent.futures import ThreadPoolExecutor
from bots.desktop import lease
from probe import home, load, rpc
import bridge


def guarded(operation):
    key = str(home.resolve())
    admitted = lease.assert_agent_may_act(profile_key=key)
    try:
        result = operation()
    finally:
        if lease.get(profile_key=key).epoch != admitted.epoch:
            raise lease.HumanHasControl('Discard result after ownership change') from None
    return result


def denied(operation):
    try:
        guarded(operation)
    except lease.HumanHasControl:
        return
    raise AssertionError('automation allowed during human control')


manager = load()
bridge.tab = bridge.tab_id()
viewer = rpc('observe')['viewer_id']
params = {'viewer_id': viewer}
read = lambda: bridge.dom('document.title')
assert guarded(read) == 'Example Domain'
rpc('lease.acquire', **params)
try:
    assert read() == 'Example Domain'  # direct REST is independent of RFB
    denied(read)
    denied(lambda: bridge.dom('document.title="Unexpected"'))
    assert read() == 'Example Domain'
finally:
    rpc('lease.release', **params)

ready, resume = threading.Event(), threading.Event()


def pending_read():
    result = read()
    ready.set()
    assert resume.wait(5)
    return result


with ThreadPoolExecutor(1) as pool:
    check = pool.submit(denied, pending_read)
    assert ready.wait(5)
    rpc('lease.acquire', **params)
    rpc('lease.release', **params)
    resume.set()
    check.result(timeout=5)
assert guarded(lambda: bridge.dom('document.title="Resumed"')) == 'Resumed'
assert guarded(lambda: bridge.dom('document.title="Example Domain"')) == 'Example Domain'
manager.unload()
print('PASS direct REST still accessible; cooperative reads and writes refused; stale result discarded across takeover + return; resumed')

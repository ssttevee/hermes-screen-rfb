import asyncio
from websockets.asyncio.server import serve
from probe import load, home, name, screen_registry


async def run():
    manager = load()
    screen = screen_registry.active()
    for payload in [None, 'not binary', b'HTTP/1.1 200', b'RFB 003.003\n']:
        async def peer(ws):
            if payload is not None:
                await ws.send(payload)
        async with serve(peer, '127.0.0.1', 0, subprotocols=['binary']) as host:
            temp = type(screen)(str(home),f'ws://127.0.0.1:{host.sockets[0].getsockname()[1]}/websockify')
            temp.start(wait_seconds=1)
            try:
                _,writer = await temp.open_rfb()
            except OSError:
                continue
            writer.close()
            raise AssertionError(f'accepted bad backend: {payload!r}')
    for url in ['ws://user:pw@localhost','http://localhost','ws://localhost/?secret=bad']:
        try:
            type(screen)(str(home),url)
        except ValueError:
            continue
        raise AssertionError('invalid URL accepted')
    assert manager.unload(name)
    print('PASS dead downstream, text frame, invalid/versioned greetings, unsafe endpoint rejection')


asyncio.run(run())

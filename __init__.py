"""External websockify target for Hermes Bot Screen (PR 168134)."""
import asyncio
import socket
import threading

from websockets.asyncio.client import connect
from websockets.exceptions import WebSocketException
from pathlib import Path
from urllib.parse import urlsplit

from bots.desktop.screen_provider import BotScreenProvider
from hermes_constants import get_hermes_home


class FixedEndpoint(connect):
    def process_redirect(self, exc):
        return exc


async def read_exact_frame(ws, size):
    data = bytearray()
    while len(data) < size:
        part = await ws.recv()
        if not isinstance(part, bytes) or not part or len(data) + len(part) > size:
            raise OSError('Unexpected RFB handshake')
        data.extend(part)
    return bytes(data)


async def relay(ws, peer, greeting):
    loop = asyncio.get_running_loop()

    async def forward():
        while data := await loop.sock_recv(peer, 65536):
            await ws.send(data)

    async def backward():
        await loop.sock_sendall(peer, greeting)
        # The Hermes input filter assumes a fixed SecurityTypes None handshake.
        if await read_exact_frame(ws, 2) != b'\x01\x01':
            return
        await loop.sock_sendall(peer, b'\x01\x01')
        async for data in ws:
            if not isinstance(data, bytes):
                return
            await loop.sock_sendall(peer, data)

    pumps = [asyncio.create_task(forward()), asyncio.create_task(backward())]
    try:
        await asyncio.wait(pumps, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for pump in pumps:
            pump.cancel()
        peer.close()
        await asyncio.gather(*pumps, return_exceptions=True)
        await ws.close()


class Screen(BotScreenProvider):
    name = 'hermes-screen-rfb'

    def __init__(self, home, url, geometry='remote'):
        if not home or not Path(home).is_absolute():
            raise ValueError('Configure an absolute profile_home')
        self.home = Path(home).resolve()
        parsed = urlsplit(url)
        if (parsed.scheme not in ('ws', 'wss') or not parsed.hostname or
                parsed.username is not None or parsed.fragment or parsed.query):
            raise ValueError('Configure a fixed ws(s) endpoint without credentials or query')
        self.url = url
        self.geometry = geometry
        self.lock = threading.Lock()
        self.attached = False
        self.generation = 0
        self.relays = set()

    def serves(self, profile_key):
        return Path(profile_key).resolve() == self.home

    def status(self, profile_key):
        with self.lock:
            return {'running': self.attached and self.serves(profile_key),
                    'display': 'External RFB', 'geometry': self.geometry}

    def socket_path(self):
        return None

    def start(self, *, wait_seconds):
        if not self.serves(get_hermes_home()):
            raise RuntimeError('Wrong profile')
        with self.lock:
            self.attached = True

    def stop(self):
        with self.lock:
            old, self.attached = self.attached, False
            self.generation += 1
            tasks = list(self.relays)
        for task in tasks:
            if not task.done():
                task.get_loop().call_soon_threadsafe(task.cancel)
        return old

    def _done(self, task):
        with self.lock:
            self.relays.discard(task)

    async def open_rfb(self):
        with self.lock:
            if not self.attached or not self.serves(get_hermes_home()):
                raise OSError('Detached RFB screen')
            generation = self.generation
        try:
            ws = await FixedEndpoint(self.url, subprotocols=['binary'], proxy=None,
                                     open_timeout=5, close_timeout=1, compression=None,
                                     max_size=4194304, max_queue=4)
        except (OSError, ValueError, WebSocketException):
            raise OSError('External screen unavailable') from None
        front = peer = None
        try:
            try:
                greeting = await asyncio.wait_for(read_exact_frame(ws, 12), 5)
            except (TimeoutError, WebSocketException):
                raise OSError('No RFB greeting') from None
            if greeting != b'RFB 003.008\n':
                raise OSError('Expected RFB 3.8')
            front, peer = socket.socketpair()
            peer.setblocking(False)
            reader, writer = await asyncio.open_connection(sock=front)
            with self.lock:
                if generation != self.generation:
                    writer.close()
                    raise OSError('Screen changed during connection')
                task = asyncio.create_task(relay(ws, peer, greeting))
                self.relays.add(task)
                task.add_done_callback(self._done)
            return reader, writer
        except BaseException:
            if front is not None:
                front.close()
            if peer is not None:
                peer.close()
            await ws.close()
            raise


def register(ctx):
    home = ctx.get_config('profile_home', '')
    url = ctx.get_config('url', '')
    if not home and not url:
        return  # no implicit target on an unconfigured profile
    screen = Screen(home, url, ctx.get_config('geometry', 'remote'))
    ctx.register_screen_provider(screen)
    ctx.on_unload(screen.stop)

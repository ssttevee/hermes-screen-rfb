## Camofox integration report for #168134

I tested an out-of-tree provider against `1c564a2fd25c49406bca36156b46b381412d6b55` on Linux/Docker with Camofox 1.19.0 and noVNC 1.7.0. `socket_path() -> None` plus `open_rfb()` worked without any core modifications. The adapter bridges binary websockify messages to asyncio streams via a socket pair. No X server was required in the Hermes container.

- The 12 upstream provider tests passed. Also exercised real plugin discovery, A → B → A plus concurrent profile checks, unloading and reconnecting.
- The upstream React BotScreenPane rendered a live 1920×1080 display and exercised Start screen → Take over → Hand back. This was Chromium with a test SDK shell, not packaged Electron. The harness called the real display RPC handlers in-process; the ticketed `/api/display/ws` was a real network connection through Uvicorn. I did not exercise OAuth or the pooled RPC socket.
- In a separate noVNC test with client-side view-only deliberately disabled, I sent `a` before takeover, `b` during, and `c` after hand-back. The disposable page’s input read `''`, `'b'`, `'b'` via Camofox REST. Ticket replay closed with 4401; transfer to another viewer evicted the old holder with 4000. Stopping during a connection detached the stream. The same tab survived and automation resumed.

Two practical findings: explicitly activating the intended tab mattered (a blank window could otherwise cover it), and a websockify upgrade can succeed even when downstream x11vnc is gone. Waiting for the RFB greeting in `open_rfb()` lets the adapter report that as an unavailable screen.

The REST read during takeover also confirms the distinction in the guide: gating viewer input does **not** suspend independent browser automation. No credentials were used. A follow-up for cooperative automation backends to honor the same lease would be useful, but I didn’t need any expansion of this PR for the viewer.

# External RFB Screen — experimental adapter

Tested with [Hermes PR #168134](https://github.com/NousResearch/hermes-agent/pull/168134) at `1c564a2fd25c49406bca36156b46b381412d6b55`. Not for a stock v1.0.6 gateway. The plugin is in-process, standalone, uses `websockets` 15.0.1 and does not alter Hermes. Requires a private, trusted websockify endpoint with binary RFB 3.8 and only SecurityTypes None. No native TCP or VNC password support. Never publish this unauthenticated endpoint. Only connect to a disposable display with a single trust domain: RFB sees the entire display across all browser contexts.

Example settings in a test profile (illustrative DNS and absolute path):

```yaml
plugins:
  enabled: [hermes-screen-rfb]
  entries:
    hermes-screen-rfb:
      settings:
        profile_home: /work/a
        url: ws://private-browser:6080/websockify
        geometry: 1920x1080
```

The endpoint is fixed at plugin load. No configuration means no registration. Start arms attachment; only a viewer opens a network connection. Running is logical state, not a probe. Closing a viewer disconnects that stream; Stop cancels active relays. Neither operation starts or stops the browser. This prototype assumes a single gateway process, one screen per profile and a stable provider selection during ticket lifetime. No thumbnails. No isolation from other applications with access to the same display or browser. **Not for credentials**: the viewer lease does not prevent REST observations. Never use the test harness against a personal profile.

## Verification

Linux amd64, Docker, Python 3.14.9. The test mounts PR sources at `/core` over the dependency environment of the official v1.0.6 image; CLI warns about lockfile and Node environment drift. This is not a full build of the PR or a replacement for upstream CI. Run `bash tests/run.sh` from an empty output directory on a Docker host with curl, tar, npm and pip (absolute path to the script if outside the checkout). The browser needs egress for first launch and example.com. Its egress network is removed before the viewer tests. No host ports, host credentials or Docker socket go to either container. The test uses temporary homes and injects a harmless blue page and text input into the disposable tab. No real sign-in.

`cooperative.py` is a **test-only** experiment with the PR’s internal Bot Desktop lease, not a plugin API or production protection. It demonstrates refusing reads/writes while held and discarding a pending response even if takeover and hand-back both happen before return. It cannot undo an already dispatched action, stop a nonparticipating client or close the race between checking and dispatching. A safe credential handoff needs a shared gate and confirmation that outstanding operations have drained.

`probe.py` uses the actual plugin loader. `faults.py` uses local failing WebSocket peers. `bridge.py` calls real display RPC handlers in process and connects over a real ticketed WebSocket to the PR’s web app under Uvicorn. `viewer.mjs` deliberately leaves client-side input enabled to test server filtering. `pane.mjs` bundles the upstream React BotScreenPane, connection and state modules in Chromium with noVNC 1.7.0. The desktop shell, styling, labels, SDK transport, event subscription, roster and routing are fixtures. It calls the real RPC handlers via stdio. Not tested: packaged Electron, production OAuth, real credentials or non-Linux hosts.

If the Camofox warm launch retries and replaces Xvfb, x11vnc can die while websockify remains up. A healthy /vnc/status alone does not establish RFB readiness. Check for a real greeting. Also explicitly activate the matching Camofox tab before viewing it; the foreground window can otherwise be a blank new tab.

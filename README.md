# PyProctor Desktop (Tkinter)

Instructor/Admin desktop client. Talks **only** to the API gateway over HTTPS.

## Develop (Dev Container)
1. Open the folder in VS Code → "Reopen in Container".
2. GUI forwarding:
   - **Windows 11 + WSL2 (WSLg):** open the folder from inside WSL; nothing else needed.
   - **Docker Desktop + VcXsrv:** start VcXsrv ("disable access control" off, allow your IP), then in PowerShell
     `$env:DISPLAY="host.docker.internal:0.0"` and launch VS Code from that shell.
   - Check it works: `xeyes`
3. `python run.py` to start the app, `pytest` for tests (no display needed).

Override the gateway for local testing: `PYPROCTOR_GATEWAY_URL=http://localhost:8000 python run.py`
(the packaged .exe ignores this and always uses the built-in URL).

## Build the Windows installer
Must run on Windows: `scripts/build_windows.ps1 -Version 0.1.0`, or push a `v*` tag and let
`.github/workflows/build-windows.yml` build it. Output: `dist-installer/PyProctor-Setup-<ver>.exe`.

## Security rules for this repo
- No secrets in the app (no JWT secret, DB URL, service tokens): anything in an .exe can be extracted.
- Access token in memory only; refresh token in Windows Credential Manager, opt-in.
- TLS verification always on; https enforced. The server decides permissions, the UI only hides things.
- Never log tokens or passwords.

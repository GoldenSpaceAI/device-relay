# Device Relay
Share messages, links and arbitrary files among up to ten paired browsers via a temporary internet room. No account needed.

## Start
Install Python 3.12+ and run:
```sh
pip install -r requirements.txt
python server.py
```
Open http://localhost:8080. Render deployment uses a free Python web service with the commands in render.yaml. HTTPS is required for camera access outside localhost.

## How to use
Create a room, join from the other devices with the eight-character code or QR invite, select a recipient and send text or a file. Files require recipient acceptance and are downloadable only after receipt. The per-file limit is 50 MiB. Keep both tabs open; rooms expire when all devices disconnect, and restarts clear rooms. Transfers are HTTPS/WSS-protected in transit on Render and relayed through the server, not end-to-end encrypted. No message/file contents are stored on disk by the application. Only share the code with trusted devices. Browser downloads may persist.

## QR
QR creation uses python-qrcode; in-app camera decoding uses jsQR 1.4.0, Apache-2.0, bundled with its license.

## Testing
Run `python test_relay.py` for WebSocket integration checks on a local test server.

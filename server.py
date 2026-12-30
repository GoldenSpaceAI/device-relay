"""Ephemeral device-to-device WebSocket relay."""
import asyncio
import json
import os
import secrets
from collections import Counter
from urllib.parse import urlsplit
from pathlib import Path
from aiohttp import web, WSMsgType
import qrcode
from qrcode.image.svg import SvgPathImage

BASE = Path(__file__).parent
rooms = {}
attempts = Counter()
active = 0
ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
MAX_SIZE = 50 * 1024 * 1024

@web.middleware
async def headers(req, handler):
    res = await handler(req)
    if not isinstance(res, web.WebSocketResponse):
        res.headers.update({
            'Referrer-Policy': 'no-referrer', 'X-Frame-Options': 'DENY',
            'X-Content-Type-Options': 'nosniff',
            'Content-Security-Policy': "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' blob: data:; connect-src 'self' wss: ws:; media-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'",
            'Cache-Control': 'no-store' if req.path == '/' else 'public, max-age=3600',
        })
    return res

app = web.Application(middlewares=[headers])

async def home(req):
    return web.FileResponse(BASE / 'index.html')

async def roster(room):
    people = {i: name for i, (name, _) in room.items()}
    await asyncio.gather(*(s.send_json(dict(people=people, me=i)) for i, (_, s) in list(room.items())), return_exceptions=True)

def valid(item):
    if not isinstance(item, dict) or not isinstance(item.get('id'), str) or len(item['id']) != 36:
        return False
    kind = item.get('kind')
    if kind == 'text':
        return isinstance(item.get('text'), str) and 0 < len(item['text']) <= 30000
    if kind == 'offer':
        return (isinstance(item.get('filename'), str) and 0 < len(item['filename']) <= 255
                and type(item.get('size')) is int and 0 <= item['size'] <= MAX_SIZE)
    if kind == 'chunk':
        return isinstance(item.get('data'), str) and len(item['data']) <= 350000
    return kind in ('accept','cancel','done','receipt','decline')

async def connect(req):
    global active
    origin = req.headers.get('Origin', '')
    parsed = urlsplit(origin)
    allowed = {req.host, os.getenv('RENDER_EXTERNAL_HOSTNAME')}
    if parsed.scheme not in ('http','https') or parsed.netloc not in allowed:
        raise web.HTTPForbidden()
    ip = req.headers.get('X-Forwarded-For', req.remote or '').split(',')[0].strip()
    attempts[ip] += 1
    if attempts[ip] > 80 or active >= 500 or len(rooms) >= 500:
        raise web.HTTPTooManyRequests()
    active += 1
    s = web.WebSocketResponse(heartbeat=25, max_msg_size=400000, compress=False)
    key, room, code = secrets.token_hex(8), None, None
    try:
        await s.prepare(req)
        hello = await s.receive_json(timeout=15)
        name = str(hello['name']).strip()[:28] or 'Device'
        code = hello['code']
        if code is None:
            while True:
                code = ''.join(secrets.choice(ALPHABET) for _ in range(8))
                if code not in rooms:
                    break
            rooms[code] = {}
        if not isinstance(code, str) or code not in rooms or len(rooms[code]) >= 10:
            await s.send_json(dict(error='Room unavailable or full. Check your code.'))
            return s
        room = rooms[code]
        room[key] = (name, s)
        qr = qrcode.make(origin + '/#' + code, image_factory=SvgPathImage, border=4)
        await s.send_json(dict(code=code, svg=qr.to_string().decode()))
        await roster(room)
        async for message in s:
            if message.type != WSMsgType.TEXT:
                break
            data = json.loads(message.data)
            to, item = data['to'], data['item']
            if not isinstance(to, str) or not valid(item):
                await s.send_json(dict(error='Invalid transfer.'))
                continue
            if to not in room or to == key:
                await s.send_json(dict(error='Recipient disconnected.', id=item['id']))
                continue
            try:
                await asyncio.wait_for(room[to][1].send_json(dict(sender=key, name=name, item=item)), 15)
            except (TimeoutError, ConnectionError):
                await s.send_json(dict(error='Transfer interrupted.', id=item['id']))
    except (TimeoutError, ValueError, TypeError, AttributeError, KeyError, ConnectionError):
        pass
    finally:
        if room is not None:
            room.pop(key, None)
            if room:
                await roster(room)
            else:
                rooms.pop(code, None)
        active -= 1
        await s.close()
    return s

async def reset(app):
    async def clear():
        while True:
            await asyncio.sleep(60)
            attempts.clear()
    task = asyncio.create_task(clear())
    yield
    task.cancel()

app.cleanup_ctx.append(reset)
app.add_routes([web.get('/', home), web.get('/socket', connect)])
app.router.add_static('/static', BASE / 'static')
if __name__ == '__main__':
    web.run_app(app, host='0.0.0.0', port=int(os.getenv('PORT','8080')))

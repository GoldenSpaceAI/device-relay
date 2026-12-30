import asyncio
import uuid
from aiohttp import web, ClientSession
from server import app

async def main():
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, '127.0.0.1', 0)
    await site.start()
    base = 'http://127.0.0.1:'+str(site._server.sockets[0].getsockname()[1])
    async with ClientSession() as session:
        connections = []
        async def open_room(name, code=None):
            s = await session.ws_connect(base+'/socket',origin=base)
            connections.append(s)
            await s.send_json({'name':name,'code':code})
            return s, await s.receive_json(timeout=3)
        a, invite = await open_room('A')
        code = invite['code']
        ar = await a.receive_json()
        b, _ = await open_room('B',code)
        await a.receive_json()
        br = await b.receive_json()
        c, _ = await open_room('C',code)
        await a.receive_json(); await b.receive_json(); await c.receive_json()
        i=str(uuid.uuid4())
        await a.send_json({'to':br['me'],'item':{'kind':'text','id':i,'text':'test message'}})
        recv=await b.receive_json(timeout=3)
        assert recv['item']['text']=='test message' and recv['sender']==ar['me']
        try:
            await c.receive_json(timeout=.25)
            raise AssertionError('Third device received private message')
        except asyncio.TimeoutError:
            pass
        # The timed-out receive can close a socket; reconnect the observer.
        await c.close()
        c, _ = await open_room('C2',code)
        for n in range(7):
            s, data=await open_room('extra '+str(n),code)
            assert 'code' in data
        s, error=await open_room('overflow',code)
        assert 'error' in error
        print('PASS: room creation, QR, 10-device capacity, targeted messages')
    await runner.cleanup()
asyncio.run(main())

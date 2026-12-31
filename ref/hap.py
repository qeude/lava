# A HomeKit controller that is not ours (aiohomekit, in Home Assistant's image) against Lava's bridge: pairing, encrypted sessions, reads, writes, events.
# Usage: hap.py PORT PIN   -- against test data only: it writes values.
import asyncio,json,sys,logging
from unittest.mock import MagicMock
from aiohomekit.controller.ip.discovery import IpDiscovery
from aiohomekit.controller.ip.pairing import IpPairing
from aiohomekit.characteristic_cache import CharacteristicCacheMemory
async def main():
    port=int(sys.argv[1]); ctl=MagicMock(); ctl.pairings={}; ctl._char_cache=CharacteristicCacheMemory()
    de=MagicMock(); de.addresses=['127.0.0.1']; de.address='127.0.0.1'; de.port=port; de.feature_flags=0; de.id='aa:bb:cc:dd:ee:01'
    d=IpDiscovery(ctl,de)
    try:
        f=await d.async_start_pairing('x'); await f('111-22-333'); print('BAD wrong code accepted')
    except Exception as e: print('wrong code refused:',type(e).__name__)
    await d.close(); d=IpDiscovery(ctl,de)
    f=await d.async_start_pairing('x'); p=await f(sys.argv[2]); print('paired')
    acc=await p.list_accessories_and_characteristics(); print(len(acc),'accessories'); json.dump(acc,open('/w/ours.json','w'))
    print('pairings',[(x['controllerType']) for x in await p.list_pairings()])
    by={(a['aid'],s['iid']):s for a in acc for s in a['services']}
    q=IpPairing(ctl,dict(p.pairing_data)); got=[]; own=[]
    q.dispatcher_connect(lambda e: got.append(dict(e))); p.dispatcher_connect(lambda e: own.append(dict(e)))
    fan=4227293881; cover=467886115; plug=2114983984; bulb=3935868807
    chars=[(fan,9),(fan,10),(fan,11),(fan,12),(fan,14),(fan,18),(cover,9),(cover,10),(cover,11),(plug,10),(bulb,9)]
    print('read',await q.get_characteristics(chars))
    await q.subscribe(chars); await p.subscribe(chars); await asyncio.sleep(.5); got.clear(); own.clear()
    print('write',await p.put_characteristics([(fan,9,1),(fan,12,42)]),await p.put_characteristics([(fan,11,1)]),await p.put_characteristics([(fan,18,True)]),await p.put_characteristics([(plug,10,True)]),await p.put_characteristics([(cover,10,60)]),await p.put_characteristics([(cover,12,True)]),await p.put_characteristics([(bulb,11,200),(bulb,12,50),(bulb,10,80)]))
    await asyncio.sleep(1); print('events to the other',got); print('events to the writer',own)
    print('removed',await p.remove_pairing(p.pairing_data['iOSPairingId']))
    await d.close(); await q.close(); await p.close()
asyncio.run(asyncio.wait_for(main(),50))

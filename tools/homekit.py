# Runs in Home Assistant's own image, without network: builds the bridge's accessories with its code, so that Lava shows Apple Home the very same ones.
# In /hk: .storage (registries, homekit aids and iids) and states.json. Prints the accessories; those that came from an entity say which.
import asyncio,json,logging,sys
from unittest.mock import MagicMock,patch
sys.path.insert(0,'/usr/src/homeassistant')
from homeassistant.core import HomeAssistant
from homeassistant import loader
async def main():
    hass=HomeAssistant('/hk'); loader.async_setup(hass)
    from homeassistant import bootstrap,config_entries
    hass.config_entries=config_entries.ConfigEntries(hass,{})
    await bootstrap.async_load_base_functionality(hass)
    from homeassistant.components import homekit
    from homeassistant.components.homekit import HomeKit
    from homeassistant.components.homekit.aidmanager import AccessoryAidStorage
    from homeassistant.components.homekit.iidmanager import AccessoryIIDStorage
    from homeassistant.helpers.entityfilter import convert_filter,FILTER_SCHEMA
    entry=sys.argv[1]; opt=json.load(open('/hk/options.json'))
    for i,s,a in json.load(open('/hk/states.json')): hass.states.async_set(i,s or 'unavailable',a)
    k=HomeKit.__new__(HomeKit)
    import inspect; sig=inspect.signature(HomeKit.__init__)
    kw={'hass':hass,'name':'HASS Bridge','port':21064,'ip_address':'127.0.0.1','entity_filter':FILTER_SCHEMA(opt['filter']),'exclude_accessory_mode':True,'entity_config':{},'homekit_mode':'bridge','advertise_ips':['127.0.0.1'],'entry_id':entry,'entry_title':'HASS Bridge','devices':[]}
    k.__init__(**{p:kw.get(p) for p in sig.parameters if p!='self'})
    k.aid_storage=AccessoryAidStorage(hass,entry); k.iid_storage=AccessoryIIDStorage(hass,entry)
    await k.aid_storage.async_initialize(); await k.iid_storage.async_initialize()
    k.setup(MagicMock(),'0'*32)
    await k._async_create_accessories()
    out=k.driver.accessory.to_HAP()
    for a,acc in zip(out,[k.driver.accessory]+list(k.driver.accessory.accessories.values())):
        assert a['aid']==acc.aid; a['entity']=getattr(acc,'entity_id','') if a['aid']!=1 else ''; a['kind']=type(acc).__name__
        a['battery']=getattr(acc,'linked_battery_sensor',None) or ''; a['charging']=getattr(acc,'linked_battery_charging_sensor',None) or ''
    open('/hk/hash','w').write(k.driver.accessories_hash)
    json.dump(out,open('/hk/accessories.json','w'),ensure_ascii=False)
    import os; os._exit(0)
logging.basicConfig(level=logging.WARNING); asyncio.run(main())

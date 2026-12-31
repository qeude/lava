# Runs in Home Assistant's own image, without network: writes what its registries answer to the interface and the app, for Lava to answer the same.
# In /hk: .storage (the registries). Writes /hk/out/registry/ and /hk/out/results/.
import asyncio,json,os,sys
sys.path.insert(0,'/usr/src/homeassistant')
from homeassistant.core import HomeAssistant
from homeassistant import bootstrap,config_entries,loader
from homeassistant.helpers import area_registry as ar,device_registry as dr,entity_registry as er,floor_registry as fr,label_registry as lr
from homeassistant.components.config import floor_registry as cf,label_registry as cl
from homeassistant.helpers.json import json_bytes
LEFT=('marketplace','google_translate','conversation')
async def main():
    hass=HomeAssistant('/hk'); loader.async_setup(hass); hass.config_entries=config_entries.ConfigEntries(hass,{})
    await bootstrap.async_load_base_functionality(hass)
    os.makedirs('/hk/out/registry'); os.makedirs('/hk/out/results')
    # orjson writes without spaces, which src/socket.blood counts on.
    def put(name,x): open('/hk/out/'+name,'wb').write(json_bytes(x))
    def raw(name,all): open('/hk/out/'+name,'wb').write(b'['+b','.join(x for x in all if x is not None)+b']')
    ents=[e for e in er.async_get(hass).entities.values() if e.platform not in LEFT and not (e.domain=='camera' and e.platform=='dreame_vacuum')]
    raw('registry/display.json',[e.display_json_repr for e in ents if e.disabled_by is None]); raw('registry/entities.json',[e.partial_json_repr for e in ents])
    for e in ents: put(f'registry/{e.entity_id}.json',e.extended_dict)
    d=dr.async_get(hass); used={e.device_id for e in ents}
    raw('registry/devices.json',[x.json_repr for x in [*d.devices,*getattr(d,'child_devices',[])]])
    put('results/config.area_registry.list.json',[x.json_fragment for x in ar.async_get(hass).async_list_areas()])
    put('results/config.floor_registry.list.json',[cf._entry_dict(x) for x in fr.async_get(hass).async_list_floors()])
    put('results/config.label_registry.list.json',[cl._entry_dict(x) for x in lr.async_get(hass).async_list_labels()])
    os._exit(0)
asyncio.run(main())

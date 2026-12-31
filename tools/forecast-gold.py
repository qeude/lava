import json,zoneinfo,os,time
os.environ['TZ']='Europe/Paris';time.tzset()
import metno
from homeassistant.components.met.const import FORECAST_MAP
from homeassistant.components.met.weather import format_condition
w=metno.MetWeatherData({'lat':'48.8566','lon':'2.3522','msl':'35'},websession=object()); w.data=json.load(open('/out/met.json')); z=zoneinfo.ZoneInfo('Europe/Paris')
def conv(l):
    r=[]
    for m in l:
        i={k.removeprefix('native_'):m[v] for k,v in FORECAST_MAP.items() if m.get(v) is not None}
        if i.get('condition'): i['condition']=format_condition(i['condition'])
        for k in('temperature','templow'):
            if k in i: i[k]=round(i[k],1)
        for k in('precipitation','pressure','wind_speed','wind_gust_speed'):
            if k in i: i[k]=round(float(i[k]),2)
        if 'humidity' in i: i['humidity']=round(i['humidity'])
        r.append(i)
    return r
print(json.dumps({'daily':conv(w.get_forecast(z,False,0)),'hourly':conv(w.get_forecast(z,True,range_stop=49)),'now':w.get_current_weather()}))

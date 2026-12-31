import datetime as d,random,json,zoneinfo
from homeassistant.helpers.sun import get_observer_astral_event_next as nx
import astral,astral.sun as S,holidays
random.seed(4); U=d.timezone.utc; Z=zoneinfo.ZoneInfo('Europe/Paris')
from homeassistant.util import dt as du
du.set_default_time_zone(Z)
E=d.datetime(1970,1,1,tzinfo=U); ns=lambda t:((t-E)//d.timedelta(microseconds=1))*1000
out=[]
for i in range(400):
    la,lo,h=random.choice([(48.8566,2.3522,35),(43.3,5.4,0),(50.6,3.05,20),(48.39,-4.49,60)]); o=astral.Observer(la,lo,h)
    t=d.datetime(2026,1,1,tzinfo=U)+d.timedelta(seconds=random.randrange(6*365*86400))
    g=lambda e,x=None:ns(nx(o,e,t,depression=x))
    out.append([la,lo,h,ns(t),(t.astimezone(Z).date()-d.date(1970,1,1)).days,g('dawn',6),g('sunrise'),g('noon'),g('sunset'),g('dusk',6),g('midnight'),g('dawn',18),g('dusk',-10),round(S.elevation(o,t),2),round(S.azimuth(o,t),2)])
hs=sorted((x-d.date(1970,1,1)).days for y in range(2026,2041) for x in holidays.country_holidays('FR',years=y))
json.dump({'sky':out,'holidays':hs},open('/out/sky.json','w'))

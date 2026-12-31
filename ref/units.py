"""Run inside the reference container: prints src/units.blood, the table of units Home Assistant converts between."""
from homeassistant.components.recorder import statistics as S
def q(s): return s.replace('\\','\\\\').replace('"','\\"').replace('$','\\$')
rows=[]; skipped=[]
for c in S._PRIMARY_UNIT_CONVERTERS+S._SECONDARY_UNIT_CONVERTERS:
    for u in sorted(c.VALID_UNITS,key=str):
        r=c._UNIT_CONVERSION.get(u)
        kind='inverse' if u in c._UNIT_INVERSES else 'plain'
        if r is None: skipped.append((c.UNIT_CLASS,u)); continue
        rows.append(f"{c.UNIT_CLASS}|{'' if u is None else u}|{float(r)!r}|{kind}")
prim=[f"{'' if u is None else u}|{c.UNIT_CLASS}" for u,c in sorted(S.STATISTIC_UNIT_TO_UNIT_CONVERTER.items(),key=lambda x:str(x[0]))]
print("/// Written by ref/units.py from Home Assistant's own table: do not edit.\nnamespace lava\n")
print("/// class|unit|how many make one of the base unit|plain or inverse"); print('pub const UNITS: str = "'+q('\n'.join(rows)).replace('\n','\\n')+'"')
print("/// unit|the class it means when nothing else says"); print('pub const UNIT_CLASSES: str = "'+q('\n'.join(prim)).replace('\n','\\n')+'"')
import sys; print('no plain factor:',skipped,file=sys.stderr)

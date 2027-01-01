#!/bin/sh
# Removes hours of statistics from a copy of the real history, lets the server count them again, and compares.
cd "$(dirname "$0")/.." || exit 1; pkill -x lava; sleep 0.3; umask 077; D=$HOME/.cache/lava/data-hist
tools/history-test.sh >/dev/null 2>&1; rm -f "$D"/home-assistant_v2.db*; cp --reflink=auto ref/real/history.db "$D/home-assistant_v2.db"
python3 - "$D" <<'P'
import sqlite3,sys
d=sqlite3.connect(sys.argv[1]+'/home-assistant_v2.db'); last=d.execute('select max(start_ts) from statistics_short_term').fetchone()[0]; cut=(last//3600-3)*3600
import datetime as t
for q in('delete from statistics_short_term where start_ts>=?','delete from statistics where start_ts>=?'):d.execute(q,(cut,))
d.execute('delete from statistics_runs where start>=?',(t.datetime.fromtimestamp(cut,t.UTC).strftime('%Y-%m-%d %H:%M:%S.%f'),)); d.commit()
P
setsid ./build/lava serve "$D" web release 18124 > build/log 2>&1 &
sleep "${1:-32}"; cat build/log
python3 - "$D" <<'P'
import sqlite3,sys
a=sqlite3.connect('file:ref/real/history.db?mode=ro',uri=True); b=sqlite3.connect('file:'+sys.argv[1]+'/home-assistant_v2.db?mode=ro',uri=True)
last=a.execute('select max(start_ts) from statistics_short_term').fetchone()[0]; cut=(last//3600-3)*3600
print('up to',b.execute('select max(start) from statistics_runs').fetchone(),b.execute('pragma integrity_check').fetchone())
for t,end in(('statistics_short_term',last),('statistics',last//3600*3600-1)):
  q=f'select m.statistic_id,s.start_ts,s.mean,s.mean_weight,s.min,s.max,s.last_reset_ts,s.state,s.sum from {t} s join statistics_meta m on m.id=s.metadata_id where s.start_ts>={cut} and s.start_ts<={end}'
  x,y=({r[:2]:r[2:] for r in d.execute(q)} for d in(a,b)); bad={}
  for k in x.keys()|y.keys():
    p,r=x.get(k),y.get(k)
    if p is None or r is None or any((u is None)!=(v is None) or u is not None and abs(u-v)>1e-8*max(1,abs(u),abs(v)) for u,v in zip(p,r)): bad.setdefault(k[0],[]).append((k[1],p,r))
  print(t,len(x),'rows of Home Assistant,',len(y),'of Lava,',sum(map(len,bad.values())),'differ')
  for k,v in list(bad.items())[:12]:print('  ',k,len(v),sorted(v)[0])
P
pkill -x lava

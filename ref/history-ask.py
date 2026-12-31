#!/usr/bin/env python3
"""Writes real/history/{entities,asks}.json from real/history.db: what both servers are given, and what they are asked."""
import json, sqlite3, datetime as D
d = sqlite3.connect('file:real/history.db?mode=ro', uri=True)
ids = d.execute("select metadata_id, entity_id from states_meta order by entity_id").fetchall()
ents = []
for m, e in ids:
    r = d.execute("select state, shared_attrs from states left join state_attributes using(attributes_id) where metadata_id=? order by last_updated_ts desc limit 1", (m,)).fetchone()
    if r and r[0] is not None: ents.append({'entity_id': e, 'state': r[0], 'attributes': json.loads(r[1] or '{}')})
json.dump(ents, open('real/history/entities.json', 'w'))
end = int(d.execute("select max(last_updated_ts) from states").fetchone()[0]) - 600
iso = lambda t: D.datetime.fromtimestamp(t, D.UTC).isoformat()
H, DAY = 3600, 86400
names = [e['entity_id'] for e in ents]
busy = [r[0] for r in d.execute("select m.entity_id from states s join states_meta m on m.metadata_id=s.metadata_id group by s.metadata_id order by count(*) desc limit 4")]
asks = []
def hist(ids, back, length, **k): asks.append({'type': 'history/history_during_period', 'start_time': iso(end-back), 'end_time': iso(end-back+length), 'entity_ids': ids, **k})
for i in range(0, len(names), 24):
    hist(names[i:i+24], DAY, DAY)
    hist(names[i:i+24], 3*DAY, 6*H, minimal_response=True, no_attributes=True)
for b in busy:
    hist([b], 2*H, 2*H, significant_changes_only=False)
    hist([b], 2*H, 2*H, significant_changes_only=False, minimal_response=True)
hist(names[:40], 9*DAY, H, include_start_time_state=False)
hist(names[:40], 20*DAY, DAY); hist(names[:40], 11*DAY, DAY); hist(['light.nowhere'], DAY, DAY); hist(['bad'], DAY, DAY)
asks.append({'type': 'history/history_during_period', 'start_time': 'tomorrow', 'entity_ids': names[:1]})
for i in range(0, len(names), 40):
    asks.append({'type': 'history/stream', 'start_time': iso(end-DAY), 'end_time': iso(end), 'entity_ids': names[i:i+40], 'minimal_response': True, 'significant_changes_only': False, 'no_attributes': True})
stats = [r[0] for r in d.execute("select statistic_id from statistics_meta order by id")]
def stat(period, back, length, ids=stats, **k): asks.append({'type': 'recorder/statistics_during_period', 'start_time': iso(end-back), 'end_time': iso(end-back+length), 'statistic_ids': ids, 'period': period, **k})
stat('5minute', 6*H, 6*H); stat('hour', 3*DAY, 3*DAY); stat('day', 30*DAY, 30*DAY); stat('week', 120*DAY, 120*DAY); stat('month', 400*DAY, 400*DAY); stat('year', 900*DAY, 900*DAY)
stat('day', 90*DAY, 90*DAY, types=['change']); stat('hour', 2*DAY, DAY, types=['sum', 'state']); stat('month', 200*DAY, 200*DAY, types=['mean', 'min', 'max'])
stat('hour', DAY, DAY, units={'temperature': '°F', 'distance': 'km', 'data_rate': 'Mbit/s'}); stat('day', 5*DAY, 5*DAY, ids=['sensor.nowhere'])
asks += [{'type': 'recorder/list_statistic_ids'}, {'type': 'recorder/list_statistic_ids', 'statistic_type': 'sum'}, {'type': 'recorder/list_statistic_ids', 'statistic_type': 'mean'},
         {'type': 'recorder/get_statistics_metadata', 'statistic_ids': stats[:5]}]
for s in stats[::4] + stats[32:36]:
    for length in (H//2, 5*H, 3*DAY, 60*DAY):
        asks.append({'type': 'recorder/statistic_during_period', 'statistic_id': s, 'fixed_period': {'start_time': iso(end-length-1234), 'end_time': iso(end-1234)}})
def log(back, length, **k): asks.append({'type': 'logbook/get_events', 'start_time': iso(end-back), 'end_time': iso(end-back+length), **k})
for k in range(0, 10): log((k+1)*DAY, DAY)
for i in range(0, len(names), 60): log(2*DAY, 2*DAY, entity_ids=names[i:i+60])
for (c,) in d.execute("select distinct lower(hex(context_id_bin)) from events join event_types on event_types.event_type_id=events.event_type_id where event_types.event_type in ('automation_triggered','script_started') order by time_fired_ts desc limit 8"):
    n = int(c, 16); u = ''
    for _ in range(26): u = '0123456789ABCDEFGHJKMNPQRSTVWXYZ'[n & 31] + u; n >>= 5
    log(10*DAY, 10*DAY, context_id=u)
json.dump(asks, open('real/history/asks.json', 'w'))
print(len(ents), 'entities', len(asks), 'asks')

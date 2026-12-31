# Compares build/whole-ours with build/whole-real, entity by entity.
import json
ours={e['entity_id']:e for e in json.load(open('build/whole-ours'))}; n=same=0; real=set()
for l in open('build/whole-real'):
    i,s,a=json.loads(l); n+=1; real.add(i); o=ours.get(i)
    if not o: print('MISSING',i,s); continue
    def eq(x,y):
        try: return float(x)==float(y)
        except (ValueError,TypeError): return x==y
    d=[] if eq(o['state'],s) else [f"state {s} | {o['state']}"]
    d+=[f'{k} {json.dumps(v,ensure_ascii=False)[:90]} | {json.dumps(o["attributes"][k],ensure_ascii=False)[:90] if k in o["attributes"] else "none"}' for k,v in a.items() if o['attributes'].get(k)!=v]
    if d: print('DIFF',i,'; '.join(d)[:420])
    else: same+=1
print('ONLY OURS',sorted(set(ours)-real)); print(n,'real,',same,'same')

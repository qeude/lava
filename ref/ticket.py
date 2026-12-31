# Prints an access token signed as Home Assistant does, for the first long-lived session of DIR's state.json (or that of USERNAME). Usage: ref/ticket.py DIR [USERNAME]
import base64,hashlib,hmac,json,sys,time
s=json.load(open(sys.argv[1]+'/state.json')); who=next((u['id'] for u in s['users'] if len(sys.argv)>2 and u['username']==sys.argv[2]),None)
r=next(r for r in s['refresh'] if r['key'] and (r['user']==who if who else not r['token']))
e=lambda b:base64.urlsafe_b64encode(b).rstrip(b'=').decode(); n=int(time.time()); j=lambda x:e(json.dumps(x,separators=(',',':')).encode())
m=j({'alg':'HS256','typ':'JWT'})+'.'+j({'iss':r['id'],'iat':n,'exp':n+3600}); print(m+'.'+e(hmac.new(r['key'].encode(),m.encode(),hashlib.sha256).digest()))

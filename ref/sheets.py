# Puts the captures side by side, with an arrow on what changed.
from PIL import Image,ImageDraw,ImageFont
import glob
f=ImageFont.truetype(glob.glob('/usr/share/fonts/**/*Sans-Bold.ttf',recursive=True)[0],26); R='#ff5a00'
def sheet(items,h,out,arrows=()):
    ims=[(t,Image.open('shots/'+p+'.png').convert('RGB')) for t,p in items]; ims=[(t,i.resize((round(i.width*h/i.height),h))) for t,i in ims]
    W=Image.new('RGB',(sum(i.width for _,i in ims)+30*(len(ims)+1),h+100),'#55585f'); d=ImageDraw.Draw(W); x=30; at=[]
    for t,i in ims: d.text((x,24),t,fill='white',font=f); W.paste(i,(x,70)); at.append(x); x+=i.width+30
    for n,(x1,y1),(x2,y2),t in arrows:
        a,b=(at[n]+x1,70+y1),(at[n]+x2,70+y2); d.line([a,b],fill=R,width=6); s=1 if x2>x1 else -1; d.polygon([(b[0]+14*s,b[1]),(b[0]-10*s,b[1]-13),(b[0]-10*s,b[1]+13)],fill=R)
        w=d.textlength(t,font=f); tx=a[0]-w-24 if s>0 else a[0]; d.rounded_rectangle([tx,a[1]-24,tx+w+24,a[1]+24],8,fill=R); d.text((tx+12,a[1]-17),t,fill='white',font=f)
    W.save(out)
sheet([('Clair','show-light-phone'),('Sombre','show-dark-phone'),('Profil de Guest','show-guest'),('Second onglet (exemple)','show-tab')],1100,'shots/lava-telephone.png')
sheet([("Aujourd'hui : Home Assistant",'ha-light-desk'),('Lava','show-light-desk')],900,'shots/lava-ordinateur.png',[(0,(330,620),(262,620),'barre retirée'),(1,(1180,28),(1375,28),'profil'),(1,(420,28),(185,28),'onglets')])

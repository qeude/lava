from PIL import Image,ImageChops
for s in('dark','light'):
    for n in('phone-card','desk-card'):
        a,b=(Image.open(f'shots/{w}-{s}-{n}.png').convert('RGB') for w in('ha','lava'))
        d=ImageChops.difference(a,b).convert('L').point(lambda v:255 if v>8 else 0); print(s,n,a.size,'differ',sum(d.histogram()[1:]),'px box',d.getbbox())

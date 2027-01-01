"""Generate original synthetic retro robot sprites for the test fixture."""
from PIL import Image, ImageDraw
from pathlib import Path

def create(faults=False):
    im=Image.new("RGBA",(128,32))
    d=ImageDraw.Draw(im)
    for i in range(4):
        if faults and i==3: continue
        x=i*32
        dx=0 if not (faults and i==2) else -7
        dy=0 if not (faults and i==1) else -6
        def rect(box,color):
            a,b,c,e=box; d.rectangle((x+a+dx,b+dy,x+c+dx,e+dy),fill=color)
        rect((10,5,21,12),"#9fb8d6");rect((8,12,23,22),"#364969")
        rect((12,8,14,10),"#ffee76");rect((18,8,20,10),"#ffee76")
        rect((11,23,15,27),"#5ae6d1");rect((17,23,21,27),"#5ae6d1")
        if i%2==0: rect((6,14+i,9,18+i),"#5ae6d1")
        else: rect((22,14+i,25,18+i),"#5ae6d1")
    return im

if __name__=="__main__":
    here=Path(__file__).parent
    create().save(here/"demo_pass.png")
    create(True).save(here/"demo_fail.png")

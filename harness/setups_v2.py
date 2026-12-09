"""Draws charts/setups-v2.png, the two-setup diagram used in the article and README.
Run from anywhere: python3 harness/setups_v2.py (needs Pillow and the Inter font)."""
import os
from PIL import Image, ImageDraw, ImageFont
F='/usr/share/fonts/opentype/inter/'
T=ImageFont.truetype(F+'Inter-Bold.otf',46); H=ImageFont.truetype(F+'Inter-Bold.otf',34)
B=ImageFont.truetype(F+'Inter-Regular.otf',29); BB=ImageFont.truetype(F+'Inter-SemiBold.otf',29)
W,Hh=1456,1000; im=Image.new('RGB',(W,Hh),'white'); d=ImageDraw.Draw(im)
d.text((28,26),"How I set up the test",font=T,fill='black')
M=28;G=40;pw=(W-2*M-G)//2
def box(x,y,w,h,lines,lw=3):
    d.rectangle([x,y,x+w,y+h],outline='black',width=lw); yy=y+16
    for t,fnt in lines: d.text((x+20,yy),t,font=fnt,fill='black'); yy+=40
def arrow(x,y1,y2):
    d.line([x,y1,x,y2-14],fill='black',width=3); d.polygon([(x-11,y2-16),(x+11,y2-16),(x,y2)],fill='black')
top=110
for i,(title,boxes) in enumerate([
 ("Setup 1: Table and column names only",[[("Table and column names",BB),("8 tables, 56 columns",B),("e.g. oh: doc, bt, odt, tot_c",B)]]),
 ("Setup 2: Table and column names + Auto Ontology",[[("Table and column names",BB),("8 tables, 56 columns",B)],
   [("+ What Auto Ontology adds",BB),("- Data type of every column",B),("- 5 sample values per column",B),("- What each table means (8)",B),("- What each column means (46)",B),("   incl. \"dates are YYYYMMDD numbers\"",B),("- How tables join (10 links)",B)]])]):
    x=M+i*(pw+G)
    d.text((x,top),title.split(": ")[1],font=H,fill='black')
    y=top+64
    hs=[]
    for b in boxes:
        h=len(b)*40+30; box(x,y,pw,h,b); y+=h+16
    y=y-16
    if i==0: ys=y; y=top+64+(2*40+30+16)+(7*40+30)
    else: ys=y
    arrow(x+pw//2,ys,y+60); y+=60
    box(x,y,pw,110,[("Agent: Gemini 4 Neon",BB),("gets a question, writes SQL",B)]); y+=110
    arrow(x+pw//2,y,y+50); y+=50
    box(x,y,pw,70,[("Answer",BB)])
    last=y+70
d.line([M+pw+G//2,top,M+pw+G//2,last],fill='#999',width=2)
im=im.crop((0,0,W,last+30))
out=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','charts','setups-v2.png')
im.save(out); print(im.size)

from pathlib import Path
from PIL import Image, ImageDraw
BASE=Path(__file__).parent
with Image.new('RGB',(960,600),'#e6eef5') as im:
    d=ImageDraw.Draw(im)
    d.rectangle((100,130,860,480),fill='#b4c9d8',outline='#344b60',width=4)
    for x in range(140,820,100): d.rectangle((x,200,x+65,330),fill='#f6f9fc',outline='#476075',width=3)
    d.text((120,80),'SYNTHETIC DEMO - NOT A REAL PROPERTY',fill='#203b50')
    e=Image.Exif(); e[271]='Demo Camera'; e[272]='Synthetic Model'; e[315]='Demo Office'; e[306]='2026:01:01 12:00:00'; e[274]=1
    e[34853]={1:'N',2:(0.0,0.0,0.0),3:'E',4:(0.0,0.0,0.0)}
    im.save(BASE/'metadata_demo.jpg',exif=e,quality=95,comment=b'Synthetic private note')
    im.save(BASE/'clean_demo.jpg',quality=95)

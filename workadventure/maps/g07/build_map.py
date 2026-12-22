import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

root = Path(__file__).parent
out = root / "room"
W,H = 40,28
art = Image.new("RGB",(W*32,H*32),"#101c30")
d = ImageDraw.Draw(art)
solid = set()
ink = "142439"
mint = "54f2ce"
gold = "ffbe62"
white = "edfaff"

def box(x,y,w,h,color):
    d.rectangle((x,y,x+w-1,y+h-1),fill="#"+color)

def label(x,y,s,size,color=white):
    try:
        font = ImageFont.truetype("consolab.ttf", size)
    except OSError:
        font = ImageFont.truetype("DejaVuSansMono-Bold.ttf", size)
    d.fontmode="1"
    d.text((x,y),s,font=font,fill="#"+color,anchor="mm")

def block(x,y,w,h):
    solid.update((i,j) for i in range(x,x+w) for j in range(y,y+h))

def plant(x,y):
    block(x,y,1,1)
    x,y=x*32,y*32
    box(x+4,y+22,26,9,"1c3143")
    box(x+7,y+16,18,13,"a95749")
    box(x+6,y+16,19,5,"ffa264")
    box(x+9,y+21,4,7,"ec8155")
    for a,b in [(0,5),(12,4),(6,-4),(4,9),(15,10)]:
        box(x+a,y+b,12,8,"13655a")
        box(x+a+2,y+b-3,8,9,"24ac76")
        box(x+a+2,y+b-3,4,4,"76e99e")

def rack(i,j):
    block(i,j,2,2)
    x,y=i*32,j*32
    box(x,y,64,64,ink)
    for k in (3,33):
        box(x+k,y+3,28,58,"415979")
        for a in range(5):
            b=y+7+a*10
            box(x+k+2,b,24,8,"122337")
            box(x+k+5,b+2,3,3,[mint,gold,"4eb2ed"][a%3])
            box(x+k+12,b+3,11,2,"6389a4")


for j in range(H):
    for i in range(W):
        x,y=i*32,j*32
        box(x,y,32,32,"293c55")
        box(x,y,31,31,("435976","405572")[(i+j)%2])
        box(x+1,y+1,29,1,"526783")
        if i in (0,39) or j==27:
            block(i,j,1,1)
            box(x,y,32,32,ink)
            box(x+3,y+3,26,26,"253957")
            box(x+5,y+5,22,2,"47617a")
block(0,0,W,4)
box(0,0,1280,128,ink)
for x in range(32,1248,96):
    box(x,12,92,98,"324969")
    box(x+4,18,84,78,"597591")
    box(x+7,22,78,70,"173659")
    for k in range(6):
        h=12+((k*17+x)%32)
        box(x+9+k*12,90-h,11,h,"26527a")
        for a in range(6,h,8):
            box(x+12+k*12,90-a,4,3,"52b8d9")
    box(x+42,20,5,74,"738da2")
    box(x+7,22,78,4,"8deaf2")
    box(x+2,95,88,5,"9eb7c9")
box(352,13,576,96,ink)
box(358,19,564,84,"225066")
box(362,23,556,76,"122c41")
box(373,33,98,56,mint)
label(422,62,"G07",40,ink)
label(694,49,"RAG SUPPORT LAB",39)
label(694,82,"S U A S E C L A B   /   S C H M A L K A L D E N",14,mint)
for x in (36,1124):
    box(x,116,120,4,mint)
for i in (1,37):
    for j in (5,12,19): rack(i,j)
    for j in (9,16,23): plant(i+1,j)
for i in (4,35):
    for j in range(5,24):
        box(i*32+15,j*32,3,25,"6194aa")
for i in (6,12,27,33): plant(i,4)

layers=[]
def prop(name,kind,value):
    return dict(name=name,type=kind,value=value)

def layer(name,points,properties=None):
    data=[0]*(W*H)
    for x,y in points:
        data[y*W+x]=1
    layers.append(dict(name=name,type="tilelayer",width=W,height=H,data=data,
                       properties=properties or [],visible=True,x=0,y=0,opacity=1))

layer("start",[(x,25) for x in range(18,22)])
for row,accent in enumerate((mint,"85bcff",gold)):
    j=6+row*6
    y=j*32
    box(172,y-12,936,158,"273d56")
    box(172,y-12,936,3,accent)
    box(172,y+143,936,3,"597590")
    for a in (108,1140):
        label(a+16,y+69,chr(65+row),29,accent)
    for col in range(7):
        i=6+4*col
        x=i*32
        n=7*row+col+1
        block(i,j,4,2)
        layer("user-"+str(n),[(i+k,j+l) for k in (1,2) for l in (2,3)],
              [prop("silent","bool",True)])

        box(x+3,y+4,123,66,"142437")
        box(x+3,y,122,61,"8a4c42")
        box(x+3,y,122,54,"d58959")
        box(x+3,y,122,4,"ffcf87")
        for a in (9,20,34,48):
            box(x+7,y+a,114,2,"e89d64")
        box(x+8,y+7,112,3,"975740")
        box(x+29,y+13,70,37,"243c51")
        box(x+47,y+25,34,9,"849aac")
        box(x+59,y+18,10,14,"bbd1da")
        box(x+34,y-5,60,32,ink)
        box(x+38,y-1,52,23,"17526b")
        box(x+38,y-1,52,3,accent)
        for k,w in enumerate((19,31,12)):
            box(x+43,y+6+k*5,w,2,accent)
        box(x+44,y+37,40,9,"9ab1bd")
        for k in range(8): box(x+46+k*5,y+39,3,4,"435472")
        box(x+88,y+38,5,7,white)
        box(x+8,y+24,19,24,"f4ddbc")
        for k in range(3): box(x+11,y+28+5*k,12,2,"b4907d")
        box(x+101,y+14,21,24,ink)
        label(x+111,y+27,f"{n:02}",15,accent)

        box(x+40,y+75,48,37,"172940")
        box(x+46,y+67,36,39,"102336")
        box(x+49,y+70,30,30,"506c87")
        box(x+46,y+86,36,23,ink)
        box(x+49,y+89,30,14,"334c69")
        box(x+49,y+89,30,4,accent)
        box(x+60,y+114,8,5,accent)
        box(x+56,y+119,16,3,accent)

for i in (5,11,28,34): plant(i,25)
for x,msg in [(230,"01   TAKE A SEAT"),(935,"02   PRESS SPACE")]:
    box(x,784,220,48,ink)
    label(x+110,809,msg,19,mint)
box(552,768,176,90,"223c52")
for x in (552,724): box(x,768,4,90,mint)
label(640,785,"^   ^   ^",20,mint)
label(640,873,"G07   /   ARRIVALS",16)
box(32,800,96,64,ink)
box(32,800,4,64,gold)
label(80,821,"< EXIT",18,gold)
label(80,845,"LAB",16)
layer("laboratory",[(x,y) for x in (1,2,3) for y in (25,26)],
      [prop("exitUrl","string","/~/laboratory.wam")])


atlas=Image.new("RGBA",(32*32,32*(H+1)))
tiles={}
floor=[]
for y in range(H):
    for x in range(W):
        tile=art.crop((x*32,y*32,x*32+32,y*32+32))
        key=tile.tobytes()
        if key not in tiles:
            k=len(tiles)+2
            atlas.paste(tile,(k%32*32,k//32*32))
            tiles[key]=k+1
        floor.append(tiles[key])
layer("interior",[])
layers[-1]["data"]=floor
layer("walls",solid)
layers[-1]["data"]=[2*v for v in layers[-1]["data"]]
layers.append(dict(name="floorLayer",type="objectgroup",objects=[],opacity=1,visible=True,x=0,y=0,draworder="topdown"))
for n,l in enumerate(layers,1): l["id"]=n
height=((len(tiles)+33)//32)*32
atlas.crop((0,0,1024,height)).save(out/"g07.png")
art.save(root/"preview.png")
ts=dict(firstgid=1,name="G07",tilewidth=32,tileheight=32,columns=32,margin=0,spacing=0,
        image="g07.png",imageheight=height,imagewidth=1024,tilecount=height,
        tiles=[dict(id=1,properties=[prop("collides","bool",True)])])
m=dict(width=W,height=H,tilewidth=32,tileheight=32,layers=layers,tilesets=[ts],orientation="orthogonal",
       type="map",infinite=False,renderorder="right-down",version="1.10",tiledversion="1.11.2",
       nextlayerid=len(layers)+1,nextobjectid=1,properties=[prop("script","string","script.js")])
(out/"map.tmj").write_bytes((json.dumps(m,separators=(",",":"))+"\n").encode())



import base64
grid=[0]*(W*H)
for l in layers:
    name=l["name"]
    kind={"walls":-1,"start":-2,"laboratory":-3}.get(name)
    if name.startswith("user-"): kind=int(name[5:])
    if kind:
        for i,v in enumerate(l["data"]):
            if v: grid[i]=kind
html=(root/"preview.template.html").read_text(encoding="utf-8-sig")
png=base64.b64encode((root/"preview.png").read_bytes()).decode()
(root/"preview.html").write_text(html.replace("__GRID__",json.dumps(grid)).replace("__IMAGE__","data:image/png;base64,"+png),encoding="utf-8")

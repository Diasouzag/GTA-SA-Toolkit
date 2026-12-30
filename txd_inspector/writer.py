"""Small PC D3D9 TXD writer for opaque RGBA images and diagnostic variants."""
import struct
from pathlib import Path
from rwcore import inspect_bytes
from txd_inspector import inspect_txd

STAMP=0x1803ffff

def chunk(kind,body,stamp=STAMP):
    return struct.pack("<III",kind,len(body),stamp)+body

def rgb565(rgb):
    r,g,b=rgb[:3]
    return ((r*31+127)//255<<11)|((g*63+127)//255<<5)|((b*31+127)//255)

def unpack565(c):
    r=(c>>11)&31; g=(c>>5)&63; b=c&31
    return ((r<<3)|(r>>2),(g<<2)|(g>>4),(b<<3)|(b>>2))

def colors(a,b):
    x=unpack565(a); y=unpack565(b)
    if a>b:
        return [x,y,tuple((2*x[i]+y[i])//3 for i in range(3)),
                tuple((x[i]+2*y[i])//3 for i in range(3))]
    return [x,y,tuple((x[i]+y[i])//2 for i in range(3)),(0,0,0)]

def decode_bc1(data,w,h):
    if len(data)!=((w+3)//4)*((h+3)//4)*8: raise ValueError("BC1 size")
    out=bytearray(w*h*4); pos=0
    for by in range(0,h,4):
        for bx in range(0,w,4):
            a,b,bits=struct.unpack_from("<HHI",data,pos); pos+=8
            pal=colors(a,b)
            for y in range(4):
                for x in range(4):
                    idx=(bits>>(2*(y*4+x)))&3
                    if bx+x<w and by+y<h:
                        off=((by+y)*w+bx+x)*4
                        out[off:off+4]=bytes((*pal[idx],0 if a<=b and idx==3 else 255))
    return bytes(out)

def encode_bc1(rgba,w,h):
    """Opaque BC1, simple endpoint fit. Partial blocks replicate edge pixels."""
    if w<1 or h<1 or len(rgba)!=w*h*4: raise ValueError("RGBA size")
    if any(a!=255 for a in rgba[3::4]): raise ValueError("opaque input required")
    out=bytearray()
    for by in range(0,h,4):
        for bx in range(0,w,4):
            px=[]
            for y in range(4):
                for x in range(4):
                    off=(min(by+y,h-1)*w+min(bx+x,w-1))*4
                    px.append(tuple(rgba[off:off+3]))
            lo=min(px,key=lambda p:3*p[0]+6*p[1]+p[2])
            hi=max(px,key=lambda p:3*p[0]+6*p[1]+p[2])
            a,b=sorted((rgb565(lo),rgb565(hi)),reverse=True)
            if a==b:
                if a<65535: a+=1
                else: b-=1
            pal=colors(a,b)
            bits=0
            for i,p in enumerate(px):
                k=min(range(4),key=lambda j:sum((p[c]-pal[j][c])**2 for c in range(3)))
                bits|=k<<(2*i)
            out.extend(struct.pack("<HHI",a,b,bits))
    return bytes(out)

def bgra(rgba):
    b=bytearray(rgba)
    b[0::4],b[2::4]=rgba[2::4],rgba[0::4]
    return bytes(b)

def write_txd(name,w,h,rgba,format="BC1",raster_low=0,alpha_flag=False):
    """One texture, one mip, no palette. Format BC1 or BGRA32."""
    n=name.encode("ascii")
    if not 1<=len(n)<=31 or not 1<=w<=65535 or not 1<=h<=65535:
        raise ValueError("invalid name or dimensions")
    if len(rgba)!=w*h*4: raise ValueError("pixel length")
    if format=="BC1":
        pixels=encode_bc1(rgba,w,h); raster=0x200|raster_low
        d3d=int.from_bytes(b"DXT1","little"); depth=16; prop=8|int(alpha_flag)
    elif format=="BGRA32":
        pixels=bgra(rgba); raster=0x500|raster_low
        d3d=21; depth=32; prop=int(alpha_flag)
    else: raise ValueError(format)
    native=struct.pack("<I2BH32s32sIIHHBBBBI",9,6,17,0,n,b"",
                       raster,d3d,w,h,depth,1,4,prop,len(pixels))+pixels
    native_chunk=chunk(21,chunk(1,native)+chunk(3,b""))
    return chunk(22,chunk(1,struct.pack("<HH",1,2))+native_chunk+chunk(3,b""))

def read_bc1_txd(path):
    t=inspect_txd(path)
    if len(t.textures)!=1: raise ValueError("one texture required")
    tex=t.textures[0]
    if tex.d3d_format!="DXT1": raise ValueError("DXT1 required")
    m=tex.mipmaps[0]; data=Path(path).read_bytes()[m.offset:m.offset+m.size]
    return tex.name,tex.width,tex.height,decode_bc1(data,tex.width,tex.height)

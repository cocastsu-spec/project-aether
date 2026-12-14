"""Fast trusted profile for pinned PNG and cold-use decoding. No alternate frame cache."""
import struct,zlib
from PIL import Image
class FullRGB:
    size=1024,640
    width=1024
    height=640
    def __init__(self,b):
        if len(b)>950000 or b[:8]!=b'\x89PNG\r\n\x1a\n': raise ValueError('png envelope')
        i=8
        for k in [b'IHDR',b'pHYs',b'IDAT',b'IEND']:
            n=int.from_bytes(b[i:i+4],'big'); end=i+8+n
            if end+4>len(b) or b[i+4:i+8]!=k or int.from_bytes(b[end:end+4],'big')!=zlib.crc32(b[i+4:end]):raise ValueError('png structure or CRC')
            data=b[i+8:end]
            if k==b'IHDR' and data!=struct.pack('>IIBBBBB',1024,640,8,2,0,0,0):raise ValueError('profile')
            if k==b'pHYs' and (len(data)!=9 or data[-1]!=1):raise ValueError('density')
            if k==b'IEND' and data:raise ValueError('end')
            if k==b'IDAT':
                limit=640*3073; s=zlib.decompressobj()
                block=s.decompress(data,limit+1)
                if len(block)!=limit or not s.eof or s.unused_data or s.unconsumed_tail or any(block[::3073]):raise ValueError('pixels/filters')
                self.block=block
            i=end+4
        if i!=len(b):raise ValueError('trailing')
    def crop(self,rect):
        x,y,r,b=rect
        if not (0<=x<r<=1024 and 0<=y<b<=640):raise ValueError('bounds')
        raw=b''.join(self.block[i*3073+1+x*3:i*3073+1+r*3] for i in range(y,b))
        return Image.frombytes("RGB",(r-x,b-y),raw)

"""Lossless JPEG orientation changes and corresponding catalog geometry."""
import io,json,struct
from PIL import Image,ImageOps
from exifgps import _find_exif,_read_ifd,_write_ifd,replace_checked

def turned(im,steps):
    return im.transpose((None,Image.Transpose.ROTATE_270,Image.Transpose.ROTATE_180,Image.Transpose.ROTATE_90)[steps%4]) if steps%4 else im

def jpeg(data,steps):
    start,end,insert=_find_exif(data)
    tiff=bytearray(data[start+10:end]) if start is not None else bytearray.fromhex('49492a0008000000000000000000')
    order={b'II':'<',b'MM':'>'}[bytes(tiff[:2])]
    offset=struct.unpack_from(order+'I',tiff,4)[0]
    entries,following=_read_ifd(tiff,order,offset)
    tag=274
    old=struct.unpack(order+'H',entries[tag][8:10])[0] if tag in entries else 1
    cycle=(2,7,4,5) if old in (2,7,4,5) else (1,6,3,8)
    value=cycle[((cycle.index(old) if old in cycle else 0)+steps)%4]
    entry=struct.pack(order+'HHIHH',tag,3,1,value,0)
    if tag in entries:
        for i in range(struct.unpack_from(order+'H',tiff,offset)[0]):
            pos=offset+2+i*12
            if tiff[pos:pos+12]==entries[tag]:
                tiff[pos:pos+12]=entry
                break
    else:
        entries[tag]=entry
        if len(tiff)%2:tiff.append(0)
        struct.pack_into(order+'I',tiff,4,len(tiff))
        tiff.extend(_write_ifd(order,entries,following))
    body=b'Exif\x00\x00'+bytes(tiff)
    result=data[:insert]+b'\xff\xe1'+struct.pack('>H',len(body)+2)+body+data[end if start is not None else insert:]
    with Image.open(io.BytesIO(result)) as check:
        if check.getexif().get(tag)!=value:raise ValueError('EXIF-Drehung nicht lesbar')
        check.load()
    return result

def transform(box,w,h,steps):
    x,y,a,b=box
    if not a or not b:return box
    for _ in range(steps%4):
        x,y,a,b=h-y-b,x,b,a
        w,h=h,w
    return [x,y,a,b]

def rotate(db,index,path,item,steps,preview,jpg,cover):
    before=path.stat()
    im=turned(preview(path),item.get('turns',0)+steps)
    w,h=item['w'],item['h']
    for f in item['faces']:f[1:5]=transform(f[1:5],w,h,steps)
    for rid,box,usable in db.execute('SELECT rowid,box,usable FROM faces WHERE photo=?',(index,)).fetchall():
        new=transform(json.loads(box),w,h,steps)
        db.execute('UPDATE faces SET box=?,crop=? WHERE rowid=?',(json.dumps(new),cover(im,new) if usable else '',rid))
    item.pop('looks',None)
    thumb=im.copy()
    thumb.thumbnail((360,265))
    item.update(w=im.width,h=im.height,thumb=jpg(thumb),orientationFixed=True)
    physical=path.suffix.lower() in ('.jpg','.jpeg')
    if physical:
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='hashes'").fetchone():
            db.execute('DELETE FROM hashes WHERE path=?',(str(path),))
    else:item['turns']=(item.get('turns',0)+steps)%4
    db.execute('UPDATE photos SET data=? WHERE id=?',(json.dumps(item),index))
    if physical:replace_checked(path,before,jpeg(path.read_bytes(),steps))
    return {k:item[k] for k in ('thumb','w','h','faces','orientationFixed')}

def sky_hint(im):
    # A strong strip of blue sky at one side is only a suggestion.
    w,h=im.size
    if h<=w:return 0
    small=im.convert('RGB').resize((32,40))
    def score(region):
        pixels=small.crop(region)
        return sum(b-r>39 and b>g+9 and g>r and b>110 for r,g,b in pixels.getdata())/(pixels.width*pixels.height)
    left,right=score((0,0,8,40)),score((24,0,32,40))
    if abs(left-right)<.45 or max(left,right)<.56:return 0
    if max(score((0,0,32,10)),score((0,30,32,40)))>max(left,right)-.15:return 0
    return 1 if left>right else -1

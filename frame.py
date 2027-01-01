"""Borderless host: use the actual Win32 window region, including its child WebView."""
import ctypes as c
from ctypes import wintypes as w
import threading

_lock = threading.Lock()
_last = None

def bind(lib, name, result, *args):
    f = getattr(lib, name)
    f.restype, f.argtypes = result, args
    return f

def attach(window):
    global user, gdi, hwnd, rect, ismax, iconic, setregion, create, delete, getdpi
    user, gdi = c.windll.user32, c.windll.gdi32
    hwnd = window.native.Handle.ToInt64()
    rect = bind(user,'GetWindowRect',w.BOOL,w.HWND,c.POINTER(w.RECT))
    ismax = bind(user,'IsZoomed',w.BOOL,w.HWND)
    iconic = bind(user,'IsIconic',w.BOOL,w.HWND)
    setregion = bind(user,'SetWindowRgn',c.c_int,w.HWND,w.HANDLE,w.BOOL)
    create = bind(gdi,'CreateRoundRectRgn',w.HANDLE,*([c.c_int]*6))
    delete = bind(gdi,'DeleteObject',w.BOOL,w.HANDLE)
    getdpi = bind(user,'GetDpiForWindow',w.UINT,w.HWND) if hasattr(user,'GetDpiForWindow') else lambda _:96
    window.events.resized += shape
    window.events.restored += shape
    window.events.maximized += shape
    shape()

def bounds():
    box = w.RECT()
    if not rect(hwnd,c.byref(box)):
        raise c.WinError()
    return [box.left,box.top,box.right-box.left,box.bottom-box.top,getdpi(hwnd)/96]

def shape():
    global _last
    with _lock:
        if iconic(hwnd):
            return
        _,_,width,height,scale = bounds()
        state = (width,height,scale,bool(ismax(hwnd)))
        if _last == state:
            return
        diameter = round(30*scale)
        region = None if state[-1] else create(0,0,width+1,height+1,diameter,diameter)
        if setregion(hwnd,region,True):
            _last = state
        elif region:
            delete(region)

def resize(x,y,width,height):
    if ismax(hwnd) or iconic(hwnd):
        return
    scale = getdpi(hwnd)/96
    pos = bind(user,'SetWindowPos',w.BOOL,w.HWND,w.HWND,*([c.c_int]*4),w.UINT)
    pos(hwnd,None,int(x),int(y),max(round(920*scale),int(width)),max(round(540*scale),int(height)),0x14)

def verify():
    region=create(0,0,1,1,1,1)
    try:
        read=bind(user,'GetWindowRgn',c.c_int,w.HWND,w.HANDLE)
        inside=bind(gdi,'PtInRegion',w.BOOL,w.HANDLE,c.c_int,c.c_int)
        style=bind(user,'GetWindowLongW',w.LONG,w.HWND,c.c_int)
        return bool(read(hwnd,region) and not inside(region,0,0) and inside(region,45,45)
                    and not (style(hwnd,-16) & 0x00C00000))
    finally:
        delete(region)

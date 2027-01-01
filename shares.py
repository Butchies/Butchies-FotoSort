"""Freigaben eines Servers/NAS auflisten (Windows NetShareEnum)."""
import ctypes as c
import re
from ctypes import wintypes as w


def server_only(value):
    """Liefert den Servernamen, wenn nur \\\\SERVER ohne Freigabe angegeben ist."""
    match = re.fullmatch(r'[\\/]{2}([^\\/?.*"][^\\/]*)[\\/]?', value.strip().strip('"'))
    return match[1] if match else None


class _Share(c.Structure):
    _fields_ = [('name', w.LPWSTR), ('type', w.DWORD), ('remark', w.LPWSTR)]


def list_shares(server):
    api = c.WinDLL('netapi32')
    api.NetShareEnum.argtypes = [w.LPWSTR, w.DWORD, c.POINTER(c.c_void_p), w.DWORD,
                                 c.POINTER(w.DWORD), c.POINTER(w.DWORD), c.POINTER(w.DWORD)]
    api.NetShareEnum.restype = w.DWORD
    api.NetApiBufferFree.argtypes = [c.c_void_p]
    buffer, read, total, resume = c.c_void_p(), w.DWORD(), w.DWORD(), w.DWORD()
    status = api.NetShareEnum('\\\\' + server, 1, c.byref(buffer), 0xFFFFFFFF,
                              c.byref(read), c.byref(total), c.byref(resume))
    if status:
        raise c.WinError(status)
    try:
        items = c.cast(buffer, c.POINTER(_Share))
        # Typ 0 = Dateiordner; Drucker und versteckte Freigaben ($) weglassen.
        return sorted((items[i].name for i in range(read.value)
                       if items[i].type == 0 and not items[i].name.endswith('$')), key=str.lower)
    finally:
        api.NetApiBufferFree(buffer)

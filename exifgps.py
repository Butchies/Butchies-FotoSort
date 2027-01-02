"""GPS in eine JPG schreiben, ohne sonst etwas zu ändern.

Bild, Aufnahmedatum und alle vorhandenen Angaben bleiben Byte für Byte an ihrem Platz:
Die neuen Verzeichnisse werden nur hinten an den Exif-Block angehängt.
"""
import os
import struct
import tempfile
from pathlib import Path

GPS_TAG = 0x8825


def _find_exif(data):
    """(Start, Ende, Einfügestelle) des Exif-Blocks; Start ist None, wenn keiner da ist."""
    if data[:2] != b'\xff\xd8':
        raise ValueError('Keine JPG-Datei')
    pos, insert = 2, 2
    while pos+4 <= len(data) and data[pos] == 0xFF and data[pos+1] != 0xDA:
        end = pos+2+struct.unpack('>H', data[pos+2:pos+4])[0]
        if data[pos+1] == 0xE1 and data[pos+4:pos+10] == b'Exif\0\0':
            return pos, end, pos
        if data[pos+1] == 0xE0:
            insert = end
        pos = end
    return None, None, insert


def _read_ifd(tiff, order, offset):
    count = struct.unpack_from(order+'H', tiff, offset)[0]
    entries = {}
    for n in range(count):
        raw = bytes(tiff[offset+2+n*12:offset+14+n*12])
        entries[struct.unpack(order+'H', raw[:2])[0]] = raw
    following = struct.unpack_from(order+'I', tiff, offset+2+count*12)[0]
    return entries, following


def _write_ifd(order, entries, following):
    return (struct.pack(order+'H', len(entries)) + b''.join(entries[k] for k in sorted(entries))
            + struct.pack(order+'I', following))


def with_gps(data, lat, lon):
    start, end, insert = _find_exif(data)
    if start is None:
        tiff = bytearray(b'II*\0\x08\0\0\0\0\0\0\0\0\0')
    else:
        tiff = bytearray(data[start+10:end])
    order = {b'II': '<', b'MM': '>'}[bytes(tiff[:2])]
    ifd0, following = _read_ifd(tiff, order, struct.unpack_from(order+'I', tiff, 4)[0])
    gps = {}
    if GPS_TAG in ifd0:
        gps, _ = _read_ifd(tiff, order, struct.unpack(order+'I', ifd0[GPS_TAG][8:])[0])
        if 2 in gps or 4 in gps:
            raise ValueError('Die Datei hat bereits GPS-Daten')

    def append(blob):
        if len(tiff) % 2:
            tiff.append(0)
        offset = len(tiff)
        tiff.extend(blob)
        return offset

    def entry(tag, kind, count, value):
        return struct.pack(order+'HHI', tag, kind, count) + value.ljust(4, b'\0')

    def degrees(tag, value):
        seconds = round(abs(value)*3600*10000)
        d, rest = divmod(seconds, 36000000)
        m, s = divmod(rest, 600000)
        offset = append(struct.pack(order+'6I', d, 1, m, 1, s, 10000))
        return entry(tag, 5, 3, struct.pack(order+'I', offset))

    gps.setdefault(0, entry(0, 1, 4, b'\x02\x03\x00\x00'))
    gps[1] = entry(1, 2, 2, b'N' if lat >= 0 else b'S')
    gps[2] = degrees(2, lat)
    gps[3] = entry(3, 2, 2, b'E' if lon >= 0 else b'W')
    gps[4] = degrees(4, lon)
    where = append(_write_ifd(order, gps, 0))
    ifd0[GPS_TAG] = entry(GPS_TAG, 4, 1, struct.pack(order+'I', where))
    struct.pack_into(order+'I', tiff, 4, append(_write_ifd(order, ifd0, following)))
    body = b'Exif\0\0'+bytes(tiff)
    if len(body)+2 > 0xFFFF:
        raise ValueError('Kein Platz mehr im Exif-Block')
    segment = b'\xff\xe1'+struct.pack('>H', len(body)+2)+body
    return data[:insert] + segment + data[end if start is not None else insert:]


def write_gps(path, lat, lon):
    """Erst vollständig daneben schreiben, dann austauschen. Dateizeiten bleiben."""
    path = Path(path)
    before = path.stat()
    new = with_gps(path.read_bytes(), lat, lon)
    replace_checked(path,before,new)


def replace_checked(path,before,new):
    stream = tempfile.NamedTemporaryFile(dir=path.parent, prefix='.fotosort-', delete=False)
    temp = Path(stream.name)
    try:
        with stream:
            stream.write(new)
            stream.flush()
            os.fsync(stream.fileno())
        if temp.read_bytes() != new:
            raise OSError('Datei wurde nicht vollständig geschrieben')
        now = path.stat()
        if (now.st_size, now.st_mtime_ns, now.st_ino) != (before.st_size, before.st_mtime_ns, before.st_ino):
            raise OSError('Original wurde während des Schreibens geändert')
        if os.name == 'nt':
            import ctypes
            # ReplaceFileW behält auch das Erstelldatum
            if not ctypes.windll.kernel32.ReplaceFileW(str(path), str(temp), None, 2, None, None):
                os.replace(temp, path)
        else:
            os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)
    try:
        os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
    except OSError:
        pass  # manche NAS erlauben das nicht

"""Ort aus Gebäuden und Schildern über Google Cloud Vision (eigener API-Schlüssel)."""
import base64
import json
import os
import re
import urllib.error
import urllib.request

URL = 'https://vision.googleapis.com/v1/images:annotate'
MONTHLY = 1000   # so viele Bilder sind je Monat und Funktion kostenlos


def _protect(data, decrypt=False):
    """Schlüssel mit dem Windows-Konto verschlüsseln (DPAPI)."""
    if os.name != 'nt':
        return data
    import ctypes as c
    from ctypes import wintypes as w

    class Blob(c.Structure):
        _fields_ = [('size', w.DWORD), ('data', c.POINTER(c.c_char))]
    buffer = c.create_string_buffer(data, len(data))
    source = Blob(len(data), c.cast(buffer, c.POINTER(c.c_char)))
    result = Blob()
    call = c.windll.crypt32.CryptUnprotectData if decrypt else c.windll.crypt32.CryptProtectData
    if not call(c.byref(source), None, None, None, None, 0, c.byref(result)):
        raise OSError('Schlüssel nicht lesbar')
    try:
        return c.string_at(result.data, result.size)
    finally:
        c.windll.kernel32.LocalFree(result.data)


def seal(key):
    return base64.b64encode(_protect(key.encode())).decode()


def unseal(text):
    return _protect(base64.b64decode(text), True).decode()


def annotate(jpeg_base64, key, opener=urllib.request.urlopen):
    body = dict(requests=[dict(image=dict(content=jpeg_base64),
                               features=[dict(type='LANDMARK_DETECTION', maxResults=1),
                                         dict(type='TEXT_DETECTION')])])
    request = urllib.request.Request(URL, json.dumps(body).encode(),
                                     {'Content-Type': 'application/json', 'X-goog-api-key': key})
    try:
        with opener(request, timeout=30) as answer:
            result = json.load(answer)['responses'][0]
    except urllib.error.HTTPError as error:
        try:
            message = json.load(error)['error']['message']
        except (ValueError, KeyError):
            message = str(error)
        raise OSError(message)
    if 'error' in result:
        raise ValueError(result['error'].get('message', 'Fehler der Bilderkennung'))
    return result


def landmark(result):
    """(Name, Breite, Länge) eines sicher erkannten Bauwerks oder None."""
    for item in result.get('landmarkAnnotations', []):
        places = item.get('locations') or [{}]
        point = places[0].get('latLng', {})
        if item.get('score', 0) >= 0.5 and 'latitude' in point:
            return item.get('description', ''), point['latitude'], point.get('longitude', 0)


def sign_lines(result):
    """Textzeilen, die ein Ortsname auf einem Schild sein könnten."""
    texts = result.get('textAnnotations') or [{}]
    lines = [line.strip() for line in texts[0].get('description', '').splitlines()]
    return [line for line in lines if re.fullmatch(r"[A-ZÄÖÜ][A-Za-zÄÖÜäöüß .\-]{2,30}", line)][:3]

"""GPS → Ortsname über OpenStreetMap (Nominatim), höchstens eine Anfrage pro Sekunde."""
import json
import re
import urllib.parse
import urllib.request

URL = 'https://nominatim.openstreetmap.org/reverse?'
AGENT = 'ButchiesFotoSort (https://github.com/Butchies/Butchies-FotoSort)'


def coordinates(gps):
    """'(50.0, 55.0, 12.3) N (11.0, 35.0, 1.2) E' → (Breite, Länge) oder None."""
    found = re.findall(r'\(([^()]*)\)\s*([NSEW])', gps or '')
    if len(found) != 2:
        return None
    values = []
    for numbers, side in found:
        try:
            d, m, s = (float(x) for x in numbers.split(','))
        except ValueError:
            return None
        values.append((d + m/60 + s/3600) * (-1 if side in 'SW' else 1))
    lat, lon = values
    if not (abs(lat) <= 90 and abs(lon) <= 180) or (lat == 0 and lon == 0):
        return None
    return lat, lon


def place_name(answer):
    address = answer.get('address', {})
    for key in ('city', 'town', 'village', 'municipality', 'county', 'state', 'country'):
        if address.get(key):
            # Der Name wird als Ordnername benutzt
            return re.sub(r'[<>:"/\\|?*\x00-\x1f]', '-', address[key]).strip('. ')
    return ''


def lookup(lat, lon, opener=urllib.request.urlopen):
    query = urllib.parse.urlencode(dict(format='jsonv2', lat=f'{lat:.4f}', lon=f'{lon:.4f}',
                                        zoom=14, addressdetails=1))
    request = urllib.request.Request(URL+query, headers={'User-Agent': AGENT, 'Accept-Language': 'de'})
    with opener(request, timeout=15) as answer:
        return place_name(json.load(answer))


def find(name, opener=urllib.request.urlopen):
    """Ortsname → (Breite, Länge) der Ortsmitte oder None."""
    query = urllib.parse.urlencode(dict(format='jsonv2', q=name, limit=1))
    request = urllib.request.Request(URL.replace('reverse', 'search')+query,
                                     headers={'User-Agent': AGENT, 'Accept-Language': 'de'})
    with opener(request, timeout=15) as answer:
        found = json.load(answer)
    return (float(found[0]['lat']), float(found[0]['lon'])) if found else None


def settlement(text, opener=urllib.request.urlopen):
    """Gibt den Ort zurück, wenn der Text genau ein Ortsname ist."""
    query = urllib.parse.urlencode(dict(format='jsonv2', q=text, limit=1, featureType='settlement'))
    request = urllib.request.Request(URL.replace('reverse', 'search')+query,
                                     headers={'User-Agent': AGENT, 'Accept-Language': 'de'})
    with opener(request, timeout=15) as answer:
        found = json.load(answer)
    if found and found[0].get('name', '').casefold() == text.casefold():
        return re.sub(r'[<>:"/\\|?*\x00-\x1f]', '-', found[0]['name'])

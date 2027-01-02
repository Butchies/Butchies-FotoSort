"""Dateien ausgeblendeter Personen in einen eigenen Ordner verschieben.

Aufbau: <Grundordner>/<Name>/<ursprünglicher Unterordner>/<Datei>
Verschoben wird nur, nie überschrieben. Der alte Pfad bleibt im Katalog (item['stash']).
"""
import json
import os
import re
from pathlib import Path

import nasimport
from fotosort import TRASH, media_path


def labels(names, item):
    return {names.get(str(f[0]), '').strip().lower() for f in item.get('faces', [])} - {''}


def folder_name(name):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', name).strip().rstrip('. ') or 'Person'
    if re.fullmatch(r'(?i)(CON|PRN|AUX|NUL|COM\d|LPT\d)(\..*)?', name):
        name = '_' + name
    return name


def default_base(root):
    """Wie beim bisherigen „Auswahl ausblenden“: Alte Erinnerungen/Ausgeblendet/Personen."""
    root = root if root.name.casefold() == 'alte erinnerungen' else root/'Alte Erinnerungen'
    return root/'Ausgeblendet'/'Personen'


def relative(path, roots):
    for root in roots:
        if root and path.is_relative_to(root):
            return path.relative_to(root)
    return Path(path.parent.name)/path.name


def free(path, taken):
    out, number = path, 1
    while out in taken or os.path.lexists(out):
        number += 1
        out = path.with_name(f'{path.stem} ({number}){path.suffix}')
    return out


def plan(rows, names, private, base, roots, back=False):
    """[(id, Quelle, Ziel, Namen)]. rows: (id, Pfad, item)."""
    result, taken = [], set()
    for idx, path, item in rows:
        if item.get('deleted') or TRASH.casefold() in (p.casefold() for p in path.parts):
            continue
        hidden = sorted(labels(names, item) & private)
        if back:
            if not item.get('stash') or hidden or private & set(item.get('stashFor', [])):
                continue
            target, owners = Path(item['stash']), []
        else:
            if not hidden or item.get('stash') or path.is_relative_to(base) or nasimport.excluded(path):
                continue
            name = next(v.strip() for v in names.values() if v.strip().lower() == hidden[0])
            source = Path(item['sourceRoot']) if item.get('sourceRoot') else None
            target = base/folder_name(name)/relative(path, [source, *roots])
            owners = hidden
        target = free(target, taken)
        taken.add(target)
        result.append((idx, path, target, owners))
    return result


def move(source, target, stop):
    """Umbenennen; auf ein anderes Laufwerk: kopieren, Prüfsumme vergleichen, dann entfernen."""
    if nasimport.linked(source) or not source.is_file():
        raise OSError('Datei fehlt: ' + str(source))
    target.parent.mkdir(parents=True, exist_ok=True)
    if os.path.lexists(target):
        raise FileExistsError(str(target))
    try:
        source.rename(target)
        return target
    except OSError as exc:
        if getattr(exc, 'winerror', None) != 17 and exc.errno != 18:   # anderes Laufwerk
            raise
    stamp = nasimport.fingerprint(source)
    with source.open('rb') as stream:
        sha = nasimport.digest(stream, stop)
    copy = nasimport.publish(source, target, sha, stop)
    nasimport.finish(source, copy, stamp, sha, stop, lambda *_: None)
    if source.exists():
        raise OSError('Original nicht entfernt, Kopie liegt in ' + str(copy))
    return copy


SPAN = r'(?:\d{2}\.\d{2}\.\d{4}(?: bis \d{2}\.\d{2}\.\d{4})?|Ohne Datum)'


def place_of(folder, cities):
    """„Erfurt“, „Erfurt · 12.04.2024 bis 24.04.2024“ → Erfurt. cities: {klein: Name}."""
    name = re.sub(rf'^{SPAN} · | · {SPAN}$', '', folder).strip()
    return cities.get(name.casefold())


def day_folder(day):
    return day if re.fullmatch(r'\d{2}\.\d{2}\.\d{4}', day or '') else 'Ohne Datum'


def place_target(root, place, day, source):
    folder = root/folder_name(place)/day_folder(day)
    if source.parent.name.casefold() in ('raw', 'videos'):
        folder /= source.parent.name
    return media_path(folder, source)


def plan_places(rows, names, private, root, excluded=()):
    """Alle Dateien eines Ortes nach Ort/Datum. [(id, Quelle, Ziel)]"""
    cities = {}
    for _, _, item in rows:
        city = (item.get('city') or '').strip()
        if city and city.casefold() not in ('ohne ort', 'unbekannt'):
            cities.setdefault(city.casefold(), city)
    result, taken = [], set()
    for idx, path, item in rows:
        if (item.get('deleted') or item.get('stash') or not path.is_relative_to(root) or nasimport.excluded(path)
                or labels(names, item) & private or any(path.is_relative_to(x) for x in excluded)):
            continue
        parts = path.parent.relative_to(root).parts
        if parts and parts[-1].casefold() in ('raw', 'videos'):
            parts = parts[:-1]
        # nur die eigenen Ortsordner anfassen, keine Ereignis- oder selbst benannten Ordner
        if not 1 <= len(parts) <= 2 or any('hochzeit' in p.casefold() for p in parts):
            continue
        place = place_of(parts[0], cities)
        if not place or len(parts) == 2 and not re.fullmatch(SPAN, parts[1]):
            continue
        target = place_target(root, place, item.get('day'), path)
        if target == path:
            continue
        target = free(target, taken)
        taken.add(target)
        result.append((idx, path, target))
    return result

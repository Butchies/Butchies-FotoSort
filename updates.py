"""Automatic stable updates, pinned to the original public project."""
import hashlib
import json
import re
import tempfile
import urllib.request
from pathlib import Path

VERSION = '0.13.18'
PROJECT = 'Butchies/Butchies-FotoSort'
LATEST = f'https://api.github.com/repos/{PROJECT}/releases/latest'


def candidate(release):
    tag = release.get('tag_name','')
    if release.get('draft') or release.get('prerelease') or not re.fullmatch(r'v[0-9]+\.[0-9]+\.[0-9]+',tag):
        return
    if tuple(map(int,tag[1:].split('.'))) <= tuple(map(int,VERSION.split('.'))):
        return
    name = f'Butchies-FotoSort-Setup-{tag[1:]}-x64.exe'
    origin = f'https://github.com/{PROJECT}/releases/download/{tag}/{name}'
    for asset in release['assets']:
        if asset.get('browser_download_url') == origin and asset.get('name') == name:
            digest = asset.get('digest') or ''
            if re.fullmatch('sha256:[0-9a-f]{64}',digest) and 0 < asset['size'] < 900000000:
                return origin, digest[7:], asset['size']
    raise ValueError('Keine prüfbare Setup-Datei verfügbar')


def download(opener=urllib.request.urlopen):
    try:
        with opener(LATEST,timeout=12) as res:
            item = candidate(json.load(res))
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return
        raise
    if not item:
        return
    url,expected,size = item
    path = Path(tempfile.mkdtemp(prefix='ButchiesFotoSort-'))/url.split('/')[-1]
    h = hashlib.sha256()
    try:
        with opener(url,timeout=60) as res, path.open('xb') as f:
            while chunk := res.read(1024*512):
                if f.tell()+len(chunk)>size:
                    raise ValueError('Unerwartete Größe')
                h.update(chunk)
                f.write(chunk)
        if path.stat().st_size != size or h.hexdigest()!=expected:
            raise ValueError('Prüfsumme stimmt nicht')
        return path,expected
    except Exception:
        path.unlink(missing_ok=True)
        path.parent.rmdir()
        raise


def verified(path,expected):
    try:
        h=hashlib.sha256()
        with path.open('rb') as f:
            while chunk:=f.read(1024*512):
                h.update(chunk)
        return h.hexdigest()==expected
    except OSError:
        return False

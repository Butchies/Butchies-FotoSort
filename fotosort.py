"""Butchies FotoSort • Lokaler Analysekern"""
from pathlib import Path
from datetime import datetime
import shutil
import re
import cv2
from videomedia import VIDEOS
import numpy as np
from PIL import Image, ImageOps

NAME = "Butchies FotoSort"
RAW = set(".nef .cr2 .cr3 .arw .dng .raf .orf .rw2".split())
FORMATS = VIDEOS | RAW | set(".jpg .jpeg .webp .heic .png .tif .tiff".split())
MODELS = Path(__file__).resolve().parent / "models"


BLURRY = 35         # Schärfe (Laplace), darunter entsteht keine neue Person
TRASH = '_FotoSort_Papierkorb'


def rate(crop, face, width=0, height=0):
    """(Schärfe, Passbild-Güte): groß, scharf, gerade von vorn und gut belichtet gewinnt."""
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    sharp = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    x, y, w, h = (float(v) for v in face[:4])
    right, left, nose, mouth_r, mouth_l = (np.array(face[i:i+2], float) for i in (4, 6, 8, 10, 12))
    eyes, mouth = (right+left)/2, (mouth_r+mouth_l)/2
    distance = max(abs(left[0]-right[0]), 1.0)
    turn = abs(nose[0]-eyes[0]) / distance                 # zur Seite gedreht
    tilt = abs(left[1]-right[1]) / distance                # Kopf schief
    nod = abs((nose[1]-eyes[1]) / max(mouth[1]-eyes[1], 1.0) - 0.55)   # nach oben/unten
    size = min(w, h)
    quality = float(face[-1]) * min(size, 220.0) * min(sharp, 300.0)**0.5
    quality *= max(0.1, 1-2.5*turn) * max(0.3, 1-1.5*tilt) * max(0.3, 1-1.5*nod)
    quality *= min(1.0, size/90)**2                         # zu klein
    if width and (x < 0 or y < 0 or x+w > width or y+h > height):
        quality *= 0.3                                      # angeschnitten
    if not 60 <= float(gray.mean()) <= 205:
        quality *= 0.5                                      # zu dunkel oder überstrahlt
    return sharp, quality


def looks_like_statue(pixels, box):
    """Farbloses Gesicht (Stein, Marmor) in einem farbigen Foto. Bronze erkennt das nicht."""
    x, y, w, h = box
    face = pixels[max(0,y+h//5):max(0,y+h*4//5), max(0,x+w//5):max(0,x+w*4//5)]
    if not face.size:
        return False
    def saturation(part):
        return float(np.median(cv2.cvtColor(part, cv2.COLOR_BGR2HSV)[:,:,1]))
    return saturation(face) < 22 and saturation(pixels) > 45


class Faces:
    """Findet alle Gesichter eines Fotos. Das Einsortieren passiert danach in cluster.py."""
    def __init__(self):
        self.detector = cv2.FaceDetectorYN.create(str(MODELS/'d.onnx'), '', (320,320), 0.8)
        self.encoder = cv2.FaceRecognizerSF.create(str(MODELS/'r.onnx'), '')

    def scan(self, image):
        frame = cv2.cvtColor(np.asarray(image.convert('RGB')), cv2.COLOR_RGB2BGR)
        self.detector.setInputSize(image.size)
        _, faces = self.detector.detect(frame)
        for face in ([] if faces is None else faces):
            box, score = tuple(map(int,face[:4])), float(face[-1])
            if looks_like_statue(frame, box):
                continue
            crop = self.encoder.alignCrop(frame, face)
            vector = self.encoder.feature(crop).flatten().copy()
            vector /= max(np.linalg.norm(vector), 1e-9)
            sharp, quality = rate(crop, face, *image.size)
            right_x, left_x, nose_x = float(face[4]), float(face[6]), float(face[8])
            turn = abs(nose_x-(right_x+left_x)/2) / max(abs(left_x-right_x), 1.0)
            small = min(box[2], box[3])
            yield dict(box=box, vector=vector.astype('<f4'), score=score, quality=round(quality, 1),
                       # klar = direkt sichtbar, groß genug und scharf
                       good=score >= 0.9 and small >= 60 and sharp >= 60 and turn <= 0.35,
                       usable=score >= 0.8 and small >= 40 and sharp >= BLURRY)


def media_path(folder,src):
    if src.suffix.lower() in VIDEOS and folder.name.casefold()!='videos':
        folder/='Videos'
    elif src.suffix.lower() in RAW:
        folder/='RAW'
    return folder/src.name


def target(root, src, place, day):
    place = place.strip().rstrip('. ')
    if (not place or re.search(r'[<>:"/\\|?*\x00-\x1f]',place)
        or re.fullmatch(r'(?i)(CON|PRN|AUX|NUL|COM\d|LPT\d)(\..*)?',place)):
        raise ValueError('Ungültiger Ortsname')
    day = datetime.strptime(day,'%d.%m.%Y').strftime('%d.%m.%Y')
    folder = root/place/day
    dest = media_path(folder,src)
    if not dest.resolve().is_relative_to(root.resolve()):
        raise ValueError('Ziel außerhalb des Ordners')
    return dest


def copy_photo(src, dest):
    dest.parent.mkdir(parents=True,exist_ok=True)
    with dest.open('xb') as output:
        try:
            with src.open('rb') as original:
                shutil.copyfileobj(original,output)
            output.flush()
        except BaseException:
            output.close()
            dest.unlink()
            raise
    try:
        shutil.copystat(src,dest)
    except OSError:
        pass  # Viele NAS erlauben das Setzen von Zeit/Attributen nicht; die Kopie ist vollständig.

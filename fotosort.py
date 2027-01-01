"""Butchies FotoSort • Lokaler Analysekern"""
from pathlib import Path
from datetime import datetime
import shutil
import re
import cv2
import numpy as np
from PIL import Image, ImageOps

NAME = "Butchies FotoSort"
RAW = set(".nef .cr2 .cr3 .arw .dng .raf .orf .rw2".split())
FORMATS = RAW | set(".jpg .jpeg .heic .png .tif .tiff".split())
MODELS = Path(__file__).resolve().parent / "models"


class Faces:
    def __init__(self):
        self.detector = cv2.FaceDetectorYN.create(str(MODELS/'d.onnx'), '', (320,320), 0.8)
        self.encoder = cv2.FaceRecognizerSF.create(str(MODELS/'r.onnx'), '')
        self.groups = []

    def scan(self, image):
        frame = cv2.cvtColor(np.asarray(image.convert('RGB')), cv2.COLOR_RGB2BGR)
        self.detector.setInputSize(image.size)
        _, faces = self.detector.detect(frame)
        used = set()
        for face in ([] if faces is None else faces):
            crop = self.encoder.alignCrop(frame, face)
            vector = self.encoder.feature(crop).flatten().copy()
            vector /= max(np.linalg.norm(vector), 1e-9)
            score, group = max(((float(vector @ ref), i) for i,ref in enumerate(self.groups)
                                if i not in used), default=(-1, -1))
            if score < 0.48:
                group = len(self.groups)
                self.groups.append(vector)
            used.add(group)
            yield group, tuple(map(int,face[:4])), score


def target(root, src, place, day):
    place = place.strip().rstrip('. ')
    if (not place or re.search(r'[<>:"/\\|?*\x00-\x1f]',place)
        or re.fullmatch(r'(?i)(CON|PRN|AUX|NUL|COM\d|LPT\d)(\..*)?',place)):
        raise ValueError('Ungültiger Ortsname')
    day = datetime.strptime(day,'%d.%m.%Y').strftime('%d.%m.%Y')
    folder = root/place/day
    if src.suffix.lower() in RAW:
        folder /= 'RAW'
    dest = folder/src.name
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

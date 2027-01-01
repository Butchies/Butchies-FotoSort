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


MATCH = 0.38        # OpenCV empfiehlt 0.363 (Kosinus) für SFace
MIN_NEW = 40        # kleinere Gesichter legen keine neue Person an
SAMPLES = 20        # Ansichten, die pro Person gemerkt werden


def similarity(vector, samples):
    return max((float(vector @ ref) for ref in samples), default=-1.0)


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
    def __init__(self):
        self.detector = cv2.FaceDetectorYN.create(str(MODELS/'d.onnx'), '', (320,320), 0.8)
        self.encoder = cv2.FaceRecognizerSF.create(str(MODELS/'r.onnx'), '')
        self.groups = {}    # Nummer -> Liste gemerkter Ansichten
        self.ignored = []   # als "keine Person" markiert
        self.added = []     # neue Ansichten seit dem letzten Speichern
        self.next_id = 0

    def learn(self, group, vector):
        self.groups.setdefault(group, []).append(vector)
        self.next_id = max(self.next_id, group+1)

    def match(self, vector, score, box, used):
        """Gruppe für ein Gesicht, oder None wenn es keine Person ergeben soll."""
        best, group = max(((similarity(vector, refs), i) for i, refs in self.groups.items()
                           if i not in used), default=(-1.0, None))
        if similarity(vector, self.ignored) >= max(MATCH, best):
            return None
        small = min(box[2], box[3]) < MIN_NEW
        if best >= MATCH:
            # nur gute, deutlich abweichende Ansichten dazulernen
            learn = not small and MATCH+0.07 <= best < 0.75 and len(self.groups[group]) < SAMPLES
        elif small or score < 0.85:
            return None
        else:
            group, learn = self.next_id, True
        if learn:
            self.learn(group, vector)
            self.added.append((group, vector))
        return group

    def scan(self, image):
        frame = cv2.cvtColor(np.asarray(image.convert('RGB')), cv2.COLOR_RGB2BGR)
        self.detector.setInputSize(image.size)
        _, faces = self.detector.detect(frame)
        used = set()
        # Große, sichere Gesichter zuerst zuordnen
        for face in sorted([] if faces is None else faces, key=lambda f: -float(f[2]*f[3]*f[-1])):
            box, score = tuple(map(int,face[:4])), float(face[-1])
            if looks_like_statue(frame, box):
                continue
            crop = self.encoder.alignCrop(frame, face)
            vector = self.encoder.feature(crop).flatten().copy()
            vector /= max(np.linalg.norm(vector), 1e-9)
            group = self.match(vector, score, box, used)
            if group is None:
                continue
            used.add(group)
            yield group, box, score


def duplicate_groups(samples, names, together):
    """{alt: neu} für Personen, die zusammengehören.
    Gleicher Name wird immer vereint, verschiedene Namen nie, und zwei Gesichter
    aus demselben Foto nur, wenn du ihnen selbst denselben Namen gibst."""
    ids = set(samples) | set(names) | {g for pair in together for g in pair}
    members = {i: {i} for i in ids}
    label = {i: names[i].strip().casefold() for i in names if names[i].strip()}

    def join(a, b):
        a, b = sorted((a, b))
        members[a] |= members.pop(b)
        if b in label:
            label[a] = label.pop(b)

    first = {}
    for i in sorted(label):
        if first.setdefault(label[i], i) != i:
            join(first[label[i]], i)
    while True:
        best = None
        keys = sorted(members)
        for n, a in enumerate(keys):
            for b in keys[n+1:]:
                if a in label and b in label and label[a] != label[b]:
                    continue
                if any((x, y) in together or (y, x) in together for x in members[a] for y in members[b]):
                    continue
                left = [v for i in members[a] for v in samples.get(i, [])]
                score = max((similarity(v, left) for i in members[b] for v in samples.get(i, [])), default=-1.0) if left else -1.0
                if score >= MATCH+0.04 and (best is None or score > best[0]):
                    best = score, a, b
        if not best:
            break
        join(best[1], best[2])
    return {old: new for new, olds in members.items() for old in olds if old != new}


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

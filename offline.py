"""Ort ohne GPS bestimmen, komplett auf dem eigenen PC.

Gebäude: Vergleich mit den eigenen Fotos, deren Ort schon bekannt ist (SIFT-Merkmale).
Schilder: Texterkennung (RapidOCR) und Ortsverzeichnis (GeoNames).
Zeit: Aufnahme kurz vor oder nach einem Foto mit bekanntem Ort.
"""
import re
import unicodedata
from datetime import datetime

import cv2
import numpy as np
from PIL import Image

MIN_INLIERS = 25      # so viele Bildpunkte müssen geometrisch zusammenpassen
HOURS = 3


def features(image, faces=(), width=0):
    """SIFT-Merkmale ohne Gesichter, damit Personen keinen Ort vortäuschen."""
    gray = cv2.cvtColor(np.asarray(image.convert('RGB')), cv2.COLOR_RGB2GRAY)
    scale = min(1.0, 900/max(gray.shape))
    gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    mask = np.full(gray.shape, 255, np.uint8)
    factor = scale*image.width/width if width else scale
    for x, y, w, h in faces:
        cv2.rectangle(mask, (int((x-w/2)*factor), int((y-h/2)*factor)),
                      (int((x+w*1.5)*factor), int((y+h*3)*factor)), 0, -1)
    points, descriptors = cv2.SIFT_create(700).detectAndCompute(gray, mask)
    if descriptors is None or len(points) < MIN_INLIERS:
        return None
    return np.float32([p.pt for p in points]), descriptors


class Buildings:
    def __init__(self):
        self.points, self.values, self.descriptors = [], [], []
        self.matcher = None

    def add(self, value, found):
        if found:
            self.values.append(value)
            self.points.append(found[0])
            self.descriptors.append(found[1])

    def find(self, found):
        """Wert des Vergleichsfotos mit demselben Motiv oder None."""
        if not found or not self.values:
            return None
        if self.matcher is None:
            self.matcher = cv2.FlannBasedMatcher(dict(algorithm=1, trees=5), dict(checks=50))
            self.matcher.add(self.descriptors)
            self.matcher.train()
        votes = {}
        for pair in self.matcher.knnMatch(found[1], k=2):
            if len(pair) == 2 and pair[0].distance < 0.75*pair[1].distance:
                votes.setdefault(pair[0].imgIdx, []).append(pair[0])
        for index, matches in sorted(votes.items(), key=lambda v: -len(v[1]))[:3]:
            if len(matches) < MIN_INLIERS:
                break
            source = np.float32([found[0][m.queryIdx] for m in matches])
            target = np.float32([self.points[index][m.trainIdx] for m in matches])
            _, inliers = cv2.findHomography(source, target, cv2.RANSAC, 5.0)
            if inliers is not None and int(inliers.sum()) >= MIN_INLIERS:
                return self.values[index]
        return None


def plain(text):
    text = unicodedata.normalize('NFKD', text.casefold().replace('ß', 'ss'))
    return ' '.join(re.findall(r'[a-z]+', text))


class Signs:
    def __init__(self):
        import geonamescache
        from rapidocr import RapidOCR
        self.reader = RapidOCR()
        self.places = {}
        # Deutschland, Österreich, Schweiz zuerst, dann nach Einwohnern
        cities = geonamescache.GeonamesCache(min_city_population=1000).get_cities().values()
        for city in sorted(cities, key=lambda c: (c['countrycode'] in ('DE', 'AT', 'CH'), c['population'])):
            self.places[plain(city['name'])] = city

    def match(self, text):
        key = plain(text)
        if len(key) < 4 or any(c.isdigit() for c in text):
            return None
        city = self.places.get(key)
        if city:
            name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '-', city['name'])
            return name, [city['latitude'], city['longitude']]

    def find(self, image):
        result = self.reader(np.asarray(image.convert('RGB')))
        for text, score in zip(result.txts or (), result.scores or ()):
            if score >= 0.85 and (match := self.match(text)):
                return (*match, text)
        return None


def taken(path):
    """Aufnahmezeitpunkt mit Uhrzeit oder None."""
    try:
        with Image.open(path) as f:
            return datetime.strptime(f.getexif().get_ifd(34665)[36867][:19], '%Y:%m:%d %H:%M:%S')
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None


def nearest_in_time(when, references):
    """Wert des zeitlich nächsten Fotos innerhalb von HOURS Stunden oder None."""
    if when is None:
        return None
    best = min(((abs((when-t).total_seconds()), value) for t, value in references), default=None,
               key=lambda item: item[0])
    return best[1] if best and best[0] <= HOURS*3600 else None

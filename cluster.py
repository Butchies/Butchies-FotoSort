"""Alle Gesichter gemeinsam sortieren (erst scannen, dann einordnen).

Average-Linkage über die SFace-Merkmale: Zwei Gruppen werden vereint, wenn sich ihre
Gesichter im Mittel ähnlich genug sind. Gleiche Namen bleiben zusammen, verschiedene
Namen und zwei Gesichter aus demselben Foto nie (außer mit demselben Namen).
"""
import numpy as np

LINK = 0.34       # mittlere Ähnlichkeit, ab der zwei Gruppen eine Person sind
ATTACH = 0.42     # unscharfe/seitliche Gesichter nur bei deutlicher Ähnlichkeit zuordnen
IGNORE = 0.45     # Ähnlichkeit zu "keine Person"


def cluster(vectors, photos, labels):
    """Liste von Gruppen (je eine Liste von Positionen)."""
    members, owner, named, first = [], {}, {}, {}
    for i, label in enumerate(labels):
        if label and label in first:
            members[first[label]].append(i)
            continue
        if label:
            first[label] = len(members)
        members.append([i])
    count = len(members)
    if not count:
        return []
    sums = np.array([np.sum([vectors[i] for i in group], axis=0) for group in members], np.float32)
    size = np.array([len(group) for group in members], np.float32)
    seen = [{photos[i] for i in group} for group in members]
    for k, group in enumerate(members):
        if labels[group[0]]:
            named[k] = labels[group[0]]
        for photo in seen[k]:
            owner.setdefault(photo, set()).add(k)
    active = np.ones(count, bool)
    done, chain = [], []
    start = 0
    while True:
        if not chain:
            while start < count and not active[start]:
                start += 1
            if start == count:
                break
            chain = [start]
        a = chain[-1]
        similar = (sums @ sums[a]) / (size * size[a])
        similar[~active] = -np.inf
        similar[a] = -np.inf
        blocked = set().union(*(owner[p] for p in seen[a]))
        if a in named:
            blocked.update(k for k in named if named[k] != named[a])
        similar[list(blocked)] = -np.inf
        b = int(np.argmax(similar))
        if len(chain) > 1 and similar[chain[-2]] >= similar[b]:
            b = chain[-2]
        if similar[b] < LINK:
            # Für diese Gruppe gibt es keinen Partner mehr
            active[a] = False
            done.append(members[a])
            chain.pop()
        elif b in chain:
            members[b] += members[a]
            sums[b] += sums[a]
            size[b] += size[a]
            for photo in seen[a]:
                owner[photo].discard(a)
                owner[photo].add(b)
            seen[b] |= seen[a]
            if a in named:
                named[b] = named.pop(a)
            active[a] = False
            chain = [k for k in chain if k not in (a, b)]
        else:
            chain.append(b)
    return done


def group_faces(faces, ignored=(), min_photos=4):
    """Personen aus allen Gesichtern. faces: dict(photo, vector, good, usable, label).

    Nur klare Gesichter (good) bilden Personen, und nur wenn sie auf genug Fotos
    vorkommen oder einen Namen haben. Übrige Gesichter werden höchstens zugeordnet.
    """
    valid = [i for i, f in enumerate(faces)
             if f['label'] or not len(ignored) or max(float(f['vector'] @ v) for v in ignored) < IGNORE]
    seeds = [i for i in valid if faces[i]['good'] or faces[i]['label']]
    groups = [[seeds[i] for i in group] for group in cluster(
        [faces[i]['vector'] for i in seeds], [faces[i]['photo'] for i in seeds],
        [faces[i]['label'] for i in seeds])]
    persons = [g for g in groups
               if any(faces[i]['label'] for i in g) or len({faces[i]['photo'] for i in g}) >= min_photos]
    if not persons:
        return []
    centers = np.array([np.sum([faces[i]['vector'] for i in g], axis=0) for g in persons], np.float32)
    centers /= np.maximum(np.linalg.norm(centers, axis=1, keepdims=True), 1e-9)
    inside = {i for g in persons for i in g}
    taken = [{faces[i]['photo'] for i in g} for g in persons]
    for i in valid:
        if i in inside or not faces[i]['usable']:
            continue
        similar = centers @ faces[i]['vector']
        for k in np.argsort(-similar):
            if similar[k] < ATTACH:
                break
            if faces[i]['photo'] not in taken[k]:
                persons[k].append(i)
                taken[k].add(faces[i]['photo'])
                break
    return sorted(persons, key=len, reverse=True)

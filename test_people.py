import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch, Mock
import numpy as np
import desktop
from cluster import group_faces
from fotosort import looks_like_statue


def unit(*v):
    a = np.zeros(128, dtype='<f4')
    a[:len(v)] = v
    return a/np.linalg.norm(a)


class TestPeople(unittest.TestCase):
    def test_cluster(self):
        rng = np.random.default_rng(1)
        def person(center, photo, good=True, label=''):
            v = center+rng.normal(0, .05, 128).astype('<f4')
            return dict(photo=photo, vector=v/np.linalg.norm(v), good=good, usable=True, label=label)
        centers = [unit(*([0]*i), 1) for i in range(25)]
        faces = [person(c, f'{k}-{n}') for k, c in enumerate(centers[:20]) for n in range(8)]
        faces += [person(c, f'junk-{k}') for k, c in enumerate(centers[20:])]        # Einzeltreffer
        faces += [person(centers[0], 'seitlich', good=False)]
        groups = group_faces(faces, min_photos=4)
        self.assertEqual(len(groups), 20)
        self.assertEqual(sorted(map(len, groups))[-1], 9)
        self.assertEqual(len(group_faces(faces, ignored=[centers[1]], min_photos=4)), 19)

    def test_names_and_same_photo(self):
        def face(v, photo, label=''):
            return dict(photo=photo, vector=v, good=True, usable=True, label=label)
        twins = [face(unit(1), 1), face(unit(1, .1), 1)]
        self.assertEqual(len(group_faces(twins, min_photos=1)), 2)
        named = [face(unit(1), 1, 'anna'), face(unit(1, .1), 2, 'ben')]
        self.assertEqual(len(group_faces(named, min_photos=1)), 2)
        apart = [face(unit(1), 1, 'anna'), face(unit(0, 1), 2, 'anna')]
        self.assertEqual(len(group_faces(apart, min_photos=4)), 1)

    def test_statue(self):
        colorful = np.zeros((200, 200, 3), np.uint8)
        colorful[:] = (200, 80, 20)
        colorful[50:150, 50:150] = (160, 160, 160)
        self.assertTrue(looks_like_statue(colorful, (50, 50, 100, 100)))
        self.assertFalse(looks_like_statue(np.full((200, 200, 3), 160, np.uint8), (50, 50, 100, 100)))


class TestManage(unittest.TestCase):
    def test_trash_hide_rebuild(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            source = root/'Fotos'
            source.mkdir()
            Image.new('RGB', (480, 320)).save(source/'a.jpg')
            with patch.object(desktop, 'CONFIG', root/'preferences.json'), patch.object(desktop, 'window', Mock(), create=True):
                app = desktop.Studio()
                app.scan(str(source), '', True, True)
                self.assertEqual(app.rebuild()['names'], {})
                self.assertTrue(app.hide_person('Anna', '12')['error'])
                self.assertEqual(app.hide_person('Anna', 'geheim'), {})
                self.assertTrue(app.unhide_person('Anna')['error'])
                self.assertFalse(app.unlock('falsch'))
                self.assertTrue(app.unlock('geheim'))
                self.assertEqual(app.unhide_person('Anna'), {})
                self.assertEqual(app.trash([0])['removed'], [0])
                self.assertTrue((source/'_FotoSort_Papierkorb'/'a.jpg').is_file())
                self.assertIn('0 neu', app.scan(str(source), '', True, False))


class TestOwnFolder(unittest.TestCase):
    def test_copy_without_place_or_date(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            (root/'F').mkdir()
            (root/'Z').mkdir()
            Image.new('RGB', (64, 64)).save(root/'F'/'a.jpg')
            with patch.object(desktop, 'CONFIG', root/'p.json'), patch.object(desktop, 'window', Mock(), create=True):
                app = desktop.Studio()
                app.scan(str(root/'F'), str(root/'Z'), True, False)
                app._files = [(app._files[0][0], {0})]
                self.assertIn('1 kopiert', app.export([[0, '', '']], {'0': 'Anna'}, 1))
                self.assertTrue((root/'Z'/'Anna'/'Ohne Ort'/'Ohne Datum'/'a.jpg').is_file())
                self.assertEqual(app.set_own_folder('Anna', True), {})
                self.assertEqual(app.own_folders(), ['anna'])
                app.set_own_folder('Anna', False)
                self.assertEqual(app.own_folders(), [])

class TestAmbiguity(unittest.TestCase):
    def test_rivals(self):
        def face(photo, v, label='', good=True):
            return dict(photo=photo, vector=v, good=good, usable=True, label=label)
        known = [face(1, unit(1), 'anna'), face(2, unit(0, 1), 'ben')]
        for good in (True, False):
            groups = group_faces(known+[face(3, unit(1, 1), good=good)])
            self.assertEqual(sorted(groups), [[0], [1]])
        groups = group_faces(known+[face(3, unit(1, .6), good=False),
                                    face(3, unit(1, .1), good=False)])
        self.assertEqual(groups, [[0, 3], [1]])

class TestManual(unittest.TestCase):
    def test_mark_and_location(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve()
            source=root/'Fotos'
            source.mkdir()
            for n in ('a','b'):
                Image.new('RGB',(480,320)).save(source/(n+'.jpg'))
            with patch.object(desktop,'CONFIG',root/'preferences.json'),patch.object(desktop,'window',Mock(),create=True):
                app=desktop.Studio()
                app.scan(str(source),'',True,False)
                box=[.1,.2,.3,.4]
                first=app.manual_person(0,'Anna',box)
                gid=first['faces'][0][0]
                self.assertEqual(app.manual_person(1,'anna',box)['faces'][0][0],gid)
                self.assertIn('error',app.manual_person(0,'Anna',box))
                self.assertIn('error',app.manual_person(0,'Ben',[.9,.9,.4,.4]))
                app.annotate(first['names'],[[0,'Jena','03.07.2022']])
                self.assertEqual(app.assign_location([0,1],'Erfurt')['changed'],[1])
                self.assertEqual(app.assign_location([0,1],'Erfurt',True)['changed'],[0])
                with app._db() as db:
                    data=json.loads(db.execute('SELECT data FROM photos WHERE id=0').fetchone()[0])
                    self.assertEqual(data['day'],'03.07.2022')
                    data['analyzed']=True
                    db.execute('UPDATE photos SET data=? WHERE id=0',(json.dumps(data),))
                    self.assertEqual(app._regroup(db)['photos'][0]['faces'],first['faces'])
                app.restore_library()
                self.assertIn(gid,app._files[0][1])
                self.assertEqual(app.manual_person(0,'',None,gid)['faces'],[])
                self.assertIn(gid,app._files[1][1])

class TestEvent(unittest.TestCase):
    def test_archive(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve()
            source=root/'Fotos'
            dest=root/'Ausgabe'
            dest.mkdir()
            wedding=source/'Hochzeit'
            (wedding/'Feier').mkdir(parents=True)
            (wedding/'text.txt').write_text('ok')
            for path in (wedding/'a.jpg',wedding/'Feier'/'b.jpg',source/'z.jpg'):
                Image.new('RGB',(480,320)).save(path)
            win=Mock()
            with patch.object(desktop,'CONFIG',root/'preferences.json'),patch.object(desktop,'window',win,create=True):
                app=desktop.Studio()
                app.scan(str(source),str(dest),True,False)
                ids={p.name:i for i,(p,_) in enumerate(app._files)}
                a,b,z=[ids[n+'.jpg'] for n in 'abz']
                box=[.1,.2,.3,.4]
                app.manual_person(a,'Anna',box)
                app.manual_person(b,'Ben',box)
                app.manual_person(z,'Ben',box)
                rows=[[a,'Jena','01.01.2020'],[b,'Jena','02.01.2020']]
                for mode in (0,3):
                    self.assertEqual(app._events(rows,mode)[wedding/'Feier'/'b.jpg'],dest/'Jena'/'Hochzeit'/'Feier'/'b.jpg')
                self.assertIn('2 kopiert',app.export(rows,{},0))
                archive=source/'Alte Erinnerungen'/'Ausgeblendet'/'Orte'/'Ohne Ort'
                self.assertFalse(archive.exists())
                win.create_confirmation_dialog.return_value=False
                self.assertTrue(app.archive_folder(b,str(wedding))['cancelled'])
                self.assertTrue(wedding.exists())
                win.create_confirmation_dialog.return_value=True
                (archive/'Hochzeit').mkdir(parents=True)
                self.assertIn('error',app.archive_folder(b,str(wedding)))
                (archive/'Hochzeit').rmdir()
                with app._db() as db:
                    for idx in (a,b,z):
                        db.execute('INSERT INTO faces VALUES (?,?,?,?,?,?,?)',(idx,'[0,0,20,20]',bytes([idx]),1,1,1,'img'))
                    db.execute('INSERT INTO face_chosen VALUES (?,?)',(bytes([a]),'img'))
                r=app.archive_folder(b,str(wedding))
                self.assertEqual(set(r['removed']),{a,b})
                self.assertEqual(list(r['names'].values()),['Ben'])
                self.assertEqual((archive/'Hochzeit'/'text.txt').read_text(),'ok')
                self.assertTrue((archive/'Hochzeit'/'Feier'/'b.jpg').is_file())
                self.assertFalse(wedding.exists())
                with app._db() as db:
                    self.assertEqual(db.execute('SELECT photo,vector FROM faces').fetchall(),[(0,bytes([z]))])
                    self.assertFalse(db.execute('SELECT * FROM face_chosen').fetchall())
                app.restore_library()
                self.assertIn('0 neu',app.scan(str(source),str(dest),True,False))
                self.assertEqual(len(app._files),1)
                self.assertIn('ausgeschlossen',app.scan(str(archive/'Hochzeit'),'',True,False))

    def test_selected_only(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve()
            source=root/'Fotos'
            source.mkdir()
            for n in ('a','b','c'):
                Image.new('RGB',(480,320)).save(source/(n+'.jpg'))
            win=Mock()
            with patch.object(desktop,'CONFIG',root/'preferences.json'),patch.object(desktop,'window',win,create=True):
                app=desktop.Studio()
                app.scan(str(source),'',True,False)
                ids={p.name:i for i,(p,_) in enumerate(app._files)}
                a,b,c=[ids[n+'.jpg'] for n in 'abc']
                for i in [a,b]:
                    r=app.manual_person(i,'Anna',[.1,.2,.3,.4])
                gid=r['faces'][0][0]
                r=app.manual_person(b,'Ben',[.65,.2,.3,.4])
                app.annotate(r['names'],[[a,'Jena','03.07.2022'],[b,'Bonn','04.07.2022']])
                orig=(source/'a.jpg').read_bytes()
                archive=source/'Alte Erinnerungen'/'Ausgeblendet'
                win.create_confirmation_dialog.return_value=False
                self.assertTrue(app.archive_photos([a],gid)['cancelled'])
                self.assertFalse(archive.exists())
                win.create_confirmation_dialog.return_value=True
                out=archive/'Personen'/'Anna'/'Jena'/'03.07.2022'
                out.mkdir(parents=True)
                (out/'a.jpg').write_bytes(b'old')
                r=app.archive_photos([a],gid)
                self.assertEqual(r['removed'],[a])
                self.assertEqual((out/'a (2).jpg').read_bytes(),orig)
                self.assertEqual((out/'a.jpg').read_bytes(),b'old')
                self.assertTrue((source/'b.jpg').exists())
                self.assertIn('Anna',r['names'].values())
                self.assertIn('0 neu',app.scan(str(source),'',True,False))
                b=next(i for i,(p,_) in enumerate(app._files) if p.name=='b.jpg')
                r=app.archive_photos([b])
                self.assertTrue((archive/'Orte'/'Bonn'/'04.07.2022'/'b.jpg').exists())
                self.assertFalse(r['names'])
                self.assertEqual(len(app._files),1)

import tempfile,unittest,threading,json
from pathlib import Path
from unittest.mock import patch,Mock
from PIL import Image
import desktop,nasimport
from test_people import unit


class ImportTests(unittest.TestCase):
    def test_turn_files(self):
        import io,base64
        self.photo(self.src/'a.jpg')
        self.photo(self.src/'b.png','blue')
        self.start()
        self.app.manual_person(0,'Test',[.1,.2,.3,.4])
        result=self.app.rotate_photos({'0':1,'1':-1})
        self.assertEqual(len(result['changed']),2,result.get('message'))
        self.assertEqual(result['changed']['0']['w'],100)
        self.assertEqual(result['changed']['0']['faces'][0][3:5],[40,27])
        again=desktop.Studio()
        again.init()
        again.restore_library()
        for i in [0,1]:
            with Image.open(io.BytesIO(base64.b64decode(again.home_photo(i).split(',')[1]))) as im:
                self.assertEqual(desktop.ImageOps.exif_transpose(im).size,(100,90))
        self.assertEqual(again.rebuild()['photos'][0]['w'],100)

    def test_learn_from_mark_and_review(self):
        for i,c in enumerate(['red','blue','green']):self.photo(self.src/f'{i}.jpg',c)
        self.start()
        self.app.manual_person(0,'Anna',[.2,.2,.4,.4])
        def scan(im):
            if im.width==256:return
            yield dict(box=[18,20,36,40],vector=next(vectors),quality=5,good=True,usable=True)
        desktop.Faces.return_value.scan.side_effect=scan
        vectors=iter([unit(1),unit(.6,.8),unit(.1,0,.995)])
        first=self.app.rebuild()
        self.assertEqual(first['photos'][0]['faces'][0][-1],'manual')
        self.assertEqual(first['photos'][1]['faces'][0][0],0)
        self.assertEqual([x['index'] for x in first['review']],[2])
        self.assertEqual(first['photos'][2]['faces'],[])
        self.app.manual_person(2,'Ben',[.2,.2,.4,.4])
        vectors=iter([unit(1),unit(.6,.8),unit(.1,0,.995)])
        again=self.app.rebuild()
        self.assertEqual(again['review'],[])
        self.assertEqual(set(again['names'].values()),{'Anna','Ben'})
        desktop.Faces.return_value.scan.side_effect=None
        missed=self.app.rebuild()
        self.assertEqual(missed['names'],again['names'])
        self.assertEqual(missed['photos'][2]['faces'][0][-1],'manual')

    def test_second_pass_only(self):
        from learning import intensive
        def face(i,v,label=''):
            return dict(photo=i,usable=True,good=True,label=label,vector=v)
        faces=[face(0,unit(1),'Anna'),face(1,unit(.4,.9165)),face(2,unit(.59,0,.807403)),face(3,unit(.60,0,0,.8))]
        groups=[[0,1]]
        intensive(faces,groups,[],set())
        self.assertEqual(groups,[[0,1,3]])
        self.assertNotIn('review',faces[1])
        self.assertEqual(faces[2]['review'],59)
        self.assertNotIn('review',faces[3])

    def test_context_needs_face_and_day(self):
        from learning import assess
        ref=dict(photo=0,usable=True,vector=unit(1),manual=True,day='03.01.2026',look=[80]*6,label='a')
        def check(vector,day):
            candidate=dict(photo=1,usable=True,vector=vector,day=day,look=[80]*6,label='')
            assess([ref,candidate],[],set())
            return candidate
        self.assertEqual(check(unit(.57,.82),ref['day'])['label'],'a')
        self.assertIn('review',check(unit(.57,.82),'04.01.2026'))
        self.assertIn('review',check(unit(.2,.98),ref['day']))

    def test_batch_person_only_selected(self):
        for i,c in enumerate(["red","blue","green"]):self.photo(self.src/f"{i}.jpg",c)
        self.start()
        r=self.app.folder_person([2,0],None,"Testname")
        self.assertEqual(set(r["changes"]),{0,2})
        gid=r["changes"][2][0][0]
        self.assertEqual(r["names"][str(gid)],"Testname")
        self.assertNotIn(gid,self.app._files[1][1])
        self.assertEqual(self.app.folder_person([0,2],gid,"Testname")["changes"],{})

    def test_folder_tags(self):
        self.photo(self.src/"a.jpg")
        self.photo(self.src/"b.jpg","blue")
        self.start()
        self.app.annotate({"2":"Eva","4":"Anna"},[])
        self.app.manual_person(0,"Eva",[.1,.1,.4,.4],None,2)
        self.app.hide_person("Anna","4321")
        grant=self.app.authorize_assignment(0,"4321",[0,1])
        self.assertIn("error",self.app.folder_person([0],4,"Anna",grant))
        r=self.app.folder_person([0,1],4,"Anna",grant)
        self.assertEqual([f[0] for f in r["changes"][0]],[2,4])
        self.assertEqual(r["changes"][1][0][0],4)
        self.assertIn("error",self.app.folder_person([0,1],4,"Anna",grant))

    def test_muted_assignment_with_and_without_frame(self):
        self.photo(self.src/'a.jpg')
        self.photo(self.src/'b.jpg','blue')
        self.start()
        self.app.annotate({'2':'Eva','4':'Anna'},[])
        self.app.mute_person(4)
        tag=self.app.manual_person(0,'Anna',None,None,4)
        self.assertEqual(tag['faces'][0][:5],[4,0,0,0,0])
        box=[.1,.1,.4,.4]
        self.app.manual_person(1,'Eva',box,None,2)
        result=self.app.manual_person(1,'Anna',box,None,4,2)
        self.assertEqual([f[0] for f in result['faces']],[4])

    def test_private_assignment_scoped(self):
        self.photo(self.src/'a.jpg')
        self.photo(self.src/'b.jpg','blue')
        self.start()
        self.app.annotate({'2':'Privat','4':'Anna'},[])
        self.app.mute_person(4)
        self.app.hide_person('Privat','4321')
        box=[.1,.1,.3,.3]
        self.assertIn('error',self.app.manual_person(0,'Privat',box,None,2))
        self.assertFalse(self.app.authorize_assignment(0,'1234'))
        token=self.app.authorize_assignment(0,'4321')
        self.assertTrue(token)
        self.assertIn('error',self.app.manual_person(1,'Privat',box,None,2,None,token))
        self.assertEqual(self.app.manual_person(0,'Privat',box,None,2,None,token)['faces'][0][0],2)
        self.assertFalse(self.app.hidden()['unlocked'])
        self.assertIn('error',self.app.manual_person(1,'Anna',box))
        self.assertEqual(self.app.manual_person(1,'Anna',box,None,4)['faces'][0][0],4)
        self.assertEqual(self.app.hidden()['muted'],['anna'])
        self.assertEqual(self.app.hidden()['names'],['privat'])

    def test_drag_nested_target(self):
        old=self.photo(self.nas/'Erfurt'/'motiv.jpg')
        existing=self.photo(self.nas/'Jena'/'04.05.2024'/'motiv.jpg','blue')
        self.start()
        ids={p:i for i,(p,_) in enumerate(self.app._files)}
        src,dest=ids[old],ids[existing]
        desktop.window.create_confirmation_dialog.return_value=False
        self.assertTrue(self.app.organize_nas([src],'',dest)['cancelled'])
        self.assertTrue(old.exists())
        desktop.window.create_confirmation_dialog.return_value=True
        before=existing.read_bytes()
        new=old.read_bytes()
        result=self.app.organize_nas([src],'',dest)
        self.assertIn('changed',result,result)
        self.assertEqual(existing.read_bytes(),before)
        self.assertEqual((existing.parent/'motiv (2).jpg').read_bytes(),new)
        self.assertFalse(old.exists())
        self.assertEqual(self.app._files[src][0].parent,existing.parent)

    def test_update_waits_and_checks_download(self):
        import hashlib
        f=self.src/'test.bin'
        f.write_bytes(b'valid')
        self.app._pending=(f,hashlib.sha256(b'valid').hexdigest())
        with self.app._busy:
            self.assertFalse(self.app.install_pending())
        with self.app._locating:
            self.assertFalse(self.app.install_pending())
        desktop.window.destroy.assert_not_called()
        self.assertTrue(self.app.install_pending())
        desktop.window.destroy.assert_called_once()
        f.write_bytes(b'changed')
        self.assertFalse(self.app.install_pending())
        desktop.window.destroy.assert_called_once()

    def test_editor_copy_and_numbered_profile(self):
        for name in ('a.jpg','b.jpg'):
            self.photo(self.src/name,'blue' if name=='a.jpg' else 'red')
        self.start()
        p=self.app._files[0][0]
        before=p.read_bytes()
        values=[10,20,10,5,8,'Lebendig',50]
        auto=self.app.edit_image(0,values,False,True)
        self.assertIn('values',auto,auto.get('error'))
        r=self.app.edit_image(0,values,True)
        self.assertIn('path',r,r)
        with Image.open(r['path']) as im:
            self.assertEqual(im.size,(90,100))
        self.assertEqual(p.read_bytes(),before)
        self.app._files[0][1].add(7)
        r=self.app.manual_person(1,'Person 8',[.1,.1,.4,.4],None,7)
        self.assertEqual(r['faces'][0][0],7)
        self.assertEqual(r['names']['7'],'Person 8')

    def test_excluded_folder(self):
        keep=self.photo(self.src/'Privat'/'Kind'/'bild.jpg')
        self.app.exclusions(str(keep.parent.parent))
        self.start()
        self.assertTrue(keep.exists())
        self.assertEqual(self.app._files,[])
        app=desktop.Studio()
        app.init()
        self.assertTrue(app.import_nas()['idle'])
        app.exclusions(str(keep.parent.parent),True)
        (self.nas/'Ohne Ort').mkdir()
        app.exclusions(str(self.nas/'Ohne Ort'))
        app.import_nas()
        self.assertTrue(keep.exists())
        app.exclusions(str(self.nas/'Ohne Ort'),True)
        app.import_nas()
        self.assertFalse(keep.exists())
        self.assertEqual(app.exclusions(index=0)['indices'],[0])

    def test_physical_merge(self):
        a=self.photo(self.nas/'A'/'bild.jpg')
        b=self.photo(self.nas/'B'/'bild.jpg','blue')
        self.start()
        self.assertIn('error',self.app.organize_nas([0,1],'Ausgeblendet'))
        desktop.window.create_confirmation_dialog.return_value=False
        self.assertTrue(self.app.organize_nas([0,1],'Reise · 31.12.2025 bis 03.01.2026')['cancelled'])
        desktop.window.create_confirmation_dialog.return_value=True
        rename=Path.rename
        def fail(p,dst):
            if p.parent.name in ('A','B') and '(2)' in dst.name:
                raise OSError('Netzwerk')
            return rename(p,dst)
        with patch.object(Path,'rename',fail):
            self.assertIn('error',self.app.organize_nas([0,1],'Reise · 31.12.2025 bis 03.01.2026'))
        self.assertTrue(a.exists() and b.exists())
        original={a.read_bytes(),b.read_bytes()}
        r=self.app.organize_nas([0,1],'Reise · 31.12.2025 bis 03.01.2026')
        self.assertIn('changed',r,r)
        self.assertEqual(original,{p.read_bytes() for p in (self.nas/'Reise · 31.12.2025 bis 03.01.2026').glob('*.jpg')})
        again=desktop.Studio()
        again.init()
        again.restore_library()
        self.assertTrue(all(p.parent==self.nas/'Reise · 31.12.2025 bis 03.01.2026' for p,_ in again._files))

    def test_nas_order_and_future_import(self):
        self.photo(self.nas/'Jena'/'01.01.2027'/'a.jpg')
        self.photo(self.nas/'Ohne Ort'/'Ohne Datum'/'b.jpg','blue')
        wedding=self.photo(self.nas/'Jena'/'Hochzeit'/'c.jpg')
        self.start()
        self.app.annotate({},[[i,'Jena' if p.name!='b.jpg' else '','01.01.2027'] for i,(p,_) in enumerate(self.app._files)])
        r=self.app.organize_nas()
        self.assertIn('changed',r,r)
        self.assertTrue(wedding.exists())
        self.assertTrue((self.nas/'Jena'/'a.jpg').exists())
        self.assertTrue((self.nas/'Ohne Ort'/'01.01.2027'/'b.jpg').exists())
        self.photo(self.src/'neu.jpg','green')
        with self.app._db() as db:
            db.execute("INSERT INTO places VALUES ('50.93,11.58','Jena')")
        with patch.object(desktop,'metadata',return_value=('01.01.2027','gps')),patch.object(desktop.places,'coordinates',return_value=(50.93,11.58)):
            r=self.app.import_nas(str(self.src),str(self.nas),compact=True)
        self.assertTrue((self.nas/'Jena'/'neu.jpg').exists(),r)
    def test_profile_name_keeps_recognition_and_privacy(self):
        old=self.app.mute_person(0)['names']['0']
        with self.app._db() as db:
            db.execute('INSERT INTO muted_faces VALUES (?,?)',(old.lower(),b'example'))
            self.app._set_state(db,'own',[old.lower()])
        self.assertEqual(self.app.rename_profile(0,old,'Anna')['names']['0'],'Anna')
        other=desktop.Studio()
        self.assertEqual(other.hidden()['muted'],['anna'])
        with other._db() as db:
            self.assertEqual(db.execute('SELECT label,vector FROM muted_faces').fetchone(),('anna',b'example'))
            self.assertEqual(other._state(db,'own',[]),['anna'])
        self.assertIn('error',other.rename_profile(0,old,'Marie'))
        self.assertIn('error',other.rename_profile(0,'Anna',' '))
        other.hide_person('Anna','1234')
        self.assertIn('error',other.rename_profile(0,'Anna','Marie'))
        self.assertTrue(other.unlock('1234'))
        self.assertEqual(other.rename_profile(0,'Anna','Marie')['names']['0'],'Marie')
        self.assertEqual(other.hidden()['names'],['marie'])
        self.assertEqual(other.hidden()['muted'],['marie'])

    def test_idle_uses_catalog_and_hash_is_durable(self):
        import hashlib
        p=self.photo(self.src/'a.jpg')
        sha=hashlib.sha256(p.read_bytes()).hexdigest()
        self.start()
        out=self.app._files[0][0]
        app=desktop.Studio()
        app.init()
        with app._db() as db:
            self.assertEqual(db.execute('SELECT stamp,sha FROM hashes WHERE path=?',(str(out),)).fetchone(),(str(nasimport.fingerprint(out)),sha))
        with patch.object(nasimport,'run',side_effect=AssertionError()), patch.object(desktop,'checked_folder',wraps=desktop.checked_folder) as checked:
            self.assertTrue(app.import_nas()['idle'])
            self.assertEqual(checked.call_count,1)
            app.restore_library()
            self.assertEqual(len(app._files),1)
        source=self.photo(self.src/'b.jpg')
        with patch.object(nasimport,'digest',wraps=nasimport.digest) as hashes:
            self.assertIn('1 geprüft',app.check_nas())
            self.assertEqual(hashes.call_count,1)
        self.assertTrue(source.exists())
        with patch.object(nasimport,'digest',wraps=nasimport.digest) as hashes:
            self.assertIn('1 Dubletten',app.import_nas()['message'])
            self.assertEqual(hashes.call_count,3)

    def test_resume_catalog_after_transfer(self):
        p=self.photo(self.src/'resume.jpg')
        with patch.object(self.app,'_scan',side_effect=RuntimeError('Abbruch')):
            self.assertIn('Abbruch',self.app.import_nas(str(self.src),str(self.nas),locations=False)['error'])
        self.assertFalse(p.exists())
        app=desktop.Studio()
        app.init()
        self.assertIn('1 neu',app.import_nas()['message'])
        self.assertTrue(app.import_nas()['idle'])

    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base=Path(tmp.name).resolve()
        self.src=base/'Eingang'
        self.nas=base/'Alte Erinnerungen'
        self.src.mkdir()
        self.nas.mkdir()
        for p in (patch.object(desktop,'CONFIG',base/'preferences.json'),
                  patch.object(desktop,'window',Mock(),create=True),
                  patch.object(desktop,'Faces')):
            p.start()
            self.addCleanup(p.stop)
        desktop.Faces.return_value.scan.return_value=[]
        self.app=desktop.Studio()

    def photo(self,path,color='red'):
        path.parent.mkdir(parents=True,exist_ok=True)
        Image.new('RGB',(90,100),color).save(path)
        return path

    def start(self):
        r=self.app.import_nas(str(self.src),str(self.nas),locations=False)
        self.assertNotIn('error',r)
        return r['message']

    def test_move_restart_duplicate_archive(self):
        p=self.photo(self.src/'a.jpg')
        original=p.read_bytes()
        self.photo(self.nas/'Ausgeblendet'/'Personen'/'A'/'alt.jpg')
        self.assertIn('1 übertragen',self.start())
        self.assertFalse(p.exists())
        out=self.nas/'Ohne Ort'/'Ohne Datum'/'a.jpg'
        self.assertEqual(out.read_bytes(),original)
        app=desktop.Studio()
        self.assertEqual(app.init()['source'],str(self.nas))
        self.photo(self.src/'b.jpg')
        self.assertIn('1 Dubletten',app.import_nas()['message'])
        self.assertEqual(len(app._files),1)
        self.assertFalse((self.src/'b.jpg').exists())
        self.assertIn('0 neu',app.import_nas()['message'])
        self.assertEqual(desktop.Faces.return_value.scan.call_count,1)
        self.photo(self.src/'c.jpg')
        self.assertEqual(app.compare_google(str(self.src))['same'],1)
        (self.nas/'.butchies-fotosort-id').unlink()
        self.assertIn('error',app.import_nas())
        self.assertTrue((self.src/'c.jpg').exists())

    def test_collision_event_and_corruption(self):
        self.photo(self.src/'Hochzeit'/'Feier'/'a.jpg')
        old=self.photo(self.nas/'Ohne Ort'/'Hochzeit'/'Feier'/'a.jpg','blue')
        before=old.read_bytes()
        self.start()
        self.assertEqual(old.read_bytes(),before)
        self.assertTrue(old.with_name('a (2).jpg').exists())
        p=self.photo(self.src/'a.jpg','yellow')
        with patch.object(nasimport,'publish',return_value=old):
            self.assertIn('1 Fehler',self.start())
        self.assertTrue(p.exists())
        with self.assertRaises(ValueError):
            nasimport.check_roots(self.src,self.src)

    def test_cancel(self):
        p=self.photo(self.src/'a.jpg')
        q=self.photo(self.nas/'b.jpg')
        stop=threading.Event()
        with p.open('rb') as f:
            sha=nasimport.digest(f,stop)
        with self.assertRaises(InterruptedError):
            stop.set()
            nasimport.finish(p,q,nasimport.fingerprint(p),sha,stop,Mock())
        self.assertTrue(p.exists())

    def test_hidden_match(self):
        desktop.Faces.return_value.scan.return_value=[dict(box=[5,5,50,50],vector=unit(1),good=True,usable=True,quality=1.)]
        for i in range(4):
            self.photo(self.src/f'{i}.jpg',(50*i,40,50))
        self.start()
        gid=next(iter(self.app._files[0][1]))
        self.app.annotate({str(gid):'Anna'},[])
        self.app.mute_person(gid)
        self.photo(self.src/'another.jpg','green')
        app=desktop.Studio()
        self.assertIn('1 übertragen',app.import_nas()['message'])
        self.assertIn(gid,app._files[-1][1])
        self.assertEqual(app.hidden()['muted'],['anna'])
        app.mute_person(gid,False)
        self.assertFalse(app.hidden()['muted'])

    def test_sony_copy_only(self):
        self.app.scan(str(self.nas),'',True,False)
        p=self.photo(self.src/'DCIM'/'DSC00123.JPG')
        with patch.object(nasimport,'finish',side_effect=AssertionError('No deletion path')):
            result=self.app.camera_import(str(self.src))
            self.assertIn('1 übertragen',result['message'])
            self.assertTrue(p.exists())
            self.assertEqual(self.app._files[0][0].read_bytes(),p.read_bytes())
            self.assertIn('0 übertragen',self.app.camera_import(str(self.src))['message'])
            self.assertIn('error',self.app.camera_import(str(self.nas)))
            self.assertTrue(p.exists())

    def test_progress_and_stop_before_transfer(self):
        p=self.photo(self.src/'a.jpg')
        self.photo(self.nas/'old.jpg','blue')
        seen=[]
        original=self.app._report
        def meter(*args,**kwargs):
            original(*args,**kwargs)
            data=self.app.scan_progress()
            seen.append(data)
            if data['phase'].startswith('Übertragen') and data['file']:
                self.app.control('stop')
        with patch.object(self.app,'_report',meter):
            self.assertIn('Gestoppt',self.start())
        self.assertTrue(p.exists())
        self.assertTrue(any(x['total']==1 and x['file']=='old.jpg' for x in seen))
        self.assertTrue(any(x['total']==1 and x['file']=='a.jpg' for x in seen))
        self.assertEqual(self.app.init()['source'],str(self.nas))
        self.assertEqual(self.app.init()['nasImport']['source'],str(self.src))
        self.assertIn('1 übertragen',self.app.import_nas()['message'])

    def test_import_options_and_new_state(self):
        self.photo(self.src/'a.jpg')
        r=self.app.import_nas(str(self.src),str(self.nas),recognize=False,locations=False)
        self.assertIn('1 übertragen',r['message'])
        self.assertFalse(desktop.Faces.called)
        self.photo(self.src/'b.jpg','blue')
        app=desktop.Studio()
        self.assertIn('1 übertragen',app.import_nas()['message'])
        self.assertFalse(desktop.Faces.called)
        def rows():
            with app._db() as db:
                return [json.loads(d) for d, in db.execute('SELECT data FROM photos ORDER BY id')]
        before=rows()
        self.assertTrue(all(p['fresh'] for p in before))
        app.mark_seen([[0,before[0]['fresh']],[1,before[0]['fresh']]])
        after=rows()
        self.assertNotIn('fresh',after[0])
        self.assertIn('fresh',after[1])

    def test_location_on_import(self):
        self.photo(self.src/'a.jpg')
        with self.app._db() as db:
            db.execute("INSERT INTO places VALUES ('50.93,11.58','Jena')")
        with patch.object(desktop,'metadata',return_value=('01.01.2027','gps')),patch.object(desktop.places,'coordinates',return_value=(50.93,11.58)):
            r=self.app.import_nas(str(self.src),str(self.nas),locations=True)
        self.assertIn('1 übertragen',r['message'])
        self.assertTrue((self.nas/'Jena'/'01.01.2027'/'a.jpg').exists())

from fotosort import *
from tempfile import TemporaryDirectory
import unittest

class Tests(unittest.TestCase):
    def test_sort(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for ext,folder in [('JPG',''),('NEF','RAW')]:
                src = root/('Bild.'+ext)
                src.write_bytes(b'Foto')
                out = target(root,src,'Jena','14.06.2024')
                self.assertEqual(out,root/'Jena'/'14.06.2024'/folder/src.name)
                copy_photo(src,out)
                self.assertEqual(src.read_bytes(),out.read_bytes())
                self.assertRaises(FileExistsError,copy_photo,src,out)
            self.assertRaises(ValueError,target,root,src,'../Ort','14.06.2024')
    def test_models(self):
        engine = Faces()
        self.assertEqual(list(engine.scan(Image.new('RGB',(320,320)))),[])


class NetworkTests(unittest.TestCase):
    def test_copy_without_timestamps(self):
        from unittest.mock import patch
        with TemporaryDirectory() as tmp:
            src = Path(tmp)/'a.jpg'
            src.write_bytes(b'Foto')
            with patch('shutil.copystat', side_effect=PermissionError):
                copy_photo(src, Path(tmp)/'b'/'a.jpg')
            self.assertEqual((Path(tmp)/'b'/'a.jpg').read_bytes(), b'Foto')

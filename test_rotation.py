import io,unittest,base64
from PIL import Image,ImageOps
from rotation import jpeg,sky_hint,turned
from exifgps import with_gps

class TurnTests(unittest.TestCase):
    def test_lossless(self):
        im=Image.new('RGB',(90,140),'green')
        im.paste('deepskyblue',(0,0,30,140))
        self.assertEqual(sky_hint(im),1)
        self.assertEqual(sky_hint(turned(im,2)),-1)
        self.assertEqual(sky_hint(Image.new('RGB',im.size,'blue')),0)
        for tag in range(1,9):
            b=io.BytesIO()
            exif=Image.Exif()
            exif[274]=tag
            exif[36867]='2026:09:10 12:00:00'
            im.save(b,'JPEG',exif=exif)
            source=with_gps(b.getvalue(),50.92,11.58)
            with Image.open(io.BytesIO(source)) as src:
                for step in (1,-1):
                    data=jpeg(source,step)
                    with Image.open(io.BytesIO(data)) as dst:
                        self.assertEqual(dst.getexif()[36867],exif[36867])
                        self.assertEqual(dst.getexif().get_ifd(34853),src.getexif().get_ifd(34853))
                        self.assertEqual(dst.tobytes(),src.tobytes())
                        self.assertEqual(ImageOps.exif_transpose(dst).tobytes(),turned(ImageOps.exif_transpose(src),step).tobytes())
                    self.assertEqual(jpeg(data,-step),source)

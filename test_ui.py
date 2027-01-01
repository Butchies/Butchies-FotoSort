import os
os.environ['QT_QPA_PLATFORM']='offscreen'
from desktop import *
from tempfile import TemporaryDirectory
import unittest

class DesktopTest(unittest.TestCase):
    def test_preview(self):
        app=QApplication.instance() or QApplication([])
        win=Window()
        with TemporaryDirectory() as tmp:
            src=Path(tmp)/'test.jpg'
            Image.new('RGB',(320,240)).save(src)
            win.worker.root=Path(tmp)
            win.worker.run()
            self.assertEqual(win.strip.count(),1)
            self.assertFalse(win.view.pixmap().isNull())
            win.city.setText('Jena')
            win.date.setText('14.06.2024')
            win.apply()
            self.assertEqual(win.items[0][4],'Jena')
        win.close()

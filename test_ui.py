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
            win.strip.clear()
            win.demo=False
            win.worker.root=Path(tmp)
            win.worker.run()
            self.assertEqual(win.strip.count(),1)
            self.assertFalse(win.view.pixmap().isNull())
            win.city.setText('Jena')
            win.date.setText('14.06.2024')
            win.apply()
            self.assertEqual(win.items[0][4],'Jena')
        win.close()

    def test_studio(self):
        app=QApplication.instance() or QApplication([])
        win=Window()
        win.show()
        self.assertTrue(win.windowFlags() & Qt.FramelessWindowHint)
        self.assertEqual(win.strip.count(),9)
        self.assertFalse(win.sample.isNull())
        for size in [(950,555),(1440,900)]:
            win.resize(*size)
            app.processEvents()
            win.grab()
            self.assertEqual(len(win.view.hits),2)
            self.assertTrue(win.view.rect().contains(win.bar.geometry()), (win.view.rect(),win.bar.geometry()))
        win.step(1)
        self.assertFalse(win.view.pixmap().isNull())
        win.close()

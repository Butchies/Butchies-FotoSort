from fotosort import *
from PySide6.QtWidgets import *
from PySide6.QtCore import Qt, QThread, Signal, QSize
from PySide6.QtGui import QPixmap, QImage, QIcon
import pillow_heif
import rawpy
import sys
import hashlib
pillow_heif.register_heif_opener()


def preview(p):
    if p.suffix.lower() in RAW:
        with rawpy.imread(str(p)) as raw:
            im = Image.fromarray(raw.postprocess(half_size=True))
    else:
        with Image.open(p) as original:
            im = ImageOps.exif_transpose(original).convert('RGB')
    im.thumbnail((1280,900))
    return im


def pix(im):
    return QPixmap.fromImage(QImage(im.tobytes(),*im.size,im.width*3,QImage.Format_RGB888).copy())


class Scan(QThread):
    photo = Signal(object)
    status = Signal(str)

    def run(self):
        try:
            ai = Faces()
            for p in self.root.rglob('*'):
                if self.isInterruptionRequested():
                    break
                if p.suffix.lower() not in FORMATS or not p.is_file():
                    continue
                try:
                    im = preview(p)
                    day = ''
                    gps = ''
                    try:
                        with Image.open(p) as f:
                            ex = f.getexif()
                            coords = ex.get_ifd(34853)
                            if coords:
                                gps = str(coords.get(2,''))+' '+str(coords.get(1,''))+' / '+str(coords.get(4,''))+' '+str(coords.get(3,''))
                            day = datetime.strptime(ex.get_ifd(34665)[36867][:10],'%Y:%m:%d').strftime('%d.%m.%Y')
                    except Exception:
                        pass
                    faces = list(ai.scan(im))
                    im.thumbnail((128,80))
                    self.photo.emit((p,day,gps,faces,im))
                except Exception as e:
                    self.status.emit(f'{p.name}: {e}')
        except Exception as e:
            self.status.emit(str(e))


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(NAME)
        self.resize(1150,770)
        self.setStyleSheet("""
        QWidget{background:#151516;color:white;font:14px 'Segoe UI'}
        QPushButton,QLineEdit,QComboBox{background:#242426;border:1px solid #525255;border-radius:7px;padding:9px}
        QPushButton:hover,QLineEdit:focus{border-color:#ffba29}
        QPushButton#gold,QListWidget::item:selected{background:#ffbc31;color:black;font-weight:bold}
        QListWidget{border:0} QListWidget::item{padding:4px;border-radius:5px}
        """)
        v=QVBoxLayout(self)
        def row():
            h=QHBoxLayout()
            v.addLayout(h)
            return h
        def button(h,title,fn,gold=False):
            b=QPushButton(title)
            if gold:
                b.setObjectName('gold')
            b.clicked.connect(fn)
            h.addWidget(b)
            return b
        top=row()
        heading=QLabel('◉  '+NAME)
        heading.setStyleSheet('font-size:23px;font-weight:bold;color:#ffbe34')
        top.addWidget(heading)
        top.addStretch()
        self.status=QLabel('Bereit')
        top.addWidget(self.status)
        self.start=button(top,'Ordner scannen',self.scan,True)
        button(top,'Stopp',lambda:self.worker.requestInterruption() if self.worker.isRunning() else None)
        self.view=QLabel('Fotoordner oder NAS auswählen')
        self.view.setAlignment(Qt.AlignCenter)
        self.view.setMinimumSize(320,200)
        self.view.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored)
        v.addWidget(self.view,1)
        self.info=QLabel()
        v.addWidget(self.info)
        line=row()
        self.people=QComboBox()
        line.addWidget(self.people)
        self.person=QLineEdit()
        self.person.setPlaceholderText('Name eingeben')
        line.addWidget(self.person)
        button(line,'Gruppe benennen',self.rename)
        self.city=QLineEdit()
        self.city.setPlaceholderText('Ort bestätigen')
        self.date=QLineEdit()
        self.date.setPlaceholderText('TT.MM.JJJJ')
        line.addWidget(self.city)
        line.addWidget(self.date)
        button(line,'Übernehmen',self.apply)
        self.strip=QListWidget()
        self.strip.setFlow(QListView.LeftToRight)
        self.strip.setIconSize(QSize(128,80))
        self.strip.setFixedHeight(120)
        self.strip.setSelectionMode(QAbstractItemView.ExtendedSelection)
        v.addWidget(self.strip)
        bottom=row()
        self.mode=QComboBox()
        self.mode.addItems(['Ort / Datum','Person / Ort / Datum','Person'])
        bottom.addWidget(self.mode)
        self.path=QLabel('Kein Ziel gewählt')
        bottom.addWidget(self.path,1)
        button(bottom,'Zielordner',self.choose)
        button(bottom,'Auswahl kopieren',self.export,True)
        self.items=[]
        self.names={}
        self.worker=Scan()
        self.worker.photo.connect(self.add)
        self.errors=[]
        self.worker.status.connect(self.errors.append)
        self.worker.finished.connect(self.done)
        self.strip.currentRowChanged.connect(self.show_photo)
        self.people.currentIndexChanged.connect(self.select_person)
        self.dest=None

    def closeEvent(self,event):
        if self.worker.isRunning():
            self.worker.requestInterruption()
            event.ignore()

    def done(self):
        self.start.setEnabled(True)
        self.status.setText(f'{len(self.items)} Fotos · {len(self.errors)} Fehler')
        if self.errors:
            QMessageBox.warning(self,NAME,'\n'.join(self.errors[:5]))

    def scan(self):
        folder=QFileDialog.getExistingDirectory(self,'Fotoordner')
        if not folder:
            return
        self.strip.clear()
        self.items.clear()
        self.names.clear()
        self.errors.clear()
        self.view.setText('Scan läuft …')
        self.worker.root=Path(folder).resolve()
        self.start.setEnabled(False)
        self.worker.start()

    def add(self,data):
        p,day,gps,faces,im=data
        self.items.append([p,day,gps,faces,''])
        item=QListWidgetItem(QIcon(pix(im)),'')
        item.setToolTip(p.name)
        self.strip.addItem(item)
        self.status.setText(f'Scan · {len(self.items)} Fotos')
        if len(self.items)==1:
            self.strip.setCurrentRow(0)

    def show_photo(self,i):
        if i<0:
            return
        p,day,gps,faces,city=self.items[i]
        self.date.setText(day)
        self.city.setText(city)
        self.info.setText(f'{p.name}   •   Ordner: {p.parent.name}   •   GPS: {gps or "–"}')
        self.people.clear()
        try:
            im=preview(p)
            from PIL import ImageDraw
            draw=ImageDraw.Draw(im)
            for g,(x,y,w,h),_ in faces:
                label=self.names.get(g,f'Person {g+1}')
                self.people.addItem(label,g)
                draw.rectangle((x,y,x+w,y+h),outline='#ffba28',width=3)
                draw.text((x+3,y+3),label,fill='#ffba28',stroke_width=2,stroke_fill='black',font_size=18)
            self.view.setPixmap(pix(im).scaled(self.view.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))
        except Exception as e:
            self.view.setText(str(e))

    def select_person(self):
        self.person.setText(self.names.get(self.people.currentData(),''))

    def rename(self):
        g=self.people.currentData()
        if g is not None and self.person.text().strip():
            self.names[g]=self.person.text().strip()
            self.show_photo(self.strip.currentRow())

    def apply(self):
        for i in self.strip.selectedIndexes():
            record=self.items[i.row()]
            record[4]=self.city.text().strip()
            if self.date.text():
                record[1]=self.date.text().strip()
        self.status.setText('Auswahl aktualisiert')

    def choose(self):
        d=QFileDialog.getExistingDirectory(self,'Zielordner')
        if d:
            self.dest=Path(d).resolve()
            self.path.setText(d)

    def export(self):
        try:
            if not self.dest or not self.strip.selectedIndexes():
                raise ValueError('Fotos und Zielordner auswählen')
            if self.dest.is_relative_to(self.worker.root):
                raise ValueError('Ziel außerhalb der Quelle wählen')
            plan=set()
            mode=self.mode.currentIndex()
            for i in self.strip.selectedIndexes():
                p,day,_,faces,city=self.items[i.row()]
                folders=[self.dest]
                if mode:
                    folders=[]
                    for g,_,_ in faces:
                        name=self.names.get(g)
                        if name:
                            folders.append(target(self.dest,p,name,'01.01.2000').parents[2 if p.suffix.lower() in RAW else 1])
                    if not folders:
                        raise ValueError('Zuerst Person benennen: '+p.name)
                for folder in folders:
                    if mode==2:
                        out=(folder/'RAW' if p.suffix.lower() in RAW else folder)/p.name
                    else:
                        out=target(folder,p,city,day)
                    if not out.resolve().is_relative_to(self.dest):
                        raise ValueError('Ungültiger Zielordner')
                    plan.add((p,out))
            if QMessageBox.question(self,NAME,f'{len(plan)} Kopien erstellen? Originale bleiben erhalten.\n'+
                                    '\n'.join(str(b) for a,b in sorted(plan)[:4]))!=QMessageBox.Yes:
                return
            count=0
            for src,out in sorted(plan):
                try:
                    copy_photo(src,out)
                    count+=1
                except FileExistsError:
                    continue
            self.status.setText(f'{count} kopiert · {len(plan)-count} vorhanden')
        except Exception as e:
            QMessageBox.warning(self,NAME,str(e))


if __name__=='__main__':
    app=QApplication(sys.argv)
    win=Window()
    win.show()
    sys.exit(app.exec())

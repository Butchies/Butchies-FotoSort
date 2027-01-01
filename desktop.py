from fotosort import *
from PySide6.QtWidgets import *
from PySide6.QtCore import Qt, QThread, Signal, QSize
from PySide6.QtGui import QPixmap, QImage, QIcon
import pillow_heif
import rawpy
import sys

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


from PySide6.QtCore import QRectF, QPointF, QSettings
from PySide6.QtGui import QPainter, QColor, QPen, QPainterPath, QFont, QShortcut, QKeySequence
from PySide6.QtSvg import QSvgRenderer

ASSETS=Path(__file__).resolve().parent/'assets'
GOLD='#ffbb30'
GLYPHS={
    'folder':'M2 19V5h7l3 3h9v3M2 19l3-8h17l-3 8Z',
    'photo':'M2 4h20v16H2Z M2 17l6-6 4 4 3-3 7 6 M16 8a1 1 0 1 1 0 .1',
    'check':'M4 13l5 5L20 6',
    'ok':'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M7 12l3 3 7-7',
    'edit':'M3 21l5-1L21 7l-4-4L4 16Z M14 6l4 4',
    'refresh':'M21 4v6h-6 M3 20v-6h6 M21 10A9 9 0 0 0 4 8 M3 14a9 9 0 0 0 17 2',
    'copy':'M8 7h12v15H8Z M5 17H3V2h12v2',
    'person':'M2 21v-2a7 5 0 0 1 14 0v2 M13 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M16 4q6 4 0 7 M18 14q4 1 4 6',
    'left':'M15 4l-8 8 8 8','right':'M9 4l8 8-8 8',
    'minus':'M5 12h14','max':'M5 5h14v14H5Z','close':'M5 5l14 14M19 5L5 19',
    'settings':'M3 6h5m5 0h8M3 12h11m5 0h2M3 18h3m5 0h10 M12 6a2 2 0 1 1-4 0 2 2 0 1 1 4 0 M18 12a2 2 0 1 1-4 0 2 2 0 1 1 4 0 M10 18a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
}
def icon(key,color=GOLD):
    pm=QPixmap(64,64)
    pm.fill(Qt.transparent)
    paint=QPainter(pm)
    if key=='logo':
        paint.setRenderHint(QPainter.Antialiasing)
        paint.translate(32,32)
        paint.setPen(QPen(QColor('#171719'),1.8))
        paint.setBrush(QColor(GOLD))
        from PySide6.QtGui import QPolygonF
        for _ in range(8):
            paint.drawPolygon(QPolygonF([QPointF(-22,-22),QPointF(0,-31),QPointF(12,-12),QPointF(-5,-12)]))
            paint.rotate(45)
    else:
        svg=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{GLYPHS[key]}" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" fill="none"/></svg>'
        QSvgRenderer(svg.encode()).render(paint)
    paint.end()
    return QIcon(pm)


def button(layout,title,fn,key='',kind='',tip=''):
    b=QPushButton(title)
    b.setObjectName(kind)
    b.setCursor(Qt.PointingHandCursor)
    if key:
        b.setIcon(icon(key,'#141414' if kind=='gold' else '#efefef' if kind=='plain' else GOLD))
        b.setIconSize(QSize(19,19))
    b.clicked.connect(fn)
    b.setToolTip(tip or title)
    b.setAccessibleName(tip or title)
    layout.addWidget(b)
    return b


class Header(QFrame):
    def mousePressEvent(self,event):
        if event.button()==Qt.LeftButton:
            self.window().windowHandle().startSystemMove()
    def mouseDoubleClickEvent(self,event):
        self.window().maximize()


class Canvas(QLabel):
    def __init__(self):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored)
        self.faces=[]
        self.hits=[]
        self.demo=True

    def display(self,pm,faces,demo=False):
        self.faces=faces
        self.demo=demo
        self.setPixmap(pm)
        self.update()

    def paintEvent(self,event):
        pm=self.pixmap()
        if pm.isNull():
            return super().paintEvent(event)
        p=QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setRenderHint(QPainter.Antialiasing)
        path=QPainterPath()
        path.addRoundedRect(QRectF(self.rect()),7,7)
        p.setClipPath(path)
        # Fill the opening illustration. Always preserve the full user photo.
        scale=(max if self.demo else min)(self.width()/pm.width(),self.height()/pm.height())
        w,h=pm.width()*scale,pm.height()*scale
        x,y=(self.width()-w)/2,(self.height()-h)/2
        p.drawPixmap(QRectF(x,y,w,h),pm,QRectF(pm.rect()))
        self.hits=[]
        font=QFont('Segoe UI')
        font.setPixelSize(max(13,min(18,self.width()//85)))
        font.setBold(True)
        p.setFont(font)
        for group,(a,b,c,d),label in self.faces:
            rect=QRectF(x+a*scale,y+b*scale,c*scale,d*scale)
            p.setPen(QPen(QColor(GOLD),3))
            p.drawRect(rect)
            tw=p.fontMetrics().horizontalAdvance(label)+16
            tag=QRectF(max(0,min(self.width()-tw,rect.left()-1)),min(self.height()-28,rect.bottom()),tw,27)
            p.fillRect(tag,QColor(GOLD))
            p.setPen(QColor('#111111'))
            p.drawText(tag,Qt.AlignCenter,label)
            self.hits.append((rect.united(tag),group))
        p.end()

    def mousePressEvent(self,event):
        for rect,g in self.hits:
            if rect.contains(event.position()):
                self.window().editor(g)
                return

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'bar'):
            self.place_bar()

    def place_bar(self):
        layout=self.bar.layout()
        layout.invalidate()
        layout.activate()
        compact=self.width()<1070
        self.window().question.setVisible(not compact)
        layout.setSpacing(6 if compact else 14)
        layout.activate()
        size=layout.sizeHint()
        width=min(size.width(),max(1,self.width()-8))
        height=min(size.height(),max(1,self.height()-4))
        self.bar.setGeometry(max(0,(self.width()-width)//2),max(0,self.height()-height-20),width,height)


class Thumb(QStyledItemDelegate):
    def sizeHint(self,option,index):
        return QSize(max(98,self.parent().viewport().width()//9),self.parent().height()-4)
    def paint(self,p,option,index):
        r=QRectF(option.rect.adjusted(6,5,-6,-5))
        pm=index.data(Qt.DecorationRole).pixmap(208,140)
        if pm.isNull():
            return
        p.save()
        p.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
        path=QPainterPath()
        path.addRoundedRect(r,5,5)
        p.setClipPath(path)
        scale=max(r.width()/pm.width(),r.height()/pm.height())
        a,b=r.width()/scale,r.height()/scale
        p.drawPixmap(r,pm,QRectF((pm.width()-a)/2,(pm.height()-b)/2,a,b))
        p.setClipping(False)
        if option.state & QStyle.State_Selected:
            p.setPen(QPen(QColor(GOLD),4))
            p.drawRoundedRect(r.adjusted(1,1,-1,-1),5,5)
        p.restore()

STYLE="""
QWidget {color:#f5f5f6; font: 14px "Segoe UI"; background:transparent}
QFrame#shell,QDialog,QMessageBox,QMenu,QComboBox QAbstractItemView {background:#151516; border:1px solid #474747;border-radius:12px}
QFrame#bar {background:rgba(20,20,21,245);border:1px solid #797979;border-radius:10px}
QPushButton,QLineEdit,QComboBox,QSpinBox {background:#212123;border:1px solid #565659;border-radius:6px;padding:8px 12px}
QPushButton#outline {border:1px solid #cc962a;color:#ffc446;background:#1a1918}
QPushButton#plain {background:transparent;border:1px solid transparent;padding:7px}
QPushButton:hover,QPushButton#plain:hover,QPushButton#outline:hover {background:#383531;border-color:#ffc044}
QPushButton#gold {color:#101010;background:#ffbc31;border:1px solid #ffca60;font-weight:bold;padding:9px 18px}
QPushButton#gold:hover {background:#ffcf65}
QLabel#brand {font:bold 23px "Segoe UI"}
QLabel#question {font:bold 16px "Segoe UI"}
QLabel#status {color:#ffbd31;font-weight:bold}
QListWidget{border:none}
QComboBox QAbstractItemView {selection-background-color:#75541f}
QToolTip {color:white;background:#202021;padding:5px}
QPushButton:disabled {color:#999}
"""

class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(NAME)
        self.setWindowIcon(icon('logo'))
        self.setWindowFlags(Qt.Window|Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet(STYLE)
        self.setMinimumSize(940,540)
        area=self.screen().availableGeometry()
        width=min(1580,int(area.width()*.92),int(area.height()*1.48))
        self.resize(width,int(width*.625))
        self.items=[]
        self.names={}
        self.errors=[]
        self.dest=None
        self.demo=True
        self.worker=Scan()
        self.worker.photo.connect(self.add)
        self.worker.status.connect(self.errors.append)
        self.worker.finished.connect(self.done)
        outer=QVBoxLayout(self)
        outer.setContentsMargins(0,0,0,0)
        shell=QFrame()
        shell.setObjectName('shell')
        outer.addWidget(shell)
        v=QVBoxLayout(shell)
        v.setContentsMargins(8,0,8,2)
        v.setSpacing(0)
        head=Header()
        top=QHBoxLayout(head)
        top.setContentsMargins(13,0,1,0)
        top.setSpacing(8)
        head.setFixedHeight(58)
        v.addWidget(head)
        logo=QLabel()
        logo.setPixmap(icon('logo').pixmap(38,38))
        top.addWidget(logo)
        title=QLabel(NAME)
        title.setObjectName('brand')
        top.addWidget(title)
        self.section=QLabel('    │    Foto-Sortierung (Personen)')
        top.addWidget(self.section)
        top.addStretch()
        self.status=QLabel('Beispielbilder')
        self.status.setObjectName('status')
        top.addWidget(self.status)
        self.start=button(top,'Ordner scannen',self.scan,'folder','outline')
        self.stop=button(top,'Stopp',self.worker.requestInterruption)
        self.stop.hide()
        button(top,'',self.settings,'settings','plain','Einstellungen')
        button(top,'',self.showMinimized,'minus','plain','Minimieren')
        button(top,'',self.maximize,'max','plain','Maximieren / Wiederherstellen')
        button(top,'',self.close,'close','plain','Schließen')
        self.view=Canvas()
        v.addWidget(self.view,1)
        self.bar=QFrame(self.view)
        self.view.bar=self.bar
        self.bar.setObjectName('bar')
        line=QHBoxLayout(self.bar)
        line.setSizeConstraint(QLayout.SetNoConstraint)
        line.setContentsMargins(17,11,14,11)
        line.setSpacing(14)
        ok=QLabel()
        ok.setPixmap(icon('ok').pixmap(27,27))
        line.addWidget(ok)
        self.question=QLabel('Erkannte Personen bestätigen?')
        self.question.setObjectName('question')
        line.addWidget(self.question)
        self.edit=button(line,'Namen bearbeiten',lambda:self.editor(),'edit','plain')
        self.edit.setIcon(icon('edit'))
        self.again=button(line,'Erneut analysieren',self.recheck,'refresh','plain')
        self.again.setIcon(icon('refresh'))
        button(line,'Abbrechen',self.bar.hide)
        self.confirm=button(line,'Bestätigen',self.accept_photo,'check','gold')
        self.view.setToolTip('Doppelklick zeigt die Werkzeuge. Gesichtsrahmen zum Benennen anklicken.')
        self.view.mouseDoubleClickEvent=lambda e:self.bar.show()
        film=QHBoxLayout()
        film.setSpacing(2)
        v.addLayout(film)
        button(film,'',lambda:self.step(-1),'left','plain','Vorheriges Foto')
        self.strip=QListWidget()
        self.strip.setFlow(QListView.LeftToRight)
        self.strip.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.strip.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.strip.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.strip.setResizeMode(QListView.Adjust)
        self.strip.setItemDelegate(Thumb(self.strip))
        self.strip.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.strip.setFixedHeight(108)
        self.strip.currentRowChanged.connect(self.show_photo)
        self.strip.itemClicked.connect(lambda _:self.bar.show())
        film.addWidget(self.strip,1)
        button(film,'',lambda:self.step(1),'right','plain','Nächstes Foto')
        rule=QFrame()
        rule.setFixedHeight(1)
        rule.setStyleSheet('background:#474748')
        v.addWidget(rule)
        bottom=QHBoxLayout()
        v.addLayout(bottom)
        bottom.setContentsMargins(12,14,0,16)
        bottom.setSpacing(13)
        self.targetLabel=QLabel('Zielordner wählen:')
        self.targetLabel.setObjectName('question')
        bottom.addWidget(self.targetLabel)
        self.path=QLineEdit()
        self.path.setReadOnly(True)
        self.path.addAction(icon('folder'),QLineEdit.LeadingPosition)
        self.path.setPlaceholderText('Noch kein Zielordner')
        bottom.addWidget(self.path,2)
        button(bottom,'Zielordner wählen …',self.choose,'folder','outline')
        bottom.addStretch(1)
        button(bottom,'Kopieren',self.export,'copy','gold')
        bottom.addStretch(1)
        self.mode=QComboBox()
        for name in ['Ort / Datum','Person / Ort / Datum','Nach Person']:
            self.mode.addItem(icon('person','#eeeeee'),'Sortiermodus:  '+name)
        self.mode.currentIndexChanged.connect(self.change_mode)
        bottom.addWidget(self.mode)
        bottom.addWidget(QSizeGrip(self))
        self.city=QLineEdit()
        self.date=QLineEdit()
        self.preferences=QSettings('Butchies','FotoSort')
        self.small=self.preferences.value('small',False,type=bool)
        self.mode.setCurrentIndex(int(self.preferences.value('mode',0)))
        self.change_mode()
        self.sample=QPixmap(str(ASSETS/'welcome.jpg'))
        sheet=QPixmap(str(ASSETS/'strip.jpg'))
        self.examples=[sheet.copy(i%3*512+2,i//3*341+2,508,337) for i in range(9)]
        self.examples[0]=self.sample
        for pm in self.examples:
            self.strip.addItem(QListWidgetItem(QIcon(pm),''))
        self.strip.setCurrentRow(0)
        QShortcut(QKeySequence('Ctrl+O'),self,activated=self.scan)
        QShortcut(QKeySequence('Ctrl+E'),self,activated=lambda:self.editor())
        QShortcut(QKeySequence('F11'),self,activated=self.maximize)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'strip'):
            self.strip.setFixedHeight(max(76,min(142,self.width()//12)))
            self.again.setVisible(not self.demo and self.width()>1120)
            self.section.setVisible(self.width()>=1240)
            self.targetLabel.setVisible(self.width()>=1120)
            self.start.setText('Ordner scannen' if self.width()>1080 else 'Öffnen')
            self.view.place_bar()

    def maximize(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def change_mode(self):
        self.preferences.setValue('mode',self.mode.currentIndex())
        self.section.setText('    │    Foto-Sortierung '+['(Ort und Datum)','(Person und Ort)','(Personen)'][self.mode.currentIndex()])

    def step(self,n):
        self.strip.setCurrentRow(max(0,min(self.strip.count()-1,self.strip.currentRow()+n)))

    def accept_photo(self):
        if self.demo:
            self.scan()
        elif self.strip.currentRow()>=0:
            self.strip.currentItem().setToolTip('Bestätigt · '+self.items[self.strip.currentRow()][0].name)
            self.status.setText('✓ Bestätigt')
            self.step(1)

    def recheck(self):
        if self.demo:
            self.scan()
        elif not self.worker.isRunning() and self.items:
            if QMessageBox.question(self,NAME,'Ordner erneut analysieren? Die bisherigen Zuordnungen dieser Sitzung werden zurückgesetzt.')==QMessageBox.Yes:
                self.begin(self.worker.root)

    def dialog(self,title):
        d=QDialog(self,Qt.Dialog|Qt.FramelessWindowHint)
        d.setWindowTitle(title)
        d.setMinimumWidth(530)
        v=QVBoxLayout(d)
        v.setContentsMargins(24,22,24,22)
        titlebar=QHBoxLayout()
        v.addLayout(titlebar)
        h=QLabel(title)
        h.setObjectName('brand')
        titlebar.addWidget(h)
        titlebar.addStretch()
        button(titlebar,'',d.reject,'close','plain','Schließen')
        return d,v

    def settings(self):
        d,v=self.dialog('Einstellungen')
        d.setMinimumWidth(740)
        row=QHBoxLayout()
        v.addLayout(row)
        nav=QListWidget()
        nav.setFixedWidth(212)
        nav.setStyleSheet('QListWidget::item{padding:11px;border-radius:6px} QListWidget::item:selected{background:#463522;color:#ffc04a;border-left:3px solid #ffbc31}')
        pages=QStackedWidget()
        row.addWidget(nav)
        row.addWidget(pages)
        def page(title,key):
            nav.addItem(QListWidgetItem(icon(key),title))
            panel=QWidget()
            pages.addWidget(panel)
            return QVBoxLayout(panel)
        persons=page('Personen','person')
        small=QCheckBox('Auch kleine Gesichter im Bild markieren')
        small.setChecked(self.small)
        persons.addWidget(small)
        persons.addWidget(QLabel('Alle erkannten Personen bleiben im Namensdialog verfügbar.'))
        persons.addStretch()
        places=page('Orte','photo')
        places.addWidget(QLabel('GPS-Daten des aktuellen Fotos'))
        gps=QLabel(self.items[self.strip.currentRow()][2] if self.items and self.strip.currentRow()>=0 else '')
        gps.setWordWrap(True)
        if not gps.text():
            gps.setText('Keine GPS-Daten vorhanden')
        places.addWidget(gps)
        places.addWidget(QLabel('Ort und Datum im Bild über „Bearbeiten“ eintragen.'))
        places.addStretch()
        folders=page('Ordner und Formate','folder')
        mode=QComboBox()
        mode.addItems(['Ort / Datum','Person / Ort / Datum','Nach Person'])
        mode.setCurrentIndex(self.mode.currentIndex())
        folders.addWidget(QLabel('Ordnerstruktur'))
        folders.addWidget(mode)
        folders.addWidget(QLabel('JPG im Zielordner    ·    RAW im Unterordner RAW'))
        example=QLabel()
        def update():
            example.setText('Vorschau     '+['Jena / 14.06.2024 / RAW','Martin / Jena / 14.06.2024 / RAW','Martin / RAW'][mode.currentIndex()])
        mode.currentIndexChanged.connect(update)
        update()
        example.setObjectName('status')
        folders.addWidget(example)
        folders.addStretch()
        storage=page('Speichern','copy')
        folder=QLineEdit(self.path.text())
        folder.setReadOnly(True)
        storage.addWidget(folder)
        def pick():
            selected=QFileDialog.getExistingDirectory(d,'Zielordner wählen')
            if selected:
                folder.setText(selected)
        button(storage,'Zielordner oder NAS wählen',pick,'folder','outline')
        storage.addWidget(QLabel('Originale bleiben erhalten. Vorhandene Dateien werden übersprungen.'))
        storage.addStretch()
        nav.currentRowChanged.connect(pages.setCurrentIndex)
        nav.setCurrentRow(2)
        footer=QHBoxLayout()
        footer.addStretch()
        button(footer,'Speichern',d.accept,'check','gold')
        v.addLayout(footer)
        if d.exec():
            self.mode.setCurrentIndex(mode.currentIndex())
            self.small=small.isChecked()
            self.preferences.setValue('small',self.small)
            if folder.text():
                self.dest=Path(folder.text()).resolve()
                self.path.setText(str(self.dest))
            self.show_photo(self.strip.currentRow())

    def editor(self,g=None):
        i=self.strip.currentRow()
        if self.demo or i<0:
            self.scan()
            return
        p,day,gps,faces,city=self.items[i]
        d,v=self.dialog('Personen, Ort und Datum')
        label=QLabel(p.name+'   ·   GPS: '+(gps or '–'))
        label.setWordWrap(True)
        v.addWidget(label)
        form=QFormLayout()
        fields={}
        content=QWidget()
        content.setLayout(form)
        for group,_,_ in faces:
            field=QLineEdit(self.names.get(group,''))
            field.setPlaceholderText('Name eingeben')
            form.addRow(f'Person {group+1}',field)
            fields[group]=field
        if fields:
            scroll=QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(content)
            scroll.setFixedHeight(min(240,60*len(fields)+30))
            v.addWidget(scroll)
        if g in fields:
            fields[g].setFocus()
        loc=QLineEdit(city)
        loc.setPlaceholderText('Ort')
        dt=QLineEdit(day)
        dt.setPlaceholderText('TT.MM.JJJJ')
        v.addWidget(loc)
        v.addWidget(dt)
        v.addWidget(QLabel('Ort und Datum gelten für die Auswahl. Namen gelten für die jeweilige Gruppe.'))
        button(v,'Übernehmen',d.accept,'check','gold')
        if d.exec():
            for group,field in fields.items():
                if field.text().strip():
                    self.names[group]=field.text().strip()
                else:
                    self.names.pop(group,None)
            for idx in self.strip.selectedIndexes():
                rec=self.items[idx.row()]
                if loc.isModified():
                    rec[4]=loc.text().strip()
                if dt.isModified():
                    rec[1]=dt.text().strip()
            self.show_photo(i)

    def mousePressEvent(self,event):
        if event.button()==Qt.LeftButton:
            x,y=event.position().toTuple()
            edges=Qt.Edges()
            if x<8: edges|=Qt.LeftEdge
            if x>self.width()-8: edges|=Qt.RightEdge
            if y<8: edges|=Qt.TopEdge
            if y>self.height()-8: edges|=Qt.BottomEdge
            if edges:
                self.windowHandle().startSystemResize(edges)

    def closeEvent(self,event):
        if self.worker.isRunning():
            self.worker.requestInterruption()
            self.worker.finished.connect(self.close)
            event.ignore()

    def done(self):
        self.start.show()
        self.stop.hide()
        self.again.setEnabled(True)
        self.status.setText(f'✓  Scan beendet · {len(self.items)} Fotos')
        if not self.items:
            self.view.setText('Keine Fotos gefunden')
        if self.errors:
            QMessageBox.warning(self,NAME,'\n'.join(self.errors[:5]))

    def scan(self):
        if self.worker.isRunning():
            return
        folder=QFileDialog.getExistingDirectory(self,'Fotoordner oder NAS')
        if folder:
            self.begin(Path(folder).resolve())

    def begin(self,folder):
        self.strip.clear()
        self.demo=False
        self.strip.setFocus()
        self.items.clear()
        self.names.clear()
        self.errors.clear()
        self.view.clear()
        self.view.hits=[]
        self.view.setAlignment(Qt.AlignCenter)
        self.view.setText('Scan läuft …')
        self.bar.hide()
        self.worker.root=folder
        self.start.hide()
        self.stop.show()
        self.again.setEnabled(False)
        self.status.setText('Scan läuft …')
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
        if i<0 or (not self.demo and i>=len(self.items)):
            return
        self.bar.show()
        if self.demo:
            marks=[(0,(630,78,326,380),'Martin Weber'),(1,(970,230,282,312),'Lisa Hoffmann')]
            self.view.display(self.examples[i],marks if i==0 else [],True)
            self.question.setText('Fotoordner oder NAS auswählen')
            self.edit.setText('Ordner öffnen')
            self.edit.setIcon(icon('folder'))
            self.again.hide()
            self.confirm.setText('Scan starten')
        else:
            p,day,gps,faces,city=self.items[i]
            self.date.setText(day)
            self.city.setText(city)
            self.question.setText('Erkannte Personen bestätigen?' if faces else 'Ort und Datum prüfen')
            self.edit.setText('Namen / Ort bearbeiten' if faces else 'Ort bearbeiten')
            self.edit.setIcon(icon('edit'))
            self.again.setVisible(self.width()>1120)
            self.confirm.setText('Bestätigen')
            try:
                self.view.display(pix(preview(p)),[(g,rect,self.names.get(g,f'Person {g+1}')) for g,rect,_ in faces if self.small or min(rect[2:])>=36 or len(faces)==1])
            except Exception as e:
                self.view.setText(str(e))
        self.view.place_bar()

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
        if self.demo:
            self.scan()
            return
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

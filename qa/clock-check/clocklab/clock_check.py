"""Clock Check: compare UTC instants in local time, then optionally export CSV (Qt 5)."""
import csv,json,os,time
from pathlib import Path
from PyQt5.QtCore import QObject,QEvent,QDateTime,QTimeZone,Qt,QT_VERSION_STR
from PyQt5.QtWidgets import QApplication,QWidget,QLineEdit,QLabel,QSlider,QPushButton
ZONES={'A':'America/New_York','B':'Australia/Lord_Howe','C':'Pacific/Apia'}
def convert(text,zone,minutes):
    when=QDateTime.fromString(text+'Z',"yyyy-MM-dd HH:mm'Z'")
    when.setTimeSpec(Qt.UTC)
    if not when.isValid() or when.toString('yyyy-MM-dd HH:mm')!=text:raise ValueError('Enter a minute in UTC')
    tz=QTimeZone(zone.encode())
    if not tz.isValid():raise ValueError('Zone unavailable')
    output=[]
    for item in [when,when.addSecs(60*minutes)]:
        local=item.toTimeZone(tz);sec=local.offsetFromUtc()
        sign='+' if sec>=0 else '-';minute=abs(sec)//60
        stamp=local.toString('yyyy-MM-dd HH:mm')+f' {sign}{minute//60:02}:{minute%60:02}'
        output.append((item.toString('yyyy-MM-dd HH:mm'),zone,stamp))
    return output
def obj(w):return w.objectName() if w is not None else None
class Observe(QObject):
    types={getattr(QEvent,x):x for x in ('MouseButtonPress','MouseButtonRelease','MouseButtonDblClick','MouseMove','Wheel','KeyPress','KeyRelease','Shortcut','ShortcutOverride','InputMethod','FocusIn','FocusOut','FocusAboutToChange','WindowActivate','WindowDeactivate','Enter','Leave','HoverEnter','HoverMove','HoverLeave')}
    def __init__(self,w,log):
        super().__init__(w);self.w=w;self.log=log
    def eventFilter(self,o,e):
        name=self.types.get(e.type())
        if name and isinstance(o,QWidget) and o.window() is self.w:
            data={}
            if name in ('KeyPress','KeyRelease','ShortcutOverride'):data=dict(key=e.key(),text=e.text(),modifiers=int(e.modifiers()))
            if name=='InputMethod':data=dict(text=e.commitString())
            if name.startswith('Mouse'):data=dict(x=e.x(),y=e.y(),buttons=int(e.buttons()),button=int(e.button()))
            if name in ('FocusIn','FocusOut'):data=dict(reason=int(e.reason()))
            if name=='Wheel':data=dict(delta=e.angleDelta().y())
            self.log(name,widget=obj(o),**data)
        return False
def create(width,height,box_id,task):
    app=QApplication.instance();qa=bool(os.environ.get('AETHER_BOX_ID'))
    if qa and (app.platformName()!='offscreen' or os.getenv('DISPLAY') or os.getenv('WAYLAND_DISPLAY')):
        raise RuntimeError('This test requires a process-local clipboard')
    zone=ZONES[task[-1]];home=Path.home()
    w=QWidget();w.setObjectName('root');w.setFixedSize(width,height);w.setWindowTitle('Clock Check')
    w.setStyleSheet("""
      QWidget{font:16px 'DejaVu Sans';background:#f3f6fc;color:#142a46}
      QLabel#title{font-size:26px;font-weight:bold;color:#126455}
      QLabel#identity{font-size:14px;color:#405e79}
      QLabel#legend{font-size:14px;font-weight:bold;color:#476484}
      QLabel#local0,QLabel#local1 {font: bold 20px 'DejaVu Sans Mono';background:#dfede9;color:#124d43;border-radius:8px;padding-left:14px;}
      QLineEdit{background:white;font:17px 'DejaVu Sans Mono';padding:5px;border-radius:6px;border:2px solid #bfd0e0}
      QLineEdit:focus{border:2px solid #167767}
      QPushButton{background:#14655b;color:white;font-weight:bold;border-radius:7px}
      QPushButton:disabled{background:#d8dee8;color:#556979}
      QSlider::groove:horizontal{height:6px;background:#c7d6e7}
      QSlider::sub-page:horizontal{background:#408677}
      QSlider::handle:horizontal{width:20px;margin:-7px 0;background:#15655a;border-radius:10px}
    """)
    def put(item,key,x,y,a,b):
        item.setObjectName(key);item.setGeometry(x,y,a,b);return item
    def label(key,text,x,y,a,b):return put(QLabel(text,w),key,x,y,a,b)
    label('title','Clock Check    /    '+zone,36,15,950,44)
    label('identity',task+'    ·    '+box_id,36,59,940,29)
    fields=[]
    for i,(name,cap) in enumerate([('entry','1    Source UTC time'),('pasteboard','2    Clipboard'),('destination','3    UTC value to compare')]):
        x=36+i*324;label('cap'+str(i),cap,x,103,300,27)
        fields.append(put(QLineEdit(w),name,x,139,304,52))
    src,view,dst=fields;view.setReadOnly(True);view.setFocusPolicy(Qt.NoFocus)
    caption=label('position','Elapsed duration     0 min',36,207,650,36)
    slider=put(QSlider(Qt.Horizontal,w),'slider',36,249,676,49);slider.setRange(0,100)
    btn=put(QPushButton('Compare',w),'button',746,233,242,62)
    label('legend','UTC INSTANT                                 LOCAL CLOCK AND NUMERIC OFFSET',36,326,952,32)
    utc=[label('utc'+str(i),'—',36,368+70*i,239,58) for i in range(2)]
    local=[label('local'+str(i),'—',305,368+70*i,683,58) for i in range(2)]
    export=put(QPushButton('Export CSV',w),'export',746,535,242,59);export.setEnabled(False)
    status=label('status','Enter a UTC time, copy, paste and choose the elapsed duration.',36,526,697,70)
    clip=app.clipboard();computed=[];seq=0
    log=(home/'inputs.jsonl').open('x',encoding='utf8',buffering=1) if qa else None
    def record(kind,**extra):
        nonlocal seq
        if not qa:return
        seq+=1;log.write(json.dumps(dict(n=seq,ns=time.monotonic_ns(),kind=kind,box=box_id,focus=obj(app.focusWidget()),src=src.text(),dst=dst.text(),clipboard=view.text(),slider=slider.value(),**extra),ensure_ascii=False,separators=(',',':'))+'\n')
    def on_clip(mode):
        view.setText(clip.text());record('ClipboardChanged',mode=int(mode),actual=clip.text())
    def invalidate():
        computed.clear();export.setEnabled(False)
        for widget in utc+local:widget.setText('—')
        status.setText('Ready to compare.')
    def shift(value):
        invalidate();caption.setText('Elapsed duration     '+str(value)+' min');record('SliderChanged')
    def compare():
        invalidate()
        try:computed.extend(convert(dst.text(),zone,slider.value()))
        except ValueError as ex:status.setText(str(ex));record('Invalid');return
        for i,row in enumerate(computed):
            utc[i].setText(row[0]);local[i].setText(row[2])
        status.setText('Check both offsets before exporting.');export.setEnabled(True)
        record('Compared',rows=computed,actual=clip.text())
    def persist():
        if not computed:return
        target=home/'clock-comparison.csv'
        try:
            with target.open('x',encoding='utf8',newline='') as f:
                writer=csv.writer(f);writer.writerow(['utc','zone','local_with_offset']);writer.writerows(computed)
        except OSError:
            status.setText('Could not create a new CSV.');return
        status.setText('Exported 2 rows to clock-comparison.csv.');export.setEnabled(False)
        record('Exported',rows=computed)
    if qa:
        w.spy=Observe(w,record);app.installEventFilter(w.spy)
        app.focusChanged.connect(lambda a,b:record('FocusChanged',old=obj(a),new=obj(b)))
        clip.changed.connect(on_clip);clip.dataChanged.connect(lambda:record('ClipboardDataChanged',actual=clip.text()))
    src.textChanged.connect(lambda _:record('SourceEdited'))
    dst.textChanged.connect(lambda _:(invalidate(),record('DestinationEdited')))
    slider.valueChanged.connect(shift);btn.clicked.connect(compare);export.clicked.connect(persist)
    record('Ready',task=task,zone=zone,owner=os.getenv('AETHER_OWNER'),actual=clip.text() if qa else '',platform=app.platformName(),qt=QT_VERSION_STR)
    return w
if __name__=='__main__':
    import sys
    app=QApplication([]);window=create(1024,640,'Clock Check','Session '+sys.argv[1]);window.show();sys.exit(app.exec_())

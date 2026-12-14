from pathlib import Path
s=Path('pooled.py').read_text()
s=s.replace("app.setQuitOnLastWindowClosed(False)",'''app.setQuitOnLastWindowClosed(False)
from PyQt5.QtWidgets import QStackedWidget
single=QStackedWidget();single.setFixedSize(1024,640)
single.show();single.activateWindow();app.processEvents()
''')
s=s.replace(' w.show();activate(v)',' single.addWidget(w); activate(v); e.setFocus(Qt.OtherFocusReason); app.processEvents()').replace(' w.activateWindow()',' single.setCurrentWidget(w)').replace(' assert app.activeWindow()==w',' assert app.activeWindow()==single and single.currentWidget()==w and w.isVisible()')
s=s.replace(' for i in sorted({0,1,n}):\n   frame(views[i])',' for i in sorted({0,1,n}):\n   activate(views[i])\n   frame(views[i])')
s=s.replace('   im=frame(v)\n   stock=', '   activate(v)\n   im=frame(v)\n   stock=')
s=s.replace("obs=namespace['_Observer'](w)","obs=namespace['_Observer'](single)")
Path('stacked.py').write_text(s)

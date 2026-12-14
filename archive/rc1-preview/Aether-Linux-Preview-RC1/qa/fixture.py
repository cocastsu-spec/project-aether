"""Independent Tk GUI target: no simulated events, no IPC command listener."""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import tkinter as tk


def main():
    identity, run_id, log = sys.argv[1:]
    out = Path(log).open('x', encoding='utf-8', buffering=1)
    root = tk.Tk()
    root.overrideredirect(True)
    root.geometry('680x390+0+0')
    root.title('Aether QA: ' + identity)
    root.configure(bg='#142338')
    fg = '#f2f6fa'
    value = tk.StringVar(root, '')
    marker = '#' + hashlib.sha256((run_id + '/' + identity).encode()).hexdigest()[:6]
    tag = tk.Frame(root, bg=marker)
    tag.place(x=10,y=10,width=40,height=40)
    watermark = tk.Frame(root)
    watermark.place(x=60,y=10,width=40,height=40)
    tk.Label(root, text='AETHER   /   NATIVE INPUT PROBE', font=('DejaVu Sans', 11, 'bold'),
             fg='#98adca', bg='#142338').place(x=116,y=21)
    tk.Label(root, text=identity, font=('DejaVu Sans', 22, 'bold'), fg=fg,
             bg='#142338').place(x=20,y=68)
    entry = tk.Entry(root, textvariable=value, font=('DejaVu Sans Mono',16), bg='#233853',
                     fg=fg, insertbackground=fg, highlightthickness=2,
                     highlightbackground='#39516d',highlightcolor='#81e3ce',relief=tk.FLAT)
    entry.place(x=20,y=130,width=634,height=54)
    tk.Label(root,text='Independent drag surface',font=('DejaVu Sans',11),
             fg='#9eb3cc',bg='#142338').place(x=20,y=207)
    panel = tk.Canvas(root,bg='#20344f', highlightthickness=0)
    panel.place(x=20,y=238,width=634,height=105)
    knob = panel.create_rectangle(24,26,76,78,fill='#81e3ce',outline='')
    tk.Label(root,text='Fixture  ·  ' + run_id, font=('DejaVu Sans Mono',9),
             fg='#98adca',bg='#142338').place(x=20,y=358)
    def emit(event, **kw):
        rec = dict(t=time.monotonic_ns(), event=event, identity=identity, run_id=run_id,
                   display=os.environ['DISPLAY'],pid=os.getpid(),text=value.get(),**kw)
        out.write(json.dumps(rec, separators=(',',':')) + '\n')
    def changed(*_):
        watermark.configure(bg='#' + hashlib.sha256((identity+':'+value.get()).encode()).hexdigest()[:6])
        emit('entry')
    def motion(e):
        panel.coords(knob,e.x-26,e.y-26,e.x+26,e.y+26)
        emit('drag', x=e.x_root,y=e.y_root)
    def click(e, name):
        emit(name, x=e.x_root,y=e.y_root,widget='canvas' if e.widget==panel else 'entry' if e.widget==entry else 'other')
    panel.bind('<B1-Motion>', motion)
    root.bind_all('<ButtonPress-1>',lambda e:click(e,'down'))
    root.bind_all('<ButtonRelease-1>',lambda e:click(e,'up'))
    root.bind_all('<KeyPress>',lambda e:emit('key',key=e.keysym))
    value.trace_add('write',changed)
    changed()
    root.update()
    entry.focus_force()
    root.update()
    emit('ready',window=root.winfo_id(),size=[root.winfo_screenwidth(),root.winfo_screenheight()])
    root.after(120_000, root.destroy)  # orphan cap if the driver itself fails
    root.mainloop()


if __name__ == '__main__':
    main()

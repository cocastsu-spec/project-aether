"""One operator per assigned seat. Separate planning and observation turns."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from protocol import *
if __name__=='__main__':
    path,t,action,*rest=sys.argv[1:]
    check(t in ('A','B','C') and re.fullmatch('live[0-9]{2}',path),'bad run/seat')
    folder=Path(__file__).resolve().parent/path/t
    if action=='trial':
        row=plan(folder,t,rest[0],int(rest[1]));name='trial';wait='comparison.png'
    else:
        row=choice(folder,t,action,*rest);name='decision';wait='result.json'
    file=folder/(name+'.json');write(file,row)
    print('Submitted',name,t,sha(file.read_bytes()),flush=True)
    deadline=time.monotonic()+360
    while not (folder/wait).exists():
        if (folder.parent/'failure.json').exists():raise RuntimeError('controller stopped')
        check(time.monotonic()<deadline,'timeout; do not retry, report issue')
        time.sleep(.15)
    print('Ready:',path+'/'+t+'/'+wait,sha((folder/wait).read_bytes()))

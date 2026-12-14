"""Convert only the three synthetic QA captures generated per run."""
from pathlib import Path
from PIL import Image
import sys
for name in sys.argv[1:]:
 for asset in ('type-1-1','entry-1-1','entry-2-1'):
  path=Path(name)/(asset+'.bgra')
  picture=Image.frombytes('RGBA',(1024,640),path.read_bytes(),'raw','BGRA')
  picture.save(path.with_suffix('.png'))


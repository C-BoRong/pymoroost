from pathlib import Path
from PIL import Image, ImageOps
root=Path(__file__).resolve().parents[1]
img=Image.open(root/'icon.png').convert('RGBA')
for path,size in [('fnos/ICON.PNG',64),('fnos/ICON_256.PNG',256),('fnos/app/ui/images/icon_64.png',64),('fnos/app/ui/images/icon_256.png',256),('app/web/icon.png',128)]:
    ImageOps.pad(img,(size,size),method=Image.Resampling.LANCZOS,color=(0,0,0,0)).save(root/path)

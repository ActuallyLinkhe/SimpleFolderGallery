import os, sys, json, tempfile
from pathlib import Path
root=Path(SPECPATH).resolve()
sys.path.insert(0,str(root))
from metadata import local_info, enrich
# Direct spec invocations default to the standalone edition.
build_mode=os.environ.get('GALLERY_BUILD_MODE','standalone')
if build_mode not in ('standalone','installer','both'):
    raise ValueError(f'Invalid GALLERY_BUILD_MODE: {build_mode!r}')
info=local_info()
info['version']=os.environ.get('GALLERY_VERSION','source')
info=enrich(info,os.environ.get('GH_TOKEN'))
with tempfile.TemporaryDirectory() as temp:
    meta=Path(temp)/'build_info.json'
    meta.write_text(json.dumps(info,ensure_ascii=False),encoding='utf-8')
    a=Analysis([str(root/'gallery.py')],pathex=[str(root)],datas=[(str(meta),'.'),(str(root/'assets'),'assets')])
    pyz=PYZ(a.pure)
    icon=root/'assets'/'logo.ico'
    if build_mode in ('standalone','both'):
        exe=EXE(pyz,a.scripts,a.binaries,a.datas,[],name='Simple Folder Gallery',console=False,icon=str(icon) if icon.exists() else None)
    if build_mode in ('installer','both'):
        directory_exe=EXE(pyz,a.scripts,[],exclude_binaries=True,name='Simple Folder Gallery',console=False,icon=str(icon) if icon.exists() else None)
        directory=COLLECT(directory_exe,a.binaries,a.datas,name='Simple Folder Gallery')

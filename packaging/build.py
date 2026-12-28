"""Build on the target operating system using Python 3.12."""
import os, platform, subprocess, sys
from pathlib import Path
root = Path(__file__).resolve().parent.parent
os.chdir(root)
system = platform.system()
if system not in ('Darwin','Windows'):
    raise SystemExit('Build on macOS or Windows.')
icon = 'icns' if system == 'Darwin' else 'ico'
cmd = [sys.executable,'-m','PyInstaller','--noconfirm','--clean','--windowed','--onedir','--name','StudyOS','--icon',f'studyos/assets/studyos.{icon}', '--exclude-module','PySide2']
for source, target in [('studyos/assets','studyos/assets'),('studyos/citations.js','studyos'),('examples','examples'),('StudyOS-Guide.html','.')]:
    cmd += ['--add-data',f'{source}:{target}']
if system == 'Darwin':
    cmd += ['--osx-bundle-identifier','com.pgdevhouse.studyos']
cmd += ['main.py']
subprocess.run(cmd,check=True)
if system == 'Darwin':
    import tempfile, shutil
    with tempfile.TemporaryDirectory() as temp:
        stage = Path(temp)
        shutil.copytree('dist/StudyOS.app',stage/'StudyOS.app',symlinks=True)
        (stage/'Applications').symlink_to('/Applications')
        subprocess.run(['hdiutil','create','-volname','StudyOS','-srcfolder',temp,'-ov','-format','UDZO',f'dist/StudyOS-1.0.0-macOS-{platform.machine()}.dmg'],check=True)

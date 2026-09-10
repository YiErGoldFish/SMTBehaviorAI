"""Complete the COLLECT stage using PyInstaller's COLLECT class"""
import sys
import os

os.chdir(r'd:\Program\AIProgram\YoloTrain\BehaviorAI')
sys.path.insert(0, os.path.join('.venv', 'Lib', 'site-packages'))

from PyInstaller.building.api import COLLECT, EXE, PYZ
from PyInstaller.building.build_main import Analysis
from PyInstaller.archive.writers import CArchiveWriter
from PyInstaller.utils.hooks import collect_data_files, collect_submodules
import ast

print("=" * 60)
print(" Completing COLLECT Stage")
print("=" * 60)

build_dir = 'build/BehaviorAI'
dist_dir = 'dist/BehaviorAI'

# Read existing TOC files
def read_toc(path):
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read()
    parsed = ast.literal_eval(content)
    if len(parsed) == 1 and isinstance(parsed[0], list):
        return parsed[0]
    return parsed

# Read EXE and PKG TOCs
exe_toc = read_toc(os.path.join(build_dir, 'EXE-00.toc'))
pkg_toc = read_toc(os.path.join(build_dir, 'PKG-00.toc'))

print(f"EXE entries: {len(exe_toc)}")
print(f"PKG entries: {len(pkg_toc)}")

# Create EXE object from TOC
exe_name = None
exe_path = None
for entry in exe_toc:
    if isinstance(entry, tuple) and len(entry) >= 3 and entry[2] == 'EXECUTABLE':
        exe_name = entry[0]
        exe_path = entry[1]
        break

if not exe_path:
    print("[X] No EXECUTABLE found in EXE-00.toc")
    sys.exit(1)

print(f"EXE: {exe_name} from {exe_path}")

# Create a simple COLLECT by copying files based on PKG-00.toc
# PKG contains (name, path, type) for all binaries and datas
import shutil

internal_dir = os.path.join(dist_dir, '_internal')
os.makedirs(dist_dir, exist_ok=True)
os.makedirs(internal_dir, exist_ok=True)

# Copy EXE
shutil.copy2(exe_path, os.path.join(dist_dir, exe_name))
print(f"[OK] Copied EXE")

# Copy base_library.zip
base_lib = os.path.join(build_dir, 'base_library.zip')
if os.path.exists(base_lib):
    shutil.copy2(base_lib, os.path.join(internal_dir, 'base_library.zip'))
    print(f"[OK] Copied base_library.zip")

# Copy all entries from PKG
copied = 0
for entry in pkg_toc:
    if not isinstance(entry, tuple) or len(entry) < 3:
        continue
    name, src, typ = entry[0], entry[1], entry[2]
    
    if typ == 'EXECUTABLE':
        dest = os.path.join(dist_dir, name)
    else:
        dest = os.path.join(internal_dir, name)
    
    if os.path.exists(dest):
        continue
    
    if not os.path.exists(src):
        print(f"  [SKIP] Missing: {src}")
        continue
    
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    try:
        shutil.copy2(src, dest)
        copied += 1
    except Exception as e:
        print(f"  [FAIL] {name}: {e}")

print(f"[OK] Copied {copied} files from PKG")

# The PKG might not have everything. Let's also use the PYZ and copy pure modules
pyz_path = os.path.join(build_dir, 'PYZ-00.pyz')
if os.path.exists(pyz_path):
    shutil.copy2(pyz_path, os.path.join(internal_dir, 'PYZ-00.pyz'))
    print(f"[OK] Copied PYZ-00.pyz")

# Now use PyInstaller's COLLECT to properly assemble
print("\nRunning PyInstaller COLLECT...")

# Build the COLLECT using the spec approach
try:
    # Import spec
    spec_file = 'BehaviorAI.spec'
    with open(spec_file, 'r', encoding='utf-8') as f:
        spec_code = f.read()
    
    # Execute spec in controlled namespace
    spec_ns = {
        '__file__': spec_file,
        '__name__': '__spec__',
        'SPECPATH': os.path.abspath('.'),
        'block_cipher': None,
        'Analysis': Analysis,
        'COLLECT': COLLECT,
        'EXE': EXE,
        'PYZ': PYZ,
        'Path': __import__('pathlib').Path,
    }
    
    exec(compile(spec_code, spec_file, 'exec'), spec_ns)
    
    # Get the coll object
    if 'coll' in spec_ns:
        coll = spec_ns['coll']
        print(f"COLLECT object found, building...")
        coll.build()
        print("[OK] COLLECT completed!")
    else:
        print("[!] No 'coll' variable in spec, trying manual assembly...")
        
except Exception as e:
    print(f"Spec execution error: {e}")
    import traceback
    traceback.print_exc()

# Final verification
print("\n" + "=" * 60)
print("Final Verification:")
critical = [
    ("BehaviorAI.exe", f"{dist_dir}/BehaviorAI.exe"),
    ("base_library.zip", f"{internal_dir}/base_library.zip"),
    ("PySide6/QtCore.pyd", f"{internal_dir}/PySide6/QtCore.pyd"),
    ("PySide6/QtGui.pyd", f"{internal_dir}/PySide6/QtGui.pyd"),
    ("shiboken6/shiboken6.abi3.dll", f"{internal_dir}/shiboken6/shiboken6.abi3.dll"),
]

all_ok = True
for name, path in critical:
    ok = os.path.exists(path)
    size = os.path.getsize(path)/(1024*1024) if ok else 0
    status = "[OK]" if ok else "[X]"
    print(f"  {status} {name}: {'%.2f MB' % size if ok else 'MISSING'}")
    if not ok:
        all_ok = False

if all_ok:
    print(f"\n*** READY TO TEST! ***")
else:
    print(f"\n*** SOME FILES MISSING ***")

"""Read COLLECT-00.toc (list format) and copy ALL missing files"""
import os
import shutil
import ast

build_dir = r'd:\Program\AIProgram\YoloTrain\BehaviorAI\build\BehaviorAI'
dist_root = r'd:\Program\AIProgram\YoloTrain\BehaviorAI\dist\BehaviorAI'
toc_file = os.path.join(build_dir, 'COLLECT-00.toc')

print("Reading COLLECT-00.toc ...")
with open(toc_file, 'r', encoding='utf-8') as f:
    content = f.read()

# Parse as Python literal (list containing a list of tuples)
parsed = ast.literal_eval(content)
# Handle both flat list and nested list-of-list format
if len(parsed) == 1 and isinstance(parsed[0], list):
    entries = parsed[0]
else:
    entries = parsed
print(f"Parsed {len(entries)} TOC entries")

copied = 0
exists = 0
missing_src = 0
fail = 0

for entry in entries:
    if not isinstance(entry, tuple) or len(entry) < 2:
        continue
    
    dest_name = entry[0]
    src_path = entry[1]
    
    # Determine destination path
    if entry[2] == 'EXECUTABLE' if len(entry) > 2 else dest_name.endswith('.exe'):
        dest_path = os.path.join(dist_root, dest_name)
    else:
        dest_path = os.path.join(dist_root, '_internal', dest_name)
    
    # Skip if already exists
    if os.path.exists(dest_path):
        exists += 1
        continue
    
    # Check source exists
    if not os.path.exists(src_path):
        missing_src += 1
        if missing_src <= 5:
            print(f"  [MISSING SRC] {src_path}")
        continue
    
    # Copy
    try:
        os.makedirs(os.path.dirname(dest_path), exist_ok=True)
        shutil.copy2(src_path, dest_path)
        copied += 1
        if copied % 200 == 0:
            print(f"  ... copied {copied} files")
    except Exception as e:
        fail += 1
        if fail <= 3:
            print(f"  [FAIL] {dest_name}: {e}")

print(f"\n{'='*50}")
print(f" Results:")
print(f"   Already exist: {exists}")
print(f"   Copied:        {copied}")
print(f"   Missing src:   {missing_src}")
print(f"   Failed:        {fail}")

# Verify critical files
print(f"\n{'='*50}")
print(" Critical file verification:")
critical = [
    ("base_library.zip", "_internal/base_library.zip"),
    ("BehaviorAI.exe", "BehaviorAI.exe"),
    ("PySide6/QtCore.pyd", "_internal/PySide6/QtCore.pyd"),
    ("PySide6/QtGui.pyd", "_internal/PySide6/QtGui.pyd"),
    ("PySide6/QtWidgets.pyd", "_internal/PySide6/QtWidgets.pyd"),
    ("shiboken6/shiboken6.abi3.dll", "_internal/shiboken6/shiboken6.abi3.dll"),
    ("shiboken6/Shiboken.pyd", "_internal/shiboken6/Shiboken.pyd"),
]
all_ok = True
for name, rel in critical:
    path = os.path.join(dist_root, rel)
    ok = os.path.exists(path)
    size = os.path.getsize(path)/(1024*1024) if ok else 0
    status = "[OK]" if ok else "[X]"
    print(f"  {status} {name}: {'%.2f MB' % size if ok else 'MISSING'}")
    if not ok:
        all_ok = False

if all_ok:
    print(f"\n  *** ALL CRITICAL FILES PRESENT ***")
else:
    print(f"\n  *** SOME FILES MISSING - need to copy ***")

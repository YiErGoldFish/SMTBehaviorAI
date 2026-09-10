"""Manual COLLECT completion script - copies remaining files from TOC"""
import os
import shutil
import sys

os.chdir(r'd:\Program\AIProgram\YoloTrain\BehaviorAI')

toc_file = 'build/BehaviorAI/COLLECT-00.toc'
dist_dir = 'dist/BehaviorAI'
internal_dir = os.path.join(dist_dir, '_internal')

print("Reading COLLECT-00.toc ...")
with open(toc_file, 'r', encoding='utf-8') as f:
    content = f.read()

# Parse TOC entries
entries = []
for line in content.split('\n'):
    line = line.strip()
    if not line or line.startswith('#'):
        continue
    # Format: ('dest', 'src', ...)
    if line.startswith("('"):
        try:
            eval_entry = eval(line)
            if isinstance(eval_entry, tuple) and len(eval_entry) >= 2:
                dest = eval_entry[0]
                src = eval_entry[1]
                entries.append((dest, src))
        except:
            pass

print(f"Found {len(entries)} entries in TOC")

copied = 0
skipped = 0
failed = 0

for dest, src in entries:
    dest_path = os.path.join(dist_dir, dest) if not dest.startswith('_internal') else os.path.join(dist_dir, dest)
    
    # Handle _internal prefix
    if dest.startswith('PySide6') or dest.startswith('shiboken6'):
        dest_path = os.path.join(internal_dir, dest)
    
    if os.path.exists(dest_path):
        skipped += 1
        continue
    
    if not os.path.exists(src):
        print(f"  [MISSING SRC] {src}")
        failed += 1
        continue
    
    # Create directory
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    
    try:
        shutil.copy2(src, dest_path)
        copied += 1
        if copied % 100 == 0:
            print(f"  Copied {copied}...")
    except Exception as e:
        print(f"  [FAIL] {dest}: {e}")
        failed += 1

print(f"\n{'='*50}")
print(f" Results:")
print(f"   Copied:  {copied}")
print(f"   Skipped: {skipped} (already exist)")
print(f"   Failed:  {failed}")

# Verify key files
key_files = [
    ('BehaviorAI.exe', 'dist/BehaviorAI/BehaviorAI.exe'),
    ('PySide6/QtCore.pyd', 'dist/BehaviorAI/_internal/PySide6/QtCore.pyd'),
    ('shiboken6/shiboken6.abi3.dll', 'dist/BehaviorAI/_internal/shiboken6/shiboken6.abi3.dll'),
]

print(f"\nKey files verification:")
for name, path in key_files:
    exists = os.path.exists(path)
    size = os.path.getsize(path) / (1024*1024) if exists else 0
    status = "[OK]" if exists else "[X]"
    print(f"  {status} {name}: {'%.1f MB' % size if exists else 'MISSING'}")

import subprocess, sys, os, time

os.chdir(r'd:\Program\AIProgram\YoloTrain\BehaviorAI')

print("=" * 60)
print(" Starting FULL PyInstaller Build")
print("=" * 60)
t0 = time.time()

result = subprocess.run(
    [sys.executable, '-m', 'PyInstaller', 'BehaviorAI.spec', '--noconfirm', '--log-level=INFO'],
    # Don't capture - let output flow directly
)

elapsed = time.time() - t0
print(f"\n{'=' * 60}")
print(f" Build finished in {elapsed/60:.1f} minutes")
print(f" Return code: {result.returncode}")
print(f"{'=' * 60}")

# Verify
exe_path = r'dist\BehaviorAI\BehaviorAI.exe'
pyd_path = r'dist\BehaviorAI\_internal\PySide6\QtCore.pyd'
shiboken_path = r'dist\BehaviorAI\_internal\shiboken6\shiboken6.abi3.dll'

print(f"\nVerification:")
print(f"  EXE exists:     {os.path.exists(exe_path)}")
print(f"  QtCore.pyd:     {os.path.exists(pyd_path)}")
print(f"  shiboken DLL:   {os.path.exists(shiboken_path)}")

if os.path.exists(exe_path):
    size_mb = os.path.getsize(exe_path) / (1024*1024)
    print(f"  EXE size:       {size_mb:.1f} MB")

total = sum(os.path.getsize(f) for f in os.walk('dist/BehaviorAI').__enter__()[2] if os.path.isfile(os.path.join('dist/BehaviorAI', f))) if os.path.isdir('dist/BehaviorAI') else 0
if total > 0:
    print(f"  Total size:     {total/(1024**3):.2f} GB")

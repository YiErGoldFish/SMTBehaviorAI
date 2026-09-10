# Runtime hook to fix PyTorch/PySide6 issues in packaged environment
# 1. Patch inspect.getsource to return valid Python code
# 2. Dynamic dummy module creator for missing torch._dynamo.* submodules
# 3. Disable JIT/compile features

import sys
import os
import types
import inspect

log_file = os.path.join(
    os.path.dirname(sys.executable if getattr(sys, 'frozen', False) else __file__),
    'startup_error.log'
)

def _log(msg):
    try:
        with open(log_file, 'a', encoding='utf-8') as f:
            f.write(f'[rthook] {msg}\n')
    except Exception:
        pass

# ========== Fix 1: Patch inspect.getsource ==========

_original_getsource = inspect.getsource
_original_getsourcelines = inspect.getsourcelines
_original_findsource = inspect.findsource

def _make_dummy_source(obj_name):
    safe_name = ''.join(c if c.isalnum() or c == '_' else '_' for c in obj_name)
    if not safe_name or not safe_name[0].isalpha():
        safe_name = '_dummy_func'
    return f"def {safe_name}(*args, **kwargs):\n    pass\n"

def _patched_getsource(object, **kwargs):
    try:
        return _original_getsource(object, **kwargs)
    except (OSError, TypeError):
        obj_name = getattr(object, '__name__', str(object))
        safe_name = ''.join(c if c.isalnum() or c == '_' else '_' for c in obj_name)
        if not safe_name or not safe_name[0].isalpha():
            safe_name = '_dummy_func'
        return _make_dummy_source(safe_name)

def _patched_getsourcelines(object, **kwargs):
    try:
        return _original_getsourcelines(object, **kwargs)
    except (OSError, TypeError):
        obj_name = getattr(object, '__name__', str(object))
        safe_name = ''.join(c if c.isalnum() or c == '_' else '_' for c in obj_name)
        if not safe_name or not safe_name[0].isalpha():
            safe_name = '_dummy_func'
        src = _make_dummy_source(safe_name)
        return (src.splitlines(True), 0)

def _patched_findsource(object, **kwargs):
    try:
        return _original_findsource(object, **kwargs)
    except (OSError, TypeError):
        raise OSError("could not get source code")

try:
    inspect.getsource = _patched_getsource
    inspect.getsourcelines = _patched_getsourcelines
    inspect.findsource = _patched_findsource
    _log("Inspect patches applied (valid syntax mode)")
except Exception as e:
    _log(f"Inspect patch failed: {e}")

# ========== Fix 2: Dynamic Dummy Module Creator ==========
# Intercepts imports of missing torch._dynamo.* and other torch internal modules
# and creates empty dummy modules on-the-fly. This avoids needing to list every
# submodule in hiddenimports.

_DUMMY_MODULE_PREFIXES = (
    'torch._dynamo.',
    'torch._inductor.',
    # Note: torch.utils._config_module is a REAL module with callables, don't dummy it
)

class _DummyModuleFinder:
    """Meta path finder that creates dummy modules for missing torch internals"""
    
    def find_spec(self, fullname, path, target=None):
        if any(fullname.startswith(p) or fullname == p for p in _DUMMY_MODULE_PREFIXES):
            if fullname not in sys.modules:
                _log(f"Creating dummy module: {fullname}")
                return importlib.util.spec_from_loader(fullname, loader=None, is_package=self._is_package(fullname))
        return None
    
    def _is_package(self, fullname):
        return not fullname.split('.')[-1].startswith('_') or '.' in fullname
    
    def create_module(self, spec):
        mod = types.ModuleType(spec.name)
        mod.__path__ = []
        mod.__loader__ = self
        mod.__package__ = spec.name
        mod.__all__ = []
        return mod
    
    def exec_module(self, module):
        pass

import importlib.util

_dummy_finder = _DummyModuleFinder()
if _dummy_finder not in sys.meta_path:
    sys.meta_path.insert(0, _dummy_finder)
    _log("Dynamic dummy module hook installed")

# ========== Fix 3: Pre-create known problematic modules ==========
# Some modules are imported via __import__ before our meta_path hook can catch them.
# Pre-register them as empty modules.

_known_missing_modules = [
    'torch._dynamo.polyfills.tensor',
    'torch._dynamo.polyfills.loader',
    'torch._dynamo.polyfills.fx',
    'torch._dynamo.utils',
    'torch._dynamo.eval_frame',
    'torch._dynamo.guards',
    'torch._dynamo.output_graph',
    'torch._dynamo.convert_frame',
    'torch._dynamo.decorators',
    'torch._dynamo.types',
    'torch._dynamo.variables',
    'torch._dynamo.backends',
    'torch._dynamo.backends.debugging',
    'torch._dynamo.backends.common',
]

for mod_name in _known_missing_modules:
    if mod_name not in sys.modules:
        mod = types.ModuleType(mod_name)
        mod.__path__ = []
        mod.__package__ = mod_name.rsplit('.', 1)[0] if '.' in mod_name else mod_name
        mod.__all__ = []
        sys.modules[mod_name] = mod

_log(f"Pre-created {len(_known_missing_modules)} dummy modules")

_log("All runtime hooks applied successfully")

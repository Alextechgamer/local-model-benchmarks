"""Load a repo script as a module by path (the scripts are not packages)."""
import importlib.util, pathlib, sys

REPO = pathlib.Path(__file__).resolve().parents[1]


def load(rel_path: str, name: str, extra_path: str | None = None):
    path = REPO / rel_path
    if extra_path:
        p = str(REPO / extra_path)
        if p not in sys.path:
            sys.path.insert(0, p)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod

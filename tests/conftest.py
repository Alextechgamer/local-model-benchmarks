import pathlib, sys

sys.dont_write_bytecode = True       # keep the repo free of __pycache__ from the scripts under test
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from pathlib import Path
from setuptools import setup

here = Path(__file__).resolve().parent
data_files = []
lib_root = here / "lib"
if lib_root.is_dir():
    by_dir = {}
    for p in sorted(lib_root.rglob("*")):
        if p.is_file():
            rel_parent = p.parent.relative_to(here).as_posix()
            by_dir.setdefault(f"pandora_obt_hand3d_native/{rel_parent}", []).append(
                p.relative_to(here).as_posix()
            )
    data_files = list(by_dir.items())

setup(data_files=data_files)

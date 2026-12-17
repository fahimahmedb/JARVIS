"""Version selection for the lazy-mirror fixture; reuses the common packaging harness."""
import importlib.util
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
BASE=HERE.parent/"test_packaged_service.py"
if not BASE.is_file():
    BASE=HERE/"test_packaged_service.py"  # same-directory scratch layout
spec=importlib.util.spec_from_file_location("m01_base_packaged_service",BASE)
m=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=m
spec.loader.exec_module(m)

m.PACKAGE_VERSION="0.0.5-1"
m.NAME=f"jarvis-document-wake-fixture_{m.PACKAGE_VERSION}_all.deb"
m.WAKES.add("4fc85ec6bdaa56ccd9e6b9eabc1775c88bdc7090")
NAME=m.NAME
OVERLAY=m.OVERLAY
DIR=m.DIR
gb=m.gb
pkg=m.pkg
stage=m.stage
configure=m.configure
separate=m.separate

if __name__=="__main__":
    m.run()

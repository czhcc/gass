
import shutil
from pathlib import Path
import sys

target = Path("front-build") / sys.argv[1]
target.mkdir(parents=True)
shutil.copy2("index.html", target / "index.html")

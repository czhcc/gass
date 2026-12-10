"""Isolated real product demo using the existing browser fixture's launcher."""
import os
from pathlib import Path

root = Path.cwd()
base = root/"docs/development/acceptance/stage-06-1/6.1c/fixtures/preview.py"
setup = base.read_text(encoding="utf-8").split('    example=product.call("POST","/examples/information-leak",{})')[0]
for old, new in [("5180","30179"),("18463","30379"),("stage61-6c","stage7a"),
                 ("GASS_61C_PREVIEW_RUN","GASS_7A_LANGUAGE_SESSION")]:
    setup = setup.replace(old,new)
script = Path(__file__).with_name("nl-seed.inc").read_text(encoding="utf-8")
exec(compile(setup+script,str(base),"exec"))

"""Replay the four existing 7D report fixtures in a separate local instance."""
from pathlib import Path

driver = Path("docs/development/acceptance/stage-07/7d/fixtures/report-product.py")
source = driver.read_text(encoding="utf-8").replace("30197", "30207").replace("30397", "30407")
exec(compile(source, str(driver), "exec"))

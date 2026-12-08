"""Fallback runner used only when pytest is not installed (e.g. offline sandbox). CI uses real pytest."""
import importlib, sys, traceback
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
failed = passed = skipped = 0
for f in sorted((Path(__file__).resolve().parents[1] / "backend" / "tests").glob("test_*.py")):
    m = importlib.import_module(f"tests.{f.stem}")
    for n in dir(m):
        if n.startswith("test_"):
            try:
                getattr(m, n)(); passed += 1; print("PASS", n)
            except Exception as e:
                if type(e).__name__ == "Skip":
                    skipped += 1; print("SKIP", n, "-", e); continue
                failed += 1; print("FAIL", n); traceback.print_exc()
print(f"\n{passed} passed, {skipped} skipped, {failed} failed"); sys.exit(1 if failed else 0)

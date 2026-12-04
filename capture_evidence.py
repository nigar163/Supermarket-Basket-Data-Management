"""Run the project on THIS computer and save real transcripts to docs/evidence/.

Use the saved text (or screenshots of the same commands) as evidence in the report.
Run from the project folder:  python capture_evidence.py
It finishes by rebuilding the database, so the data ends exactly as it started.
"""
import os
import platform
import subprocess
import sys
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
EVIDENCE = BASE / "docs" / "evidence"
EVIDENCE.mkdir(parents=True, exist_ok=True)
ENV = {**os.environ, "PYTHONIOENCODING": "utf-8"}

# Keystrokes for a menu session: view records, three filters, SQL (one query refused),
# analytics summary, and "customers who bought whole milk also bought".
MENU_KEYS = ["2", "n", "", "3", "1", "1808", "5", "2015-12", "7", "6", "0",
             "7", "1", "7", "2", "DELETE FROM items", "0",
             "8", "1", "0", "9", "1", "whole milk", "0", "0"]


def run(args, name, title, keys=None):
    """Run a command, save its output with a header, and print one status line."""
    result = subprocess.run([sys.executable] + args, cwd=BASE, env=ENV, text=True, encoding="utf-8",
                            input=None if keys is None else "\n".join(keys) + "\n",
                            capture_output=True)
    header = (f"{title}\nCommand : python {' '.join(args)}\n"
              f"Computer: {platform.platform()} | Python {platform.python_version()}\n"
              f"Date    : {datetime.now():%Y-%m-%d %H:%M:%S}\nExit code: {result.returncode}\n"
              + "=" * 70 + "\n")
    (EVIDENCE / name).write_text(header + result.stdout + result.stderr, encoding="utf-8")
    print(f"{'OK  ' if result.returncode == 0 else 'FAIL'} {name}")
    return result.returncode


codes = [
    run(["main.py", "--pipeline"], "01_pipeline_cleaning_report.txt", "Load, clean and store the dataset"),
    run(["-m", "unittest", "discover", "-s", "tests", "-v"], "02_unit_tests.txt", "Unit tests"),
    run(["main.py"], "03_menu_session.txt", "Menu session (scripted keystrokes)", keys=MENU_KEYS),
    run(["main.py", "--report"], "04_reports_and_charts.txt", "Export reports and draw charts"),
    run(["main.py", "--pipeline"], "05_final_rebuild.txt", "Rebuild so the data ends as it started"),
]
print("\nSaved to", EVIDENCE)
print("Take screenshots of these commands in your terminal, or paste the text into your report.")
print("Also open outputs/dashboard.html in a browser and screenshot it.")
sys.exit(1 if any(codes) else 0)

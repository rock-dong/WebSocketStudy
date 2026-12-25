"""Run the unit tests and every lab check.  python check_all.py"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main():
    commands = [["-m", "unittest", "discover", "-s", "tests"]]
    commands += [[str(path.relative_to(ROOT))] for path in sorted(ROOT.glob("labs/*/check.py"))]
    results = {}
    for command in commands:
        name = command[-1] if len(command) == 1 else "unit tests"
        print(f"\n=== {name}", flush=True)
        done = subprocess.run([sys.executable, *command], cwd=ROOT, capture_output=True, text=True, timeout=400)
        output = done.stdout + done.stderr
        passed = [line for line in output.splitlines() if line.startswith(("PASS", "NOTE", "Ran ", "OK"))]
        print("\n".join(passed))
        results[name] = "PASS" if done.returncode == 0 else "SKIP" if "SKIP:" in output else "FAIL"
        if results[name] != "PASS":
            print(output[-2000:])
    print("\nSummary")
    for name, result in results.items():
        print(f"  {result}  {name}")
    sys.exit("FAIL" in results.values())


if __name__ == "__main__":
    main()

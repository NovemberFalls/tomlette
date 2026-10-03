import sys, json, subprocess

repo = r"C:\Users\lenbo\AppData\Local\plexar-agents\worktrees\tomlette\T-a2a82882a7"

# Run all three gates
gates = [
    ("python scripts/suite_score.py", "suite_score"),
    ("python scripts/suite_score.py --check spec", "check_spec"),
    ("python -m pytest -q", "pytest"),
]

results = {}
for cmd, label in gates:
    p = subprocess.run(cmd, shell=True, cwd=repo, capture_output=True, text=True)
    results[label] = {"cmd": cmd, "exit": p.returncode, "out": p.stdout.strip()}
    print(f"=== {label} === (exit {p.returncode})")
    print(p.stdout.strip())

# Run edge case tests
edge_code = r"""
import sys
sys.path.insert(0, "")
from tomlette import loads
from tomlette import TOMLDecodeError

def classify(name, src):
    try:
        loads(src)
        return "PASS"
    except TOMLDecodeError as e:
        return f"TDE line={e.line} col={e.col}"
    except RecursionError:
        return "FAIL RECURSION"
    except Exception as e:
        return f"FAIL {type(e).__name__}: {e}"

cases = [
    ("a=" + "["*5000 + "]"*5000, "deep_array"),
    ("a=" + "{b="*3000 + "1" + "}"*3000, "deep_inline"),
    ("a=" + "9"*5000, "huge_int"),
    ('a="', "unterm_string"),
    ('a=[', "unterm_array"),
    ("", "empty"),
]
res = {}
for name, src in cases:
    res[name] = classify(name, src)
for k, v in res.items():
    print(f"{k}: {v}")
"""

p = subprocess.run(f"python -c {repr(edge_code)}", shell=True, cwd=repo, capture_output=True, text=True)
print("\n=== edge_cases === (exit %d)" % p.returncode)
print(p.stdout.strip())
if p.stderr.strip():
    print("STDERR:", p.stderr.strip())

with open(r"qa/evidence/T-a2a82882a7/final_results.json", "w") as f:
    json.dump({**results, "edge_cases": p.stdout.strip()}, f, indent=2)

all_passed = all(r["exit"] == 0 for r in results.values())
print("\nALL GATES:", "PASS" if all_passed else "FAIL")

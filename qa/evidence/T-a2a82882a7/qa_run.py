import subprocess, sys, json

def run(cmd):
    p = subprocess.run(cmd, shell=True, cwd=r'C:\Users\lenbo\AppData\Local\plexar-agents\worktrees\tomlette\T-a2a82882a7', capture_output=True, text=True)
    return p

r1 = run('python scripts/suite_score.py')
r2 = run('python scripts/suite_score.py --check spec')
r3 = run('python -m pytest -q')

with open(r'C:\Users\lenbo\AppData\Local\plexar-agents\worktrees\tomlette\T-a2a82882a7\qa\evidence\T-a2a82882a7\runlog.json', 'w') as f:
    json.dump({
        'suite_score': {'exit': r1.returncode, 'out': r1.stdout, 'err': r1.stderr},
        'check_spec': {'exit': r2.returncode, 'out': r2.stdout, 'err': r2.stderr},
        'pytest': {'exit': r3.returncode, 'out': r3.stdout, 'err': r3.stderr},
    }, f, indent=2)

assert r1.returncode == 0, f'suite_score exited {r1.returncode}'
assert r2.returncode == 0, f'check spec exited {r2.returncode}'
assert r3.returncode == 0, f'pytest exited {r3.returncode}'
print('ALL GATES PASS')

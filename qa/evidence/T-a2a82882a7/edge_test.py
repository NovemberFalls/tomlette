import json, subprocess, sys

from tomlette import loads
from tomlette import TOMLDecodeError

def classify(name, src):
    try:
        loads(src)
        return 'PASS'
    except TOMLDecodeError as e:
        line = getattr(e, 'line', None)
        col = getattr(e, 'col', None)
        return f'TDE line={line} col={col} msg={e}'
    except RecursionError:
        return 'FAIL RECURSION'
    except Exception as e:
        return f'FAIL {type(e).__name__}: {e}'

cases = [
    ('deep_array_5000', 'a=' + '['*5000 + ']'*5000),
    ('deep_inline_3000', 'a=' + '{b='*3000 + '1' + '}'*3000),
    ('unterminated_array_200k', 'a=['*200000),
    ('huge_int_5000', 'a=' + '9'*5000),
    ('unterminated_string_eof', 'a="'),
    ('empty_input', ''),
    ('valid_deep_array_10', 'a=' + '['*10 + '1' + ']'*10),
]
results = {}
for name, src in cases:
    results[name] = classify(name, src)
with open('qa/evidence/T-a2a82882a7/edge_test.json', 'w') as f:
    json.dump(results, f, indent=2)
for k, v in results.items():
    print(f'{k}: {v}')

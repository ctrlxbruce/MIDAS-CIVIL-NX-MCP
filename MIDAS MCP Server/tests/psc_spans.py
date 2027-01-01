"""Offline end-to-end PSC MCT generation and independent readback."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ['OPENBLAS_NUM_THREADS'] = '1'
PROGRAM = Path(__file__).resolve().parents[2] / 'PSC Section Optimizer' / 'program'
sys.path.insert(0, str(PROGRAM))
import check_ref


def run(span, folder):
    target = Path(folder) / (str(span) + '.mct')
    job = subprocess.run([sys.executable, '-X', 'utf8', str(PROGRAM / 'make_mct.py'),
                          '--reviewed', '--span', str(span), '--out', str(target)],
                         capture_output=True, encoding='utf8')
    if job.returncode:
        return ' '.join((job.stdout + job.stderr).splitlines()[-3:])[:350]
    errors, _, model = check_ref.check(target.read_text(encoding='cp1252'))
    if abs(model['S'] - span * 1000) > .01:
        errors.append('incorrect overall span')
    return ', '.join(errors)


if __name__ == '__main__':
    spans = list(map(float, sys.argv[1:])) or list(range(12, 51))
    failures = []
    with tempfile.TemporaryDirectory() as folder:
        for span in spans:
            error = run(span, folder)
            print(span, error or 'OK', flush=True)
            if error:
                failures.append(span)
    print('Failed spans', failures)
    sys.exit(bool(failures))

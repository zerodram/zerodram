"""public.py: the public texts and sources of the repository as one long text (stdout), documents first."""
import subprocess, sys
R = '/private/tmp/claude-501/s/054643510231/scratchpad/big/oss'
names = subprocess.run(['git', '-C', R, 'ls-files'], capture_output=True, text=True).stdout.split()
docs = [n for n in names if n.endswith('.md')]; code = [n for n in names if n.startswith(('src/', 'tests/', 'python/')) and n.endswith(('.cpp', '.hpp', '.py', '.mm'))]
for n in sorted(docs) + sorted(code):
    sys.stdout.write(f'## {n}\n\n' + open(f'{R}/{n}', encoding='utf-8').read() + '\n\n')

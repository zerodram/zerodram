#!/bin/bash
# own.sh: the files of both new models go into places of their own on huggingface.co, with the licences of the originals. Nobody else sees them until their owner opens them.
# KEEP=NAME/work: the place where all.sh has kept them, see keep.sh. NAME gets the new places. What is there already is not sent again. MODELS: "mini muse"
set -e
L=$(cd $(dirname $0) && pwd); . $L/place.sh; export ROOT B=${B:-$ROOT/b} MODELS=${MODELS:-mini muse}
python3 -u - <<'P'
import hashlib, os, subprocess, time
from huggingface_hub import HfApi, hf_hub_download
api, keep, root = HfApi(), os.environ['KEEP'], os.environ['ROOT'] + '/own'; me = keep.split('/')[0]
every = {
    'mini': ('MiniCPM5-15B-A2.5B-ZeroDRAM', 'openbmb/MiniCPM5-15B-A2.5B', 'minicpm5-15b', 'five/mini', ('zdram', 'scout', 'sieve'), ()),
    'muse': ('Muse-Glimmer-1.5-30B-ZeroDRAM', 'meta-models/Muse-Glimmer-1.5-30B', 'muse-glimmer-30b', 'glimmer/muse', ('zdram', 'scout'), ('LICENSE', 'USAGE_POLICY.md')),
}
def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while b := f.read(1 << 24): h.update(b)
    return h.hexdigest()
def say(*x): print(time.strftime('== %H:%M:%S'), *x, flush=True)
for key in os.environ['MODELS'].split():
    place, original, name, source, kinds, texts = every[key]; repo = f'{me}/{place}'
    api.create_repo(repo, private=True, exist_ok=True); there = set(api.list_repo_files(repo))
    for t in texts:
        if t not in there: api.upload_file(path_or_fileobj=hf_hub_download(original, t), path_in_repo=t, repo_id=repo, commit_message=f'{t} of the original')
    for kind in kinds:
        got = os.path.join(os.environ['ROOT'], 'w', source + '.' + kind)
        if not os.path.exists(got): got = hf_hub_download(keep, source + '.' + kind, local_dir=root)
        digest, size = sha(got), os.path.getsize(got); say(place, f'{name}.{kind}', size, digest)
        now = {x.path: x.lfs.sha256 for x in api.get_paths_info(repo, [f'{name}.{kind}']) if x.lfs}
        if now.get(f'{name}.{kind}') != digest: api.upload_file(path_or_fileobj=got, path_in_repo=f'{name}.{kind}', repo_id=repo, commit_message=f'{name}.{kind}')
        if kind == 'zdram': subprocess.run([os.environ['B'] + '/zerodram', 'info', got])
    for x in api.get_paths_info(repo, api.list_repo_files(repo)): say('there:', place, x.path, x.size, x.lfs.sha256 if x.lfs else '')
P

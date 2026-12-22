"""Create user-local command shims. Never overwrite unrelated binaries."""
from pathlib import Path
import os, shlex, shutil, sys

dest = Path.home()/'.local/bin'
dest.mkdir(parents=True,exist_ok=True)
search = os.pathsep.join(p for p in os.get_exec_path() if p and Path(p).resolve()!=dest.resolve())
run = shlex.join([sys.executable,'-I',str(Path(__file__).resolve().with_name('guard.py'))])
header = '#!/bin/sh\n# skill-guard v1\n'
for cmd in ('skills','skill-guard','npx','bunx','bun','npm'):
    path = dest/cmd
    if path.is_symlink() or (path.exists() and not path.read_bytes().startswith(header.encode())):
        print('Leaving existing command alone:',path)
        continue
    body = header
    if cmd in ('skills','skill-guard'):
        body += 'exec '+run+' "$@"\n'
    else:
        real = shutil.which(cmd,path=search)
        if not real:
            continue
        passthrough = 'exec '+shlex.quote(real)+' "$@"'
        if cmd in ('bun','npm'):
            body += 'sub=$1; case "$1" in x|exec) shift ;; *) '+passthrough+' ;; esac\n'
            passthrough = 'exec '+shlex.quote(real)+' "$sub"'+' "$@"'
        body += """arg=
for arg do
    case "$arg" in
        skills|skills@*|--package=skills|--package=skills@*) break ;;
        *) continue ;;
    esac
done
case "$arg" in
    skills|skills@*|--package=skills|--package=skills@*)
        while [ "$#" -gt 0 ]; do
            case "$1" in
                -y|--yes|--bun|--) shift ;;
                skills|skills@*) shift; exec """+run+""" "$@" ;;
                *) echo 'Use skill-guard add OWNER/REPO --skill DIR' >&2; exit 2 ;;
            esac
        done ;;
esac
"""+passthrough+'\n'
    tmp = path.with_name('.'+cmd+'.guard-new')
    with tmp.open('x') as f:
        f.write(body)
    tmp.chmod(0o755)
    tmp.replace(path)
    print(path)

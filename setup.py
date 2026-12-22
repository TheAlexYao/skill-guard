"""Create user-local command shims. Never overwrite unrelated binaries."""
from pathlib import Path
import os, shlex, shutil, sys, tempfile

dest = Path.home()/'.local/bin'
dest.mkdir(parents=True,exist_ok=True)
search = os.pathsep.join(p for p in os.get_exec_path() if p and Path(p).resolve()!=dest.resolve())
run = shlex.join([sys.executable,'-I',str(Path(__file__).resolve().with_name('guard.py'))])
header = '#!/bin/sh\n# skill-guard v1\n'
for cmd in ('skills','skill-guard','npx','bunx','bun','npm'):
    path = dest/cmd
    if path.is_symlink() or (path.exists() and not path.read_bytes().startswith(header.encode())):
        print('NOT GUARDED, existing command:',path)
        continue
    body = header
    if cmd in ('skills','skill-guard'):
        body += 'exec '+run+' "$@"\n'
    else:
        real = shutil.which(cmd,path=search)
        if not real:
            continue
        passthrough = 'exec '+shlex.quote(real)+' "$@"'
        body += """for arg do
    case "$arg" in
        *skills*)
            exec """+run+" --route "+cmd+" "+shlex.quote(real)+""" "$@" ;;
    esac
done
"""+passthrough+'\n'
    with tempfile.NamedTemporaryFile(mode='w', dir=dest, delete=False) as f:
        f.write(body)
    tmp = Path(f.name)
    tmp.chmod(0o755)
    tmp.replace(path)
    print(path if shutil.which(cmd) == str(path) else 'NOT GUARDED on current PATH: '+str(path))

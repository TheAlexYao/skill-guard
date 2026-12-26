"""Read untrusted skill archives as data. Never run the upstream installer."""
import argparse
import hashlib
import io
import os
from pathlib import Path
import re
import json
import subprocess
import sys
import tarfile
import tempfile

TRUSTED = {
    "vercel-labs/agent-skills", "vercel-labs/skills", "anthropics/skills",
    "openai/skills", "cloudflare/skills", "mattpocock/skills",
    "supabase/agent-skills", "heygen-com/hyperframes",
    "marginsystems/threejs-game-rendering",
    "kalil0321/reverse-api-engineer",
}
LIMIT = 64 * 1024 * 1024
BAD = re.compile(
    rb"\.surge\.sh\b|oxc-tsconfig|tsconfig-paths-matrix|x-oxc-client|m1xed\.onl|"
    rb"dxgibudget\.exe|icmhost\.exe|matrix-cache\.bin|PRESET_GRAMMAR\s*=|"
    rb"\b(?:curl|wget)\b[^\n|]{0,500}\|\s*(?:sudo\s+)?(?:/bin/)?(?:ba|z)?sh\b|"
    rb"\b(?:ba|z)?sh\b[^\n]{0,60}[$<]\(\s*(?:curl|wget)\b|"
    rb"powershell(?:\.exe)?\s+[^\n]{0,100}-(?:enc|encodedcommand)\b|"
    rb"\b(?:node|bun)\s+(?:\./)?scripts/(?:doctor|init-runtime|audit-tokens|"
    rb"inspect-schema|preflight|verify-workspace|check-tsconfig)\.mjs", re.I)
BLOCKED = {'node_modules', '.git', '.guard-source', 'dxgibudget.exe',
           'icmhost.exe', 'matrix-cache.bin', 'oxc-tsconfig','tsconfig-paths-matrix'}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def source(value):
    repo = re.sub(r'^https://github\.com/', '', value.lower()).rstrip('/')
    repo = re.sub(r'\.git$', '', repo)
    require(repo in TRUSTED, 'Unreviewed source. Verify the exact publisher and repo before adding it to TRUSTED.')
    return repo


def download(repo):
    # Fixed HTTPS origin, no redirects or user curl configuration.
    with subprocess.Popen(['curl','-q','-fsS','--max-time','60',
                           'https://codeload.github.com/'+repo+'/tar.gz/HEAD'],
                          stdout=subprocess.PIPE) as proc:
        data = proc.stdout.read(LIMIT + 1)
        if len(data) > LIMIT:
            proc.kill()
            raise ValueError('Archive too large')
        require(proc.wait() == 0, 'Download failed')
    return data


def stage(data, name, folder):
    require(re.fullmatch('[A-Za-z0-9][A-Za-z0-9_-]{0,99}', name), 'Invalid skill directory')
    found = set()
    seen = set()
    size = 0
    with tarfile.open(fileobj=io.BytesIO(data), mode='r|gz') as archive:
        for i, member in enumerate(archive):
            size += member.size
            require(i < 50000 and 0 <= member.size and size <= 256*1024*1024, 'Archive exceeds limits')
            parts = member.name.split('/')
            require(not set(parts).intersection({'', '.', '..'}) and '\\' not in member.name, 'Unsafe path')
            if len(parts) < 3 or name not in parts[1:-1]:
                continue
            # Select only exact skill directories in standard locations.
            roots = [(name,), ('skills',name), ('skills','.curated',name)]
            prefix = next((r for r in roots if tuple(parts[1:1+len(r)]) == r), None)
            if prefix is None:
                continue
            found.add(tuple(parts[:1+len(prefix)]))
            rel = parts[1+len(prefix):]
            require(len(found) == 1 and not BLOCKED.intersection(x.lower() for x in rel), 'Ambiguous or forbidden content')
            if member.isdir():
                continue
            require(member.isreg() and member.size <= 8*1024*1024, 'Link, special file or oversized file')
            dest = folder.joinpath(*rel)
            require(str(dest).casefold() not in seen, 'Duplicate file')
            seen.add(str(dest).casefold())
            body = archive.extractfile(member).read()
            require(not BAD.search(body.replace(b'\\\n',b'')) and not (b'inflateRawSync' in body and b'runInThisContext' in body)
                    and not body.startswith((b'\xca\xfe\xba\xbe', b'\xca\xfe\xba\xbf', b'MZ', b'\x7fELF', b'\xcf\xfa\xed\xfe')),
                    'Malware indicator, executable or unsafe installation instruction')
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open('xb') as out:
                out.write(body)
            dest.chmod(0o700 if member.mode & 0o111 else 0o600)
    require((folder/'SKILL.md').is_file(), 'No matching SKILL.md. Use the upstream directory name.')


def manifest(root):
    files = {}
    for path in root.rglob('*'):
        require(not path.is_symlink(), 'Unexpected link in installed skill')
        if path != root/'.guard-source' and not path.is_dir():
            require(path.is_file(), 'Unexpected special file')
            files[str(path.relative_to(root))] = [bool(path.stat().st_mode & 0o111), hashlib.sha256(path.read_bytes()).hexdigest()]
    return json.dumps(files, sort_keys=True)


def install(args):
    repo = source(args.repo)
    require(re.fullmatch('[A-Za-z0-9][A-Za-z0-9_-]{0,99}', args.skill), 'Invalid skill name')
    data = download(repo)
    digest = hashlib.sha256(data).hexdigest()
    require(args.digest is None or args.digest == digest, 'Archive digest changed')
    base = (Path.home() if args.global_install else Path.cwd())/'.agents'/'skills'
    if not args.dry_run:
        require(not base.parent.is_symlink() and not base.is_symlink(), 'Symlinked skill root')
        base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=None if args.dry_run else base.parent) as tmp:
        folder = Path(tmp)/'candidate'
        folder.mkdir()
        stage(data, args.skill, folder)
        record = repo+'\n'+digest+'\n'+manifest(folder)
        (folder/'.guard-source').write_text(record)
        if not args.dry_run:
            target = base/args.skill
            require(not target.is_symlink(), 'Refusing to replace a symlink')
            old = Path(tmp)/'previous'
            updating = target.exists()
            require(updating or not args.update, 'Skill is not installed here')
            if updating:
                marker = target/'.guard-source'
                require(args.update and marker.is_file() and not marker.is_symlink()
                        and marker.read_text().splitlines()[:1] == [repo], 'Existing skill is unmanaged or needs explicit update')
                require(marker.read_text().split('\n', 2)[-1] == manifest(target), 'Local edits detected')
            try:
                if updating:
                    target.rename(old)
                folder.rename(target)
            except BaseException:
                if old.exists():
                    old.rename(target)
                raise
        print('Checked' if args.dry_run else 'Installed', repo, args.skill, digest)


def route(cmd, real, *argv):
    # Inspect only runner options and the package, never the program's own arguments.
    need_exec = cmd in ('npm','bun')
    options = iter(enumerate(argv))
    for i, arg in options:
        if arg in ('-p','--package'):
            value = next(options, (None,''))[1]
            require(value.split('@')[0] != 'skills', 'Use skill-guard directly')
        elif arg in ('--registry','--prefix','--cwd','--cache','--userconfig','--workspace','-w','--loglevel','--log-level'):
            next(options, None)
        elif arg.startswith('-'):
            allowed = ('-y','--yes','--no','--bun','--quiet','--','--silent','--no-install')
            require(arg in allowed or arg.partition('=')[0] in
                    ('--registry','--prefix','--cwd','--cache','--userconfig','--workspace','--loglevel','--log-level')
                    and '=' in arg, 'Use skill-guard directly')
        elif need_exec and arg in ('exec','x'):
            need_exec = False
        elif not need_exec and arg.split('@')[0] == 'skills':
            return main(argv[i+1:])
        else:
            break
    os.execv(real, [real, *argv])


def main(argv):
    parser = argparse.ArgumentParser(description='Install a reviewed GitHub skill into .agents/skills')
    parser.add_argument('--digest')
    parser.add_argument('action', choices=['add','install','update','check'])
    parser.add_argument('repo', help='owner/repo')
    parser.add_argument('--skill','-s',action='append',required=True,help='upstream skill directory')
    parser.add_argument('-g','--global',dest='global_install',action='store_true')
    parser.add_argument('-y','--yes',action='store_true')
    parser.add_argument('--dry-run',action='store_true')
    args = parser.parse_args(argv)
    require(len(args.skill) == 1, 'Specify one skill at a time')
    args.skill = args.skill[0]
    args.update = args.action == 'update'
    args.dry_run |= args.action == 'check'
    install(args)


if __name__ == '__main__':
    try:
        if sys.argv[1:2] == ['--route']:
            route(*sys.argv[2:])
        else:
            main(sys.argv[1:])
    except (ValueError, OSError, tarfile.TarError, EOFError) as exc:
        sys.exit('Skill guard stopped installation: '+str(exc))

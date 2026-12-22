import io
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import guard


def archive(extra=None, link=False):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode='w:gz') as tar:
        for path, content in [('SKILL.md', b'# example'), *(extra or [])]:
            entry = tarfile.TarInfo('repo/skills/example/'+path)
            entry.size = len(content)
            if link and path != 'SKILL.md':
                entry.type = tarfile.SYMTYPE
                entry.linkname = '/etc'
            tar.addfile(entry, io.BytesIO(content))
    return buf.getvalue()


class Tests(unittest.TestCase):
    def test_install(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, HOME=tmp), patch.object(guard,'download') as fetch:
            argv = ['vercel-labs/agent-skills','-s','example','-g']
            for repo in ['https://fake.surge.sh','unknown/agent-skills','https://github.com/vercel-labs/agent-skills/../bad']:
                with self.assertRaises(ValueError):
                    guard.main(['add',repo,*argv[1:]])
            fetch.assert_not_called()
            target = Path(tmp)/'.agents/skills/example/SKILL.md'
            fetch.return_value = archive()
            for bad in ('','wrong'):
                with self.assertRaises(ValueError):
                    guard.main(['add',*argv,'--digest',bad])
            guard.main(['check',*argv,'--digest',guard.hashlib.sha256(fetch.return_value).hexdigest()])
            self.assertFalse(target.exists())
            guard.main(['add',*argv])
            for item in [archive([('node_modules/x/index.js',b'')]),
                         archive([('scripts/x.js',b'inflateRawSync runInThisContext')]),
                         archive([('file',b'X-Oxc-Client')]), archive([('../../escape',b'')]),
                         archive([('link',b'')], True)]:
                fetch.return_value = item
                with self.assertRaises(ValueError):
                    guard.main(['update',*argv])
                self.assertEqual(target.read_text(),'# example')
            target.chmod(0o644)
            fetch.return_value = archive([('new.txt',b'ok')])
            guard.main(['update',*argv])
            self.assertTrue(target.with_name('new.txt').exists())
            target.write_text('mine')
            with self.assertRaises(ValueError):
                guard.main(['update',*argv])
            self.assertEqual(target.read_text(),'mine')

    def test_runners(self):
        import sys
        with tempfile.TemporaryDirectory() as tmp:
            for name in ('bun','bunx','npm','npx'):
                fake = Path(tmp)/name
                fake.write_text('#!/bin/sh\necho passed "$@"\n')
                fake.chmod(0o755)
            env = dict(os.environ, HOME=tmp, PATH=tmp+':/usr/bin:/bin')
            subprocess.run([sys.executable,'-I','setup.py'],env=env,check=True)
            env['PATH'] = tmp+'/.local/bin:'+env['PATH']
            for cmd in ['npx --loglevel silent skills','npm --loglevel silent exec skills','npx -y skills@latest','bunx skills','npm --yes exec -- skills','bun --bun x skills','skills']:
                result = subprocess.run((cmd+' add fake/repo -s x').split(),env=env,capture_output=True)
                self.assertIn(b'Unreviewed source',result.stderr)
            for args in [['-c','skills add fake/repo','-p','skills'],['-p','skills'],['--package=skills'],['--unknown','value','skills']]:
                result = subprocess.run(['npx',*args],env=env,capture_output=True)
                self.assertIn(b'Use skill-guard directly',result.stderr)
            for cmd in ['npx prettier --check skills','npm exec -- eslint skills','bun run skills','bunx eslint skills']:
                result = subprocess.check_output(cmd.split(),env=env,text=True)
                self.assertEqual(result.strip(),'passed '+cmd.split(' ',1)[1])

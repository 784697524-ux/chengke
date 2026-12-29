"""Run only the administrator-installed copy as the dedicated website account."""
import datetime, fcntl, hashlib, json, os, pathlib, re, shutil, subprocess, sys, tempfile, time
from urllib.parse import quote

P = pathlib.Path
CONTROL = P('/etc/chengke-web')
HOME = P('/var/lib/chengke-web')
WEB = P('/srv/chengke-web')
RELEASES = WEB / 'releases'
CURRENT = WEB / 'current'
REMOTE = 'git@github.com:784697524-ux/chengke.git'
STATE = HOME / 'active.json'
PENDING = HOME / 'pending.json'
sys.path.insert(0, str(CONTROL))
import test_site as site


def need(ok, why):
    if not ok:
        raise RuntimeError(why)


def store(target, value):
    temp = target.with_suffix('.tmp')
    with temp.open('w', encoding='utf8') as f:
        json.dump(value, f, sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    temp.replace(target)


def git(*args, stdout=subprocess.PIPE):
    env = dict(os.environ, GIT_TERMINAL_PROMPT='0',
               GIT_SSH_COMMAND='/usr/bin/ssh -F /dev/null -oIdentitiesOnly=yes -oBatchMode=yes '
               '-oStrictHostKeyChecking=yes -oUserKnownHostsFile=/etc/chengke-web/known_hosts '
               '-oConnectTimeout=12 -oServerAliveInterval=12 -oServerAliveCountMax=3 '
               '-i /var/lib/chengke-web/fetch.key')
    return subprocess.run(['/usr/bin/git', '-C', HOME/'git', '-c', 'pack.threads=1',
                           '-c', 'fetch.fsckObjects=true', *args], stdout=stdout,
                          env=env, timeout=640, check=True).stdout


def fetch():
    git('fetch', '--quiet', '--no-auto-maintenance', '--atomic', '--no-tags', REMOTE,
        '+refs/heads/main:refs/hz/main', '+refs/heads/hz-tested:refs/hz/tested')
    main, tested = git('rev-parse', 'refs/hz/main', 'refs/hz/tested').decode().splitlines()
    need(re.fullmatch('[0-9a-f]{40}', main), 'invalid ref')
    return main if main == tested else None


def manifest(sha):
    files = {}
    for line in git('ls-tree', '-rlz', sha, '--', *site.ENTRY, 'assets/').split(b'\0'):
        if not line:
            continue
        meta, raw = line.split(b'\t', 1)
        mode, kind, oid, size = meta.decode('ascii').split()
        name = raw.decode('utf8')
        need(kind == 'blob' and mode in ('100644', '100755'), 'not a normal file')
        need(0 < int(size) <= 110*1024**2 and re.fullmatch('[0-9a-f]{40}', oid), 'invalid blob')
        need(name in site.ENTRY or (name.startswith('assets/') and
             P(name).suffix.lower() in site.IMAGE | site.VIDEO and
             all(p and not p.startswith('.') for p in name.split('/')) and
             not re.search(r'[\\\x00-\x1f?#%]', name)), 'unexpected release path')
        files[name] = [oid, int(size)]
    need(set(site.ENTRY) <= set(files) and len(files) <= 500, 'release file count')
    need(sum(v[1] for v in files.values()) <= 1200*1024**2, 'oversized release')
    return files


def sha256(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()


def select(sha):
    if not sha:
        CURRENT.unlink(missing_ok=True)
        return
    need(re.fullmatch('[0-9a-f]{40}', sha) and (RELEASES/sha).is_dir(), 'bad release')
    tmp = WEB/'.next'
    tmp.unlink(missing_ok=True)
    tmp.symlink_to('releases/'+sha)
    tmp.replace(CURRENT)


def readback(path, origin, chunk=False):
    url = ('https://yingxu.art/chengke/' if origin else 'http://127.0.0.1:18093/') + quote(path)
    opts = ['--resolve','yingxu.art:443:127.0.0.1'] if origin else []
    if chunk:
        opts += ['--range','0-127','--max-filesize','128']
    return subprocess.check_output(['/usr/bin/curl','-fsS','--max-time','7','--noproxy','*',
                                    *opts,url],timeout=10)


def health(sha, origin):
    location = RELEASES/sha
    for path in ['',site.PAGE,site.DATA,site.SCRIPT]:
        need(readback(path,origin)==(location/(path or site.PAGE)).read_bytes(), 'HTTP page mismatch')
    hero = json.loads((location/site.DATA).read_bytes())['heroVideo']['file']
    with (location/hero).open('rb') as f:
        need(readback(hero,origin,True)==f.read(128),'video range mismatch')


def run():
    init = sys.argv[1:]==['--initial']
    need(init or not sys.argv[1:], 'invalid options')
    state = json.loads(STATE.read_bytes()) if STATE.exists() else {}
    old = state.get('sha')
    if PENDING.exists():
        select(old)
        PENDING.unlink()
    need((not old and not CURRENT.is_symlink()) or (old and CURRENT.is_symlink() and
         os.readlink(CURRENT)=='releases/'+old), 'check current link')
    need(not init or not old, 'initial deployment already completed')
    if (HOME/'pause').exists():
        return 'paused', old
    need(shutil.disk_usage(HOME).free > 2500*1024**2,'check available space')
    rev = fetch()
    if not rev:
        return 'waiting', old
    if rev == old:
        return 'current', old
    if old:
        git('merge-base','--is-ancestor',old,rev)
    files = manifest(rev)
    new = RELEASES/rev
    for p in RELEASES.glob('.build-*'):
        if not p.is_symlink() and p.is_dir():
            shutil.rmtree(p)
    with tempfile.TemporaryDirectory(prefix='.build-',dir=RELEASES) as temp:
        dest = P(temp)
        dest.chmod(0o755)
        for name,(oid,size) in files.items():
            if name==site.SCRIPT:
                continue  # derive the fallback from the online source of truth
            path = dest/name
            path.parent.mkdir(parents=True,exist_ok=True)
            if old and state['files'].get(name)==[oid,size]:
                prior = RELEASES/old/name
                need(prior.is_file() and not prior.is_symlink() and
                     sha256(prior)==state['checksums'][name], 'local release changed')
                os.link(prior,path)
            else:
                with path.open('xb') as f:
                    git('cat-file','blob',oid,stdout=f)
                need(path.stat().st_size==size,'truncated blob')
        need(set(site.prepare(dest))==set(files),'release set mismatch')
        for p in dest.rglob('*'):
            p.chmod(0o755 if p.is_dir() else 0o644)
        checks = {n:sha256(dest/n) for n in files}
        if fetch()!=rev:
            return 'superseded', old
        if new.exists():
            need(not new.is_symlink() and new.parent==RELEASES and rev!=old,'unexpected revision')
            shutil.rmtree(new)
        dest.rename(new)
    store(PENDING,dict(new=rev,previous=old))
    try:
        select(rev)
        health(rev,False)
        if not init:
            health(rev,True)
        store(STATE,dict(sha=rev,previous=old,files=files,checksums=checks))
    except BaseException:
        select(old)
        if old:
            health(old,False)
        raise
    PENDING.unlink()
    for p in RELEASES.iterdir():
        if re.fullmatch('[0-9a-f]{40}',p.name) and p.name not in (rev,old) and not p.is_symlink():
            shutil.rmtree(p)
    return 'applied', rev


def main():
    os.umask(0o077)
    with (HOME/'deploy.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        try:
            status, rev = run()
            result = dict(status=status,sha=rev)
        except Exception as exc:
            result = dict(status='failed',exception=type(exc).__name__)
            raise
        finally:
            result['at']=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
            store(HOME/'result.json',result)
            if result['status']=='applied':
                store(HOME/'last-change.json',result)
            print(json.dumps(result),flush=True)


if __name__ == '__main__':
    main()

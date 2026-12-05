"""Small files kept on a branch of the repository a GitHub Actions job runs in (DIPLO 0.7.2).

A GitHub runner can be taken away in the middle of a long TRICERATOPS job ("The runner has received a shutdown
signal"); everything on its disk goes with it, and a job's cache and artifacts are only saved when the job ends
normally. Files written here survive that: each one is a commit on a separate branch (default `diplo-store`, an
orphan branch that shares no history with the code), made through GitHub's contents API with the job's own token.

Used for two things, both off unless DIPLO_STORE=github:
  - TRICERATOPS checkpoints (vetters._RunSaver): each finished run is saved here too, so a re-run of a lost job on a
    new machine continues from the runs already done;
  - the main machine's star setup for TRICERATOPS helper machines (fanout.py), so every helper uses exactly the same
    star table and field-star list instead of building its own from the archives (5 Dec 2026: two of four helpers
    built a slightly different one and their answers were rightly thrown away).

Nothing here can change a result: a file that cannot be written or read is simply not used, and the caller does the
work itself as before. Commits made with a job's GITHUB_TOKEN start no workflows, so writing here triggers nothing.
Needs `contents: write` for the job. Without a token or a repository (any machine outside GitHub Actions), off.
"""
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

README = ('# diplo-store\n\nWorking files written by DIPLO jobs (tools/transit/ghstore.py): TRICERATOPS checkpoints and '
          'star setups shared with helper machines. Not code, not results. Safe to delete at any time.\n')


class _NoAuthRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None:
            new.remove_header('Authorization')
        return new


class GitHubStore:
    def __init__(self, repo=None, token=None, branch=None, api=None):
        self.repo = repo or os.environ.get('GITHUB_REPOSITORY')
        self.token = token or os.environ.get('GH_TOKEN') or os.environ.get('GITHUB_TOKEN')
        self.branch = branch or os.environ.get('DIPLO_STORE_BRANCH') or 'diplo-store'
        self.api = api or os.environ.get('GITHUB_API_URL', 'https://api.github.com')
        self.opener = urllib.request.build_opener(_NoAuthRedirect())
        self._branch_ok = False

    def ready(self):
        return bool(self.repo and self.token)

    def _call(self, method, path, body=None, accept='application/vnd.github+json'):
        req = urllib.request.Request(self.api + path, method=method,
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={'Authorization': f'Bearer {self.token}', 'Accept': accept,
                                              'X-GitHub-Api-Version': '2022-11-28'})
        with self.opener.open(req, timeout=60) as r:
            return r.read()

    def _url(self, name):
        return f'/repos/{self.repo}/contents/{urllib.parse.quote(name)}'

    def _ensure_branch(self):
        """Make the store branch (an orphan with only a README) if it does not exist yet."""
        if self._branch_ok:
            return
        try:
            self._call('GET', f'/repos/{self.repo}/git/ref/heads/{self.branch}')
        except urllib.error.HTTPError as ex:
            if ex.code != 404:
                raise
            tree = json.loads(self._call('POST', f'/repos/{self.repo}/git/trees', dict(
                tree=[dict(path='README.md', mode='100644', type='blob', content=README)])))['sha']
            commit = json.loads(self._call('POST', f'/repos/{self.repo}/git/commits', dict(
                message='diplo-store: start the branch', tree=tree, parents=[])))['sha']
            try:
                self._call('POST', f'/repos/{self.repo}/git/refs', dict(ref=f'refs/heads/{self.branch}', sha=commit))
            except urllib.error.HTTPError as ex2:
                if ex2.code != 422:                    # 422: another job made it a moment ago
                    raise
        self._branch_ok = True

    def _sha(self, name):
        try:
            d = json.loads(self._call('GET', self._url(name) + f'?ref={urllib.parse.quote(self.branch)}'))
            return d.get('sha')
        except urllib.error.HTTPError as ex:
            if ex.code == 404:
                return None
            raise

    def get(self, name):
        """The file's bytes, or None when it is not there."""
        try:
            return self._call('GET', self._url(name) + f'?ref={urllib.parse.quote(self.branch)}',
                              accept='application/vnd.github.raw+json')
        except urllib.error.HTTPError as ex:
            if ex.code == 404:
                return None
            raise

    def put(self, name, data, message=None):
        """Write the file (a new commit on the store branch); a few tries when another job moved the branch."""
        self._ensure_branch()
        content = base64.b64encode(data).decode()
        for k in range(4):
            body = dict(message=message or f'diplo-store: {name}', content=content, branch=self.branch)
            sha = self._sha(name)
            if sha:
                body['sha'] = sha
            try:
                self._call('PUT', self._url(name), body)
                return True
            except urllib.error.HTTPError as ex:
                if ex.code not in (409, 422) or k == 3:   # 409/422: the file or branch changed under us; try again
                    raise
                time.sleep(1 + 2 * k)
        return False


def backend():
    """The store named by DIPLO_STORE ('github'), or None. Never raises."""
    if os.environ.get('DIPLO_STORE', '').strip().lower() != 'github':
        return None
    st = GitHubStore()
    return st if st.ready() else None


def safe_get(store, name):
    """store.get, or None on any failure (said once on stderr): a missing file only means the work is done here."""
    if store is None:
        return None
    try:
        return store.get(name)
    except Exception as ex:
        print(f'diplo-store: could not read {name} ({type(ex).__name__}: {ex})', file=sys.stderr)
        return None


def safe_put(store, name, data):
    if store is None:
        return False
    try:
        return store.put(name, data)
    except Exception as ex:
        print(f'diplo-store: could not write {name} ({type(ex).__name__}: {ex})', file=sys.stderr)
        return False

"""The PyPI page stays right for every release (6 Dec 2026).

PyPI shows the file named by pyproject.toml `readme`, frozen at the moment a version is published. It used to open
with "0.1.0rc2 is a release candidate" long after DIPLO had official releases. These checks run on every release
pull request, so a stale page stops the release instead of shipping:

- no DIPLO version number or release status on the page (the version lives in the changelog and `pip show diplo`);
- every link is a full https:// link (PyPI cannot follow links relative to this repository);
- the install line matches the README's, and does not ask pip for test builds (--pre);
- the page is shipped in the source package, so the build can find it.
"""
import pathlib
import re
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[1]
PYPROJECT = tomllib.loads((ROOT / 'pyproject.toml').read_text())
PAGE_NAME = PYPROJECT['project']['readme']
PAGE = (ROOT / PAGE_NAME).read_text()
README = (ROOT / 'README.md').read_text()

# Version and status wording that goes stale with the next release. Other packages' versions (Python 3.13,
# numpy 2, TRICERATOPS 1.1, pytransit 2.2) are two-part and not DIPLO's, so they are allowed.
STALE = [
    (r'\b\d+\.\d+\.\d+(?:-?rc\d+)?\b', 'a three-part version number'),
    (r'\b0\.\d+\b', 'a 0.x version number'),
    (r'\brc\d+\b', 'a release-candidate number'),
    (r'release candidate', 'release status'),
    (r'\b(?:latest|current|newest) (?:release|version) is\b', 'release status'),
]


def _body(text):
    """The page without HTML comments (the note to editors at the top is not shown on PyPI)."""
    return re.sub(r'<!--.*?-->', '', text, flags=re.S)


def test_page_has_no_version_or_release_status():
    body = _body(PAGE)
    found = [f'{why}: {m.group(0)!r}' for pat, why in STALE for m in re.finditer(pat, body, re.I)]
    assert not found, (f'{PAGE_NAME} is the PyPI page and must not name a DIPLO version or release status, '
                       f'which go stale with the next release: {found}')


def test_page_links_are_absolute():
    body = _body(PAGE)
    targets = re.findall(r'\]\(([^)\s]+)', body) + re.findall(r'''(?:src|href|srcset)=["']([^"']+)''', body)
    relative = [t for t in targets if not t.startswith(('https://', 'http://', 'mailto:'))]
    assert not relative, f'{PAGE_NAME} is shown on PyPI, which cannot follow relative links: {relative}'


def _pip_installs(text):
    return {re.sub(r'\s+', ' ', m.strip()) for m in re.findall(r'^\s*(pip install [^#\n]+)', text, re.M)}


def test_install_line_matches_readme_and_skips_test_builds():
    page, readme = _pip_installs(_body(PAGE)), _pip_installs(README)
    assert page, f'{PAGE_NAME} has no pip install line'
    assert page <= readme, f'install lines differ between {PAGE_NAME} {sorted(page)} and README.md {sorted(readme)}'
    assert not any('--pre' in line for line in page | readme), \
        'below 1.0 every release is official; --pre would install test builds'


def test_page_is_in_the_source_package():
    sdist = PYPROJECT['tool']['hatch']['build']['targets']['sdist']['only-include']
    assert PAGE_NAME in sdist


def test_stale_page_is_caught():
    """Go-red: the old opening line fails the check."""
    old = '**0.1.0rc2 is a release candidate (29 Nov 2026): a test release.** See [GUIDE.md](GUIDE.md).'
    assert any(re.search(pat, old, re.I) for pat, _ in STALE)
    assert re.findall(r'\]\(([^)\s]+)', old) == ['GUIDE.md']

#!/usr/bin/env python3
"""Content Security Policy fingerprints for the single-file app (security release 0.15.0).

The page carries a policy that only lets its own inline <script> run, identified by the
SHA-256 of its exact text. Any edit to the script changes that fingerprint, so every build
fills it in (tools/build.py calls fill()), and `--check` confirms a built file is in step:

  python3 tools/csp.py --check index.html dev/index.html
"""
import base64, hashlib, pathlib, re, sys

PLACEHOLDER = "'sha256-SCRIPT_HASHES'"
SCRIPT_RE = re.compile(r'<script>(.*?)</script>', re.S)
CSP_RE = re.compile(r'<meta http-equiv="Content-Security-Policy" content="([^"]*)">')


def hashes(html):
    return [f"'sha256-{base64.b64encode(hashlib.sha256(m.group(1).encode('utf-8')).digest()).decode()}'" for m in SCRIPT_RE.finditer(html)]


def fill(html):
    if html.count(PLACEHOLDER) != 1:
        sys.exit('csp: expected exactly one ' + PLACEHOLDER + ' in the policy')
    return html.replace(PLACEHOLDER, ' '.join(hashes(html)))


def check(html):
    m = CSP_RE.search(html)
    if not m:
        return 'no Content-Security-Policy meta tag'
    want = hashes(html)
    got = re.findall(r"'sha256-[A-Za-z0-9+/=]+'", m.group(1))
    if sorted(got) != sorted(want):
        return f'fingerprints out of step: policy has {got}, scripts are {want}'
    if "'unsafe-inline'" in m.group(1).split('script-src', 1)[1].split(';', 1)[0] or 'unsafe-eval' in m.group(1):
        return 'script-src must not allow unsafe-inline or unsafe-eval'
    return None


if __name__ == '__main__':
    if len(sys.argv) > 2 and sys.argv[1] == '--check':
        bad = [(f, e) for f in sys.argv[2:] if (e := check(pathlib.Path(f).read_text(encoding='utf-8')))]
        for f, e in bad:
            print(f'{f}: {e}')
        sys.exit(1 if bad else 0)
    print(__doc__)

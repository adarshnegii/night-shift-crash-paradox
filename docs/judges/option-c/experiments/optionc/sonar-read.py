"""Instrument only transport errors; use the exact published policy unchanged."""
import json
import runpy
import subprocess
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit

gate = runpy.run_path(sys.argv[1])
use_gh = '--github-readonly-gh' in sys.argv[3:]
errors = []
def read(uri):
    try:
        return gate['readonly'](uri, use_gh)
    except (HTTPError, URLError, OSError, subprocess.SubprocessError) as e:
        p = urlsplit(uri)
        item = {'host': p.hostname, 'route': p.path, 'error': type(e).__name__}
        if isinstance(e, HTTPError):
            item['httpStatus'] = e.code
            for name in ('x-ratelimit-remaining','x-ratelimit-reset','retry-after'):
                value = e.headers.get(name,'')
                if value.isascii() and value.isdigit():
                    item[name] = int(value)
        if isinstance(e, subprocess.CalledProcessError):
            item['exitCode'] = e.returncode
        errors.append(item)
        raise

result = gate['evaluate'](4,sys.argv[2],read)
result['transport'] = 'GitHub CLI read-only GET + Sonar HTTPS' if use_gh else 'anonymous HTTPS'
result['transport_errors'] = sorted(errors,key=lambda row:(row['host'],row['route'],row['error']))
if result['decision'] != 'REVIEW' and any(e.get('x-ratelimit-remaining') == 0 for e in errors):
    result['next_action'] = 'Use the existing authenticated GitHub CLI GET route, or wait for the GitHub quota reset. Do not promote archived data.'
print(json.dumps(result))
raise SystemExit(0 if result['decision']=='REVIEW' else 2)

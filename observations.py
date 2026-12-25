"""Shared input contract for this independent publication package."""
from datetime import datetime
import json
from pathlib import Path
from urllib.parse import urlsplit

MAX_BYTES = 2 * 1024 * 1024


def valid_url(value):
    if not isinstance(value, str) or any(c in value for c in '\r\n\t'):
        raise ValueError('source URL must be a string without control characters')
    p = urlsplit(value)
    if p.scheme not in {'http', 'https'} or not p.hostname or p.username is not None or p.password is not None:
        raise ValueError('use an HTTP(S) source URL without embedded credentials')
    return value


def valid_time(value):
    if not isinstance(value, str):
        raise ValueError('captured_at must be an ISO timestamp')
    if datetime.fromisoformat(value.replace('Z', '+00:00')).tzinfo is None:
        raise ValueError('captured_at must contain a timezone')
    return value


def load(path, expected_format):
    path = Path(path).resolve()
    if path.stat().st_size > MAX_BYTES:
        raise ValueError('manifest exceeds 2 MiB')
    manifest = json.loads(path.read_text(encoding='utf-8'))
    if manifest.get('mode') not in {'demo', 'capture', 'manual'}:
        raise ValueError('manifest mode must be demo, capture or manual')
    pages = manifest.get('pages')
    if not isinstance(pages, list) or not 1 <= len(pages) <= 20:
        raise ValueError('manifest needs 1 to 20 observations')
    good, gaps = [], []
    for index, page in enumerate(pages, 1):
        source = valid_url(page['source_url'])
        captured = valid_time(page['captured_at'])
        record = {'observation':index, 'source_url':source, 'captured_at':captured}
        status = page.get('http_status')
        if not (page.get('status')=='completed' and page.get('success') is True and type(status) is int
                and 200 <= status < 300 and page.get('truncated') is False):
            gaps.append(dict(record,reason='unaccepted_observation'));continue
        if page.get('format') != expected_format or not isinstance(page.get('path'),str):
            gaps.append(dict(record,reason='missing_or_wrong_format'));continue
        target = (path.parent / page['path']).resolve()
        target.relative_to(path.parent)
        if target.stat().st_size > MAX_BYTES:
            gaps.append(dict(record,reason='content_too_large'));continue
        with target.open(encoding='utf-8',newline='') as stream:
            text=stream.read()
        if not text.strip():
            gaps.append(dict(record,reason='empty_content'));continue
        good.append(dict(record,text=text,path=page['path']))
    return manifest['mode'], good, gaps

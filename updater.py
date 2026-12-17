# updater.py
"""Проверка обновлений приложения через GitHub Releases."""
import re

import requests

from version import APP_VERSION

GITHUB_REPO = 'Sanya2509kor/foodsafe-desktop-32x'
GITHUB_API_URL = f'https://api.github.com/repos/{GITHUB_REPO}/releases/latest'
GITHUB_RELEASES_URL = f'https://github.com/{GITHUB_REPO}/releases'
REQUEST_TIMEOUT = 10


def parse_version(value) -> tuple:
    """'v1.2.3' -> (1, 2, 3). Возвращает () если версия не распознана."""
    if not value:
        return ()
    m = re.search(r'(\d+(?:\.\d+)*)', str(value))
    if not m:
        return ()
    parts = m.group(1).split('.')[:4]
    return tuple(int(p) for p in parts)


def is_newer(latest, current) -> bool:
    a = parse_version(latest)
    b = parse_version(current)
    if not a or not b:
        return False
    n = max(len(a), len(b), 3)
    a = a + (0,) * (n - len(a))
    b = b + (0,) * (n - len(b))
    return a > b


def check_for_update(timeout=REQUEST_TIMEOUT) -> dict:
    """Возвращает информацию о последнем релизе GitHub.

    Если релизов ещё нет (404) — возвращает available=False.
    Сетевые ошибки пробрасываются как requests.RequestException.
    """
    headers = {
        'Accept': 'application/vnd.github+json',
        'User-Agent': f'FoodSafe/{APP_VERSION}',
    }
    resp = requests.get(GITHUB_API_URL, headers=headers, timeout=timeout)
    if resp.status_code == 404:
        return {
            'available': False,
            'version': '',
            'tag': '',
            'name': '',
            'notes': '',
            'url': GITHUB_RELEASES_URL,
            'published_at': '',
            'assets': [],
        }
    resp.raise_for_status()
    data = resp.json()
    if not isinstance(data, dict):
        raise ValueError('Некорректный ответ GitHub')

    tag = str(data.get('tag_name') or data.get('name') or '').strip()
    parsed = parse_version(tag)
    version = '.'.join(str(p) for p in parsed) if parsed else tag

    assets = []
    raw_assets = data.get('assets')
    if isinstance(raw_assets, list):
        for a in raw_assets:
            if not isinstance(a, dict):
                continue
            assets.append({
                'name': a.get('name') or '',
                'url': a.get('browser_download_url') or '',
                'size': a.get('size') or 0,
            })

    return {
        'available': is_newer(tag, APP_VERSION),
        'version': version,
        'tag': tag,
        'name': data.get('name') or '',
        'notes': data.get('body') or '',
        'url': data.get('html_url') or GITHUB_RELEASES_URL,
        'published_at': data.get('published_at') or '',
        'assets': assets,
    }

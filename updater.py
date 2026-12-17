# updater.py
"""Проверка обновлений и автоматическая установка через GitHub Releases."""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import requests

from version import APP_VERSION

GITHUB_REPO = 'Sanya2509kor/foodsafe-desktop-32x'
GITHUB_API_URL = f'https://api.github.com/repos/{GITHUB_REPO}/releases/latest'
GITHUB_RELEASES_URL = f'https://github.com/{GITHUB_REPO}/releases'
REQUEST_TIMEOUT = 10

UPDATE_TEMP_PREFIX = 'foodsafe_update_'
UPDATE_EXE_NAME = 'FoodSafe.exe'


class UpdateError(Exception):
    """Ошибка скачивания/подготовки обновления."""


class UpdateCancelled(Exception):
    """Пользователь отменил загрузку обновления."""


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
                'digest': a.get('digest') or '',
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


# ---------- Автоматическая установка обновления ----------

def is_self_update_supported() -> bool:
    """Автоустановка работает только у собранного exe под Windows."""
    return sys.platform == 'win32' and bool(getattr(sys, 'frozen', False))


def select_update_asset(info) -> dict:
    """Выбирает архив с Windows-сборкой среди файлов релиза."""
    best = None
    best_score = -1
    for asset in (info or {}).get('assets') or []:
        name = (asset.get('name') or '').lower()
        url = asset.get('url') or ''
        if not url or not name.endswith('.zip'):
            continue
        score = 0
        if 'win' in name:
            score += 2
        if 'foodsafe' in name:
            score += 1
        if score > best_score:
            best, best_score = asset, score
    return best


def download_asset(asset, dest_path, progress_cb=None, should_cancel=None,
                   timeout=60):
    """Скачивает файл обновления во временный .part, проверяет целостность."""
    url = (asset or {}).get('url')
    if not url:
        raise UpdateError('Не указана ссылка на файл обновления.')

    dest = Path(dest_path)
    part = Path(str(dest) + '.part')
    headers = {
        'User-Agent': f'FoodSafe/{APP_VERSION}',
        'Accept': 'application/octet-stream',
    }
    try:
        with requests.get(url, headers=headers, stream=True,
                          timeout=(15, timeout)) as resp:
            resp.raise_for_status()
            total = int(resp.headers.get('Content-Length')
                        or (asset or {}).get('size') or 0)
            done = 0
            hasher = hashlib.sha256()
            with open(part, 'wb') as fp:
                for chunk in resp.iter_content(chunk_size=64 * 1024):
                    if should_cancel and should_cancel():
                        raise UpdateCancelled()
                    if not chunk:
                        continue
                    fp.write(chunk)
                    hasher.update(chunk)
                    done += len(chunk)
                    if progress_cb:
                        progress_cb(done, total)

            digest = ((asset or {}).get('digest') or '').strip()
            if digest.lower().startswith('sha256:'):
                expected = digest.split(':', 1)[1].strip().lower()
                if hasher.hexdigest().lower() != expected:
                    raise UpdateError(
                        'Файл обновления повреждён: не совпала контрольная сумма.')
            if total and done != total:
                raise UpdateError(
                    'Файл обновления скачался не полностью. Попробуйте ещё раз.')
        os.replace(str(part), str(dest))
    except Exception:
        try:
            part.unlink()
        except OSError:
            pass
        raise


def _safe_extract_zip(zip_path, dest_dir):
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    dest_resolved = dest.resolve()
    with zipfile.ZipFile(zip_path) as zf:
        bad = zf.testzip()
        if bad is not None:
            raise UpdateError(f'Архив обновления повреждён: {bad}')
        for info in zf.infolist():
            target = (dest / info.filename).resolve()
            try:
                target.relative_to(dest_resolved)
            except ValueError:
                raise UpdateError(
                    'Архив обновления содержит недопустимые пути.')
            zf.extract(info, dest)


def find_app_source(extract_dir):
    """Находит папку со сборкой (FoodSafe.exe) в распакованном архиве."""
    root = Path(extract_dir)
    candidates = [p for p in root.rglob(UPDATE_EXE_NAME) if p.is_file()]
    if not candidates:
        return None

    def score(path):
        parent = path.parent
        depth = len(parent.relative_to(root).parts)
        s = 0
        if (parent / '_internal').is_dir():
            s += 10
        if depth == 0:
            s += 1
        return (s, -depth)

    best = max(candidates, key=score)
    return best.parent


def prepare_update(info, progress_cb=None, status_cb=None, should_cancel=None):
    """Скачивает и распаковывает обновление.

    Возвращает (work_dir, source_dir). work_dir удаляется при ошибке/отмене.
    """
    asset = select_update_asset(info)
    if asset is None:
        raise UpdateError('В релизе нет архива обновления для Windows.')

    work_dir = Path(tempfile.mkdtemp(prefix=UPDATE_TEMP_PREFIX))
    try:
        if status_cb:
            status_cb('Скачивание обновления…')
        archive = work_dir / (Path(asset.get('name') or 'update.zip').name)
        download_asset(asset, archive, progress_cb=progress_cb,
                       should_cancel=should_cancel)
        if should_cancel and should_cancel():
            raise UpdateCancelled()
        if status_cb:
            status_cb('Распаковка обновления…')
        extract_dir = work_dir / 'extracted'
        _safe_extract_zip(archive, extract_dir)
        if should_cancel and should_cancel():
            raise UpdateCancelled()
        source_dir = find_app_source(extract_dir)
        if source_dir is None:
            raise UpdateError(
                'В архиве обновления не найден FoodSafe.exe.')
        try:
            archive.unlink()
        except OSError:
            pass
        return work_dir, source_dir
    except Exception:
        shutil.rmtree(str(work_dir), ignore_errors=True)
        raise


def _ps_quote(value) -> str:
    """Строка для одинарных кавычек PowerShell."""
    return "'" + str(value).replace("'", "''") + "'"


def build_update_script(source_dir, target_dir, parent_pid,
                        exe_name=UPDATE_EXE_NAME) -> str:
    """Текст PowerShell-скрипта, который заменит файлы и перезапустит app."""
    return f"""$ErrorActionPreference = 'Stop'
$parentPid = {int(parent_pid)}
$source = {_ps_quote(source_dir)}
$target = {_ps_quote(target_dir)}
$exeName = {_ps_quote(exe_name)}
$logFile = Join-Path $target 'data\\logs\\update.log'

function Write-Log([string]$msg) {{
    try {{
        $dir = Split-Path -Parent $logFile
        if (-not (Test-Path -LiteralPath $dir)) {{
            New-Item -ItemType Directory -Path $dir -Force | Out-Null
        }}
        $line = '[{{0}}] {{1}}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $msg
        Add-Content -LiteralPath $logFile -Value $line -Encoding UTF8
    }} catch {{ }}
}}

Write-Log "Updater started: pid=$parentPid"
Write-Log "source=$source"
Write-Log "target=$target"

# Ждём завершения приложения, чтобы освободить файлы
$deadline = (Get-Date).AddSeconds(60)
while ((Get-Process -Id $parentPid -ErrorAction SilentlyContinue) -and ((Get-Date) -lt $deadline)) {{
    Start-Sleep -Milliseconds 250
}}
Start-Sleep -Milliseconds 500

$ok = $false
for ($attempt = 1; $attempt -le 6; $attempt++) {{
    try {{
        $items = Get-ChildItem -LiteralPath $source -Force
        foreach ($item in $items) {{
            if ($item.Name -ieq 'data') {{ continue }}
            $dest = Join-Path $target $item.Name
            if ($item.PSIsContainer) {{
                if (Test-Path -LiteralPath $dest) {{
                    Remove-Item -LiteralPath $dest -Recurse -Force -ErrorAction Stop
                }}
                Copy-Item -LiteralPath $item.FullName -Destination $dest -Recurse -Force -ErrorAction Stop
            }} else {{
                Copy-Item -LiteralPath $item.FullName -Destination $dest -Force -ErrorAction Stop
            }}
        }}
        $ok = $true
        Write-Log "Files copied OK (attempt $attempt)"
        break
    }} catch {{
        Write-Log ("Copy attempt {{0}} failed: {{1}}" -f $attempt, $_.Exception.Message)
        Start-Sleep -Milliseconds 800
    }}
}}

# Удаляем временную папку с распакованным обновлением (только нашу,
# созданную prepare_update, и никогда не трогаем папку приложения)
try {{
    $work = [System.IO.Path]::GetFullPath((Split-Path -Parent $PSCommandPath))
    $tempRoot = [System.IO.Path]::GetFullPath($env:TEMP).TrimEnd('\\') + '\\'
    $workLeaf = Split-Path -Leaf $work
    $targetFull = [System.IO.Path]::GetFullPath($target).TrimEnd('\\')
    $insideTarget = ($targetFull + '\\').StartsWith($work.TrimEnd('\\') + '\\', [System.StringComparison]::OrdinalIgnoreCase)
    if ($workLeaf.StartsWith('{UPDATE_TEMP_PREFIX}', [System.StringComparison]::OrdinalIgnoreCase) -and
        $work.StartsWith($tempRoot, [System.StringComparison]::OrdinalIgnoreCase) -and
        -not $insideTarget -and
        -not ($work.TrimEnd('\\') -ieq $targetFull)) {{
        Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue
    }} else {{
        Write-Log "Skipped temp cleanup: $work"
    }}
}} catch {{ }}

$exe = Join-Path $target $exeName
if (Test-Path -LiteralPath $exe) {{
    try {{
        Start-Process -FilePath $exe -WorkingDirectory $target
        Write-Log "App restarted (ok=$ok)"
    }} catch {{
        Write-Log ("Failed to start app: " + $_.Exception.Message)
    }}
}} else {{
    Write-Log "Executable not found: $exe"
}}
"""


def launch_update_installer(work_dir, source_dir, target_dir=None,
                            parent_pid=None):
    """Запускает отдельный скрипт, который после выхода приложения заменит
    файлы и снова запустит FoodSafe.exe."""
    if sys.platform != 'win32':
        raise UpdateError(
            'Автоматическая установка поддерживается только в Windows.')
    target = (Path(target_dir) if target_dir
              else Path(sys.executable).resolve().parent)
    if not (target / UPDATE_EXE_NAME).is_file():
        raise UpdateError(
            f'В папке приложения не найден {UPDATE_EXE_NAME}.')

    if parent_pid is None:
        parent_pid = os.getpid()

    script_path = Path(work_dir) / 'apply_update.ps1'
    script_path.write_text(
        build_update_script(source_dir, target, parent_pid),
        encoding='utf-8-sig',
    )

    system_root = os.environ.get('SystemRoot') or r'C:\Windows'
    powershell = Path(system_root) / 'System32' / 'WindowsPowerShell' / 'v1.0' / 'powershell.exe'
    if not powershell.is_file():
        powershell = 'powershell.exe'

    cmd = [
        str(powershell),
        '-NoProfile', '-NonInteractive',
        '-ExecutionPolicy', 'Bypass',
        '-WindowStyle', 'Hidden',
        '-File', str(script_path),
    ]
    # CREATE_NO_WINDOW скрывает консоль PowerShell (DETACHED_PROCESS с
    # powershell.exe, наоборот, завершает его сразу без выполнения скрипта).
    creationflags = (getattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000)
                     | getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0x00000200))
    subprocess.Popen(
        cmd,
        creationflags=creationflags,
        close_fds=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return True


def cleanup_update_temp(max_age_seconds=24 * 3600):
    """Удаляет старые временные папки обновлений."""
    try:
        temp = Path(tempfile.gettempdir())
        now = time.time()
        for path in temp.glob(UPDATE_TEMP_PREFIX + '*'):
            try:
                if (path.is_dir()
                        and now - path.stat().st_mtime > max_age_seconds):
                    shutil.rmtree(str(path), ignore_errors=True)
            except OSError:
                pass
    except Exception:
        pass

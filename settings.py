# settings.py
import json
import logging
import os
from paths import config_file
from label_sizes import LABEL_SIZES, DEFAULT_SIZE_KEY

log = logging.getLogger(__name__)

SCALE_VALUES = {
    'normal': 1.0,
    'large':  1.25,
    'xlarge': 1.5,
}

DEFAULTS = {
    'api_url': 'https://markirovki24.ru',
    'api_key': '',
    'printer_name': '',
    'label_width_mm': 58,
    'label_height_mm': 60,
    'label_size': '58x60',
    'auto_sync_on_start': False,
    'auto_sync_minutes': 0,
    'selected_employee': {},
    'categories_visible': True,
    'theme': 'light',
    'print_delay_ms': 300,   # пауза между этикетками, миллисекунды
    'ui_scale': 'normal',    # 'normal' | 'large' | 'xlarge'
    'remote_print_enabled': True,
    'check_updates_on_start': True,
    'last_update_check': 0,
    'ignored_update_version': '',
    'label_templates': {},
}


def load_config():
    f = config_file()
    if f.exists():
        try:
            data = json.loads(f.read_text(encoding='utf-8'))
            if isinstance(data, dict):
                return {**DEFAULTS, **data}
            raise ValueError('config root is not an object')
        except Exception as e:
            log.warning('Не удалось прочитать конфиг %s: %s', f, e)
            # Сохраняем копию повреждённого файла, чтобы не потерять данные
            try:
                backup = f.with_name(f.name + '.corrupt')
                backup.write_bytes(f.read_bytes())
            except OSError:
                pass
    return dict(DEFAULTS)


def save_config(cfg):
    """Атомарная запись конфига: tmp-файл + os.replace."""
    target = config_file()
    tmp = target.with_name(target.name + '.tmp')
    text = json.dumps(cfg, ensure_ascii=False, indent=2)
    try:
        with open(tmp, 'w', encoding='utf-8') as fp:
            fp.write(text)
            fp.flush()
            os.fsync(fp.fileno())
        os.replace(str(tmp), str(target))
    except Exception:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass
        raise


def get_selected_employee(establishment_id):
    cfg = load_config()
    return cfg.get('selected_employee', {}).get(str(establishment_id))


def set_selected_employee(establishment_id, employee_id):
    cfg = load_config()
    sel = cfg.get('selected_employee', {})
    if employee_id is None:
        sel.pop(str(establishment_id), None)
    else:
        sel[str(establishment_id)] = employee_id
    cfg['selected_employee'] = sel
    save_config(cfg)


def apply_label_size(cfg, key: str):
    """Проставляет размер этикетки в конфиг (cfg изменяется на месте)."""
    if key not in LABEL_SIZES:
        key = DEFAULT_SIZE_KEY
    size = LABEL_SIZES[key]
    cfg['label_size'] = key
    cfg['label_width_mm'] = size['width_mm']
    cfg['label_height_mm'] = size['height_mm']
    return cfg


def get_label_size_key() -> str:
    cfg = load_config()
    return cfg.get('label_size', DEFAULT_SIZE_KEY)


def set_label_size_key(key: str):
    cfg = load_config()
    apply_label_size(cfg, key)
    save_config(cfg)


def get_ui_scale(cfg) -> float:
    return SCALE_VALUES.get(cfg.get('ui_scale', 'normal'), 1.0)

# label_templates.py
"""Настраиваемые шаблоны этикеток.

Шаблон — список элементов с координатами в миллиметрах.
Элемент kind='text' содержит текст с подстановками {name}, {print_time_str},
{expiration_time_str}, {storage_temperature}, {storage_period_text}, {marked_by}.
Элемент kind='line' — горизонтальная линия от x до x+w на высоте y.
"""
import re
from datetime import datetime, timedelta

from label_sizes import LABEL_SIZES, DEFAULT_SIZE_KEY, get_size

PLACEHOLDER_RE = re.compile(r'\{([A-Za-z0-9_]+)\}')

ALIGN_VALUES = ('left', 'center', 'right')

DEFAULT_TITLES = {
    'name': 'Название',
    'date_label': 'Подпись даты',
    'date_value': 'Дата маркировки',
    'line1': 'Линия 1',
    'temp_label': 'Подпись температуры',
    'temp_value': 'Температура',
    'period_label': 'Подпись срока',
    'period_value': 'Срок хранения',
    'line2': 'Линия 2',
    'goden_label': 'Подпись «Годен до»',
    'exp_value': 'Годен до',
    'footer': 'Маркировал',
}

PLACEHOLDERS = [
    ('{name}', 'Название'),
    ('{print_time_str}', 'Дата и время маркировки'),
    ('{expiration_time_str}', 'Годен до'),
    ('{storage_temperature}', 'Температура хранения'),
    ('{storage_period_text}', 'Срок хранения'),
    ('{marked_by}', 'Сотрудник'),
]


def _clamp(value, lo, hi, default):
    try:
        v = float(value)
    except (TypeError, ValueError):
        return default
    if v != v:  # NaN
        return default
    return max(lo, min(hi, v))


def _text_element(el_id, x, y, w, h, text, font_mm, min_font_mm,
                  align='left', bold=True, fit=True, uppercase=False,
                  hide_if_empty=False, enabled=True):
    return {
        'id': el_id,
        'kind': 'text',
        'enabled': enabled,
        'text': text,
        'x': round(float(x), 3),
        'y': round(float(y), 3),
        'w': round(float(w), 3),
        'h': round(float(h), 3),
        'font_mm': round(float(font_mm), 3),
        'min_font_mm': round(float(min_font_mm), 3),
        'fit': bool(fit),
        'bold': bool(bold),
        'align': align,
        'uppercase': bool(uppercase),
        'hide_if_empty': bool(hide_if_empty),
    }


def _line_element(el_id, x, y, w, enabled=True):
    return {
        'id': el_id,
        'kind': 'line',
        'enabled': bool(enabled),
        'x': round(float(x), 3),
        'y': round(float(y), 3),
        'w': round(float(w), 3),
    }


def default_template(size_key: str) -> dict:
    """Стандартный шаблон, повторяющий прежний вид этикетки."""
    cfg = get_size(size_key)
    W = cfg['width_mm']
    H = cfg['height_mm']
    L = cfg['layout']
    F = cfg['fonts']

    left = 2.0
    width = W - 4.0
    right = W - 2.0
    row_value_w = round(width * 0.55, 3)  # как было: 55% ширины под значение
    row_value_x = round(right - row_value_w, 3)

    els = []
    y = L['top_pad']

    els.append(_text_element(
        'name', left, y, width, L['name_h'], '{name}',
        F['name_max_mm'], F['name_min_mm'],
        align='center', bold=True, uppercase=True))

    y += L['name_h'] + L['name_gap']
    els.append(_text_element(
        'date_label', left, y, width, L['date_label_h'],
        'Дата и время маркировки:', F['label_mm'], F['label_mm'],
        align='left', bold=True, fit=False))

    y += L['date_label_h']
    els.append(_text_element(
        'date_value', left, y, width, L['date_value_h'], '{print_time_str}',
        F['value_mm'], F['value_min_mm'], align='center', bold=True))

    y += L['date_value_h']
    els.append(_line_element('line1', left, y, width))
    y += L['line_gap_after']

    els.append(_text_element(
        'temp_label', left, y, width * 0.5, L['row_h'],
        'Темп. хранения:', F['label_mm'], F['label_mm'],
        align='left', bold=True, fit=False))
    els.append(_text_element(
        'temp_value', row_value_x, y, row_value_w, L['row_h'],
        '{storage_temperature}', F['value_mm'], F['value_min_mm'],
        align='right', bold=True))

    y += L['row_h']
    els.append(_text_element(
        'period_label', left, y, width * 0.5, L['row_h'],
        'Срок хранения:', F['label_mm'], F['label_mm'],
        align='left', bold=True, fit=False))
    els.append(_text_element(
        'period_value', row_value_x, y, row_value_w, L['row_h'],
        '{storage_period_text}', F['value_mm'], F['value_min_mm'],
        align='right', bold=True))

    y += L['row_h']
    els.append(_line_element('line2', left, y, width))
    y += L['line_gap_after']

    els.append(_text_element(
        'goden_label', left, y, width, L['goden_label_h'],
        'Годен до:', F['goden_mm'], F['goden_mm'],
        align='left', bold=True, fit=False))

    y += L['goden_label_h']
    els.append(_text_element(
        'exp_value', left, y, width, L['exp_value_h'],
        '{expiration_time_str}', F['value_mm'], F['value_min_mm'],
        align='center', bold=True))

    y += L['exp_value_h']
    els.append(_text_element(
        'footer', left, y, width, L['footer_h'],
        'Маркировал: {marked_by}', F['footer_mm'], 2.0,
        align='center', bold=True, hide_if_empty=True))

    return {'elements': els}


def normalize_element(raw, size_key: str, index: int = 0) -> dict:
    cfg = get_size(size_key)
    W = cfg['width_mm']
    H = cfg['height_mm']

    kind = raw.get('kind', 'text')
    if kind not in ('text', 'line'):
        kind = 'text'

    el_id = str(raw.get('id') or f'el{index + 1}')[:64]
    enabled = bool(raw.get('enabled', True))
    x = round(_clamp(raw.get('x'), 0, W, 0), 3)
    y = round(_clamp(raw.get('y'), 0, H, 0), 3)
    w = round(_clamp(raw.get('w'), 0.5, W, W), 3)

    if kind == 'line':
        return {
            'id': el_id,
            'kind': 'line',
            'enabled': enabled,
            'x': x,
            'y': y,
            'w': w,
        }

    h = round(_clamp(raw.get('h'), 0.5, H, 5.0), 3)
    font_mm = round(_clamp(raw.get('font_mm'), 0.5, 30.0, 3.0), 3)
    min_font_mm = round(
        _clamp(raw.get('min_font_mm'), 0.5, font_mm, min(1.5, font_mm)), 3)
    align = raw.get('align', 'center')
    if align not in ALIGN_VALUES:
        align = 'center'
    text = raw.get('text', '')
    if not isinstance(text, str):
        text = str(text)
    return {
        'id': el_id,
        'kind': 'text',
        'enabled': enabled,
        'text': text[:500],
        'x': x,
        'y': y,
        'w': w,
        'h': h,
        'font_mm': font_mm,
        'min_font_mm': min_font_mm,
        'fit': bool(raw.get('fit', True)),
        'bold': bool(raw.get('bold', True)),
        'align': align,
        'uppercase': bool(raw.get('uppercase', False)),
        'hide_if_empty': bool(raw.get('hide_if_empty', False)),
    }


def normalize_template(template, size_key: str) -> dict:
    if size_key not in LABEL_SIZES:
        size_key = DEFAULT_SIZE_KEY
    if not isinstance(template, dict):
        return default_template(size_key)
    raw_elements = template.get('elements')
    if not isinstance(raw_elements, list):
        return default_template(size_key)

    elements = []
    used_ids = set()
    for i, raw in enumerate(raw_elements):
        if not isinstance(raw, dict):
            continue
        el = normalize_element(raw, size_key, i)
        base = el['id']
        suffix = 2
        while el['id'] in used_ids:
            el['id'] = f'{base}_{suffix}'
            suffix += 1
        used_ids.add(el['id'])
        elements.append(el)
    return {'elements': elements}


def clean_templates(templates) -> dict:
    """Нормализует шаблоны и убирает те, что совпадают со стандартными."""
    result = {}
    if not isinstance(templates, dict):
        return result
    for key, raw in templates.items():
        if key not in LABEL_SIZES:
            continue
        norm = normalize_template(raw, key)
        if norm != normalize_template(default_template(key), key):
            result[key] = norm
    return result


def get_label_template(config, size_key: str) -> dict:
    if size_key not in LABEL_SIZES:
        size_key = DEFAULT_SIZE_KEY
    templates = (config or {}).get('label_templates') or {}
    raw = templates.get(size_key) if isinstance(templates, dict) else None
    if raw is None:
        return default_template(size_key)
    return normalize_template(raw, size_key)


def apply_placeholders(text: str, data: dict) -> str:
    def repl(match):
        value = data.get(match.group(1), '')
        return '' if value is None else str(value)
    return PLACEHOLDER_RE.sub(repl, text)


def has_non_empty_placeholder(text: str, data: dict) -> bool:
    keys = PLACEHOLDER_RE.findall(text)
    if not keys:
        return True
    return any(str(data.get(k, '') or '').strip() for k in keys)


def element_title(el: dict) -> str:
    if el.get('id') in DEFAULT_TITLES:
        return DEFAULT_TITLES[el['id']]
    if el.get('kind') == 'line':
        return 'Линия'
    text = (el.get('text') or '').strip()
    if text:
        one_line = ' '.join(text.split())
        return f'Текст: {one_line[:28]}'
    return 'Текст'


def sample_data() -> dict:
    now = datetime.now()
    minutes = (now.minute // 15) * 15
    print_time = now.replace(minute=minutes, second=0, microsecond=0)
    expiration = print_time + timedelta(hours=48)
    return {
        'name': 'Куриная грудка охлаждённая',
        'print_time_str': print_time.strftime('%d.%m.%Y %H:%M'),
        'expiration_time_str': expiration.strftime('%d.%m.%Y %H:%M'),
        'storage_temperature': '+2…+4 °C',
        'storage_period_text': '48 часов',
        'marked_by': 'Иванов И. И.',
    }

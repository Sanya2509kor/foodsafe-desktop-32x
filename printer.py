# printer.py
import time
import win32print
from PIL import Image
from label_sizes import get_size

GAP_MM = 3
DENSITY = 8
SPEED = 3


def list_printers():
    try:
        return [
            p[2] for p in win32print.EnumPrinters(
                win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
            )
        ]
    except Exception:
        return []


def get_default_printer():
    try:
        return win32print.GetDefaultPrinter() or ''
    except Exception:
        return ''


def print_image_tspl(printer_name, image_path,
                     size_key="58x60",
                     density=DENSITY, speed=SPEED):
    cfg = get_size(size_key)
    width_mm = cfg["width_mm"]
    height_mm = cfg["height_mm"]

    img = Image.open(image_path).convert('L')

    w_dots = int(round(width_mm * 8))
    h_dots = int(round(height_mm * 8))
    if img.size != (w_dots, h_dots):
        img = img.resize((w_dots, h_dots), Image.LANCZOS)

    # 1-битный ч/б: чёрный = 0 (бит 0), белый = 1 (бит 1), MSB-first,
    # строки дополнены до байта — ровно формат BITMAP для TSPL.
    img = img.point(lambda p: 0 if p < 128 else 255, '1')
    w, h = img.size
    width_bytes = (w + 7) // 8
    bitmap = img.tobytes()
    if len(bitmap) != width_bytes * h:
        raise RuntimeError(
            f'Неожиданный размер битмапа: {len(bitmap)}, ожидалось {width_bytes * h}'
        )

    cmds = []
    cmds.append(f"SIZE {width_mm} mm,{height_mm} mm\r\n")
    cmds.append(f"GAP {GAP_MM} mm,0 mm\r\n")
    cmds.append("DIRECTION 1\r\n")
    cmds.append("REFERENCE 0,0\r\n")
    cmds.append(f"DENSITY {density}\r\n")
    cmds.append(f"SPEED {speed}\r\n")
    cmds.append("CLS\r\n")

    head = ''.join(cmds).encode('ascii')
    bitmap_header = f"BITMAP 0,0,{width_bytes},{h},0,".encode('ascii')
    tail = b"\r\nPRINT 1,1\r\n"

    payload = head + bitmap_header + bitmap + tail

    hprinter = win32print.OpenPrinter(printer_name)
    try:
        win32print.StartDocPrinter(hprinter, 1, ('Label', None, 'RAW'))
        try:
            win32print.StartPagePrinter(hprinter)
            win32print.WritePrinter(hprinter, payload)
            win32print.EndPagePrinter(hprinter)
        finally:
            win32print.EndDocPrinter(hprinter)
    finally:
        win32print.ClosePrinter(hprinter)


def print_batch_tspl(printer_name, image_paths,
                     size_key="58x60",
                     density=DENSITY, speed=SPEED,
                     delay_ms=300, should_cancel=None):
    if not image_paths:
        return

    delay_sec = delay_ms / 1000.0

    for i, image_path in enumerate(image_paths):
        if should_cancel is not None and should_cancel():
            return
        print_image_tspl(
            printer_name, image_path,
            size_key=size_key,
            density=density, speed=speed,
        )
        if i < len(image_paths) - 1:
            time.sleep(delay_sec)

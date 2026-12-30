"""DPI request/acknowledgement shared by the tray and the sole HID owner."""
import json
import logging
import math
import os
import time
import uuid

MIN_DPI, MAX_DPI = 100, 26000
MARKS = (100, 400, 800, 1600, 3200, 6400, 12800, 26000)


def valid_dpi(value):
    if type(value) is not int or not MIN_DPI <= value <= MAX_DPI:
        raise ValueError('DPI must be an integer from 100 to 26000')
    return value


def position(value):
    return math.log(valid_dpi(value) / MIN_DPI) / math.log(MAX_DPI / MIN_DPI)


def from_position(fraction):
    raw = MIN_DPI * (MAX_DPI / MIN_DPI) ** min(1., max(0., fraction))
    return min(MAX_DPI, max(MIN_DPI, int(raw / 100 + .5) * 100))


def read_json(path):
    try:
        with path.open(encoding='utf-8-sig') as stream:
            data = json.load(stream)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        temp.write_text(json.dumps(value), encoding='utf-8')
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def request(directory, value):
    identifier = uuid.uuid4().hex
    atomic_json(directory / 'dpi-request.json', {'id': identifier, 'dpi': valid_dpi(value)})
    return identifier


class DpiControl:
    def __init__(self, data, setter=None):
        self.data = data
        self.directory = data / 'session'
        self.setter = setter or (lambda device, value: device.set_dpi(value))
        self.saved = read_json(data / 'dpi-setting.json')
        try:
            valid_dpi(self.saved.get('dpi'))
        except ValueError:
            self.saved = {}
        self.last_id = self.saved.get('id', '')
        self.actual = None
        self.error = ''
        self.next_poll = self.next_check = self.next_status = 0.

    def tick(self, devices, cfg, rgb, force=False):
        now = time.monotonic()
        if now < self.next_poll and not force:
            return
        self.next_poll = now + .1
        target = valid_dpi(self.saved.get('dpi', cfg.get('dpi', MAX_DPI)))
        incoming = read_json(self.directory / 'dpi-request.json')
        identifier = incoming.get('id')
        pending = isinstance(identifier, str) and len(identifier) == 32 and identifier != self.last_id
        if pending:
            try:
                target = valid_dpi(incoming.get('dpi'))
            except ValueError:
                self.last_id = identifier
                self.error = 'Недопустимое значение DPI'
                pending = False
        mouse = next((d for d in devices if d.pid == 0x99), None)
        if mouse is None:
            self.actual = None
        elif pending or force or now >= self.next_check:
            self.next_check = now + 1
            try:
                current = mouse.get_dpi()
                if current != (target, target):
                    self.setter(mouse, target)
                    current = mouse.get_dpi()
                self.actual = current[0] if current[0] == current[1] else None
                if current != (target, target):
                    raise RuntimeError('DPI readback mismatch')
                if pending:
                    saved = {'id': identifier, 'dpi': target}
                    atomic_json(self.data / 'dpi-setting.json', saved)
                    self.saved = saved
                    self.last_id = identifier
                    self.error = ''
            except Exception:
                logging.exception('DPI apply or persistence failed')
                self.error = 'Не удалось применить и сохранить DPI. Повторите выбор.'
                if pending:
                    self.last_id = identifier
        if pending or force or now >= self.next_status:
            self.next_status = now + 1
            try:
                atomic_json(self.directory / 'dpi-status.json', {
                    'updated': time.time(), 'connected': mouse is not None,
                    'dpi': self.actual, 'target': self.saved.get('dpi', cfg.get('dpi', MAX_DPI)),
                    'id': self.last_id, 'error': self.error, 'rgb': list(rgb),
                })
            except OSError:
                pass  # Sharing violations must never stop HID maintenance.

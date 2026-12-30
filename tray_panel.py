"""Tray DPI panel. Tk owns this thread; keyboard hooks run on another thread."""
import ctypes as c
import logging
import queue
import time
import tkinter as tk
from dpi_control import MARKS, MAX_DPI, valid_dpi, position, from_position, read_json, request
from tray_icon import TrayIcon, cursor_monitor, native_window, u

BG = '#11151c'
TEXT = '#f1f5fa'
MUTED = '#9aa8b9'


def number(value):
    return f'{value:,}'.replace(',', ' ')


class DpiPanel:
    def __init__(self, directory):
        self.directory = directory
        self.root = tk.Tk()
        self.failure = None
        def callback_error(kind, error, traceback):
            logging.error('DPI panel callback failed', exc_info=(kind,error,traceback))
            self.failure = error
            self.root.quit()
        self.root.report_callback_exception = callback_error
        self.root.withdraw()
        self.root.title('RazerLite — DPI')
        self.root.overrideredirect(True)
        self.root.attributes('-topmost', True)
        self.root.configure(bg=BG)
        self.canvas = tk.Canvas(self.root, bg=BG, highlightthickness=1, highlightbackground='#303a48')
        self.canvas.pack(fill='both', expand=True)
        self.entry = tk.Entry(self.root, bg='#202936', fg=TEXT, insertbackground=TEXT,
                              relief='flat', justify='center', highlightthickness=1,
                              highlightbackground='#46556a', highlightcolor='#50d6bf')
        self.entry_window = self.canvas.create_window(0, 0, window=self.entry, anchor='e')
        self.entry.bind('<Return>', self.enter)
        self.root.bind('<Escape>', lambda event: self.hide())
        self.root.bind('<FocusOut>', lambda event: self.root.after(150, self.check_focus))
        self.canvas.bind('<ButtonPress-1>', self.press)
        self.canvas.bind('<B1-Motion>', self.drag)
        self.canvas.bind('<ButtonRelease-1>', self.release)
        self.canvas.bind('<Left>', lambda event: self.adjust(-100))
        self.canvas.bind('<Right>', lambda event: self.adjust(100))
        self.canvas.bind('<Home>', lambda event: self.commit(100))
        self.canvas.bind('<End>', lambda event: self.commit(MAX_DPI))
        self.visible = self.dragging = False
        self.selected = MAX_DPI
        self.status = {}
        self.pending = None
        self.notice = ''
        self.notice_until = 0.
        self.scale = 1.
        self.width = 1000
        self.tray = TrayIcon()
        self.root.after(100, self.poll)

    def available(self):
        return time.time() - self.status.get('updated', 0) < 4 and self.status.get('connected', False)

    def show(self):
        rect, self.scale = cursor_monitor()
        margin = round(16 * self.scale)
        self.width = rect.right - rect.left - margin * 2
        height = round(232 * self.scale)
        self.root.tk.call('tk', 'scaling', 96 * self.scale / 72)
        self.root.geometry(f'{self.width}x{height}')
        self.visible = True
        self.selected = self.status.get('dpi') or self.status.get('target') or MAX_DPI
        self.entry.delete(0, 'end'); self.entry.insert(0, str(self.selected))
        self.root.deiconify()
        self.root.update_idletasks()
        hwnd = native_window(self.root)
        u.SetWindowPos(hwnd, -1, rect.left + margin, rect.bottom - height - margin,
                       self.width, height, 0x0040)
        u.SetForegroundWindow(hwnd)
        self.canvas.focus_set()
        self.draw()
        logging.info('DPI panel opened: width=%s scale=%.2f', self.width, self.scale)

    def hide(self):
        self.dragging = False
        self.visible = False
        self.root.withdraw()

    def check_focus(self):
        if self.visible and not self.dragging and u.GetForegroundWindow() != native_window(self.root):
            self.hide()

    def value_at(self, x):
        left = 38 * self.scale
        return from_position((x - left) / max(1, self.width - left * 2))

    def press(self, event):
        s = self.scale
        if event.x > self.width - 48*s and event.y < 48*s:
            self.hide(); return
        self.canvas.focus_set()
        if not self.available():return
        if 110*s <= event.y <= 151*s:
            self.dragging = True
            self.selected = self.value_at(event.x)
            self.draw()
        elif 154*s <= event.y <= 190*s:
            left = 38*s
            nearest = min(MARKS, key=lambda n: abs(event.x - (left + position(n)*(self.width - left*2))))
            self.commit(nearest)

    def drag(self, event):
        if self.dragging:
            self.selected = self.value_at(event.x)
            self.draw()

    def release(self, event):
        if self.dragging:
            self.dragging = False
            self.commit(self.selected)

    def adjust(self, step):
        self.commit(min(MAX_DPI, max(100, self.selected + step)))

    def enter(self, event=None):
        try:
            value = valid_dpi(int(self.entry.get().replace(' ', '')))
        except ValueError:
            self.notice = 'Введите целое число от 100 до 26 000'
            self.notice_until = time.monotonic() + 5
            self.draw(); return 'break'
        self.commit(value)
        self.canvas.focus_set()
        return 'break'

    def commit(self, value):
        if not self.available():return
        try:
            identifier = request(self.directory, valid_dpi(value))
            self.pending = (identifier, time.monotonic())
            self.selected = value
            self.entry.delete(0, 'end'); self.entry.insert(0, str(value))
            self.notice = 'Применяю…'
            self.notice_until = time.monotonic() + 6
        except (OSError, ValueError):
            self.notice = 'Не удалось отправить настройку. Повторите выбор.'
            self.notice_until = time.monotonic() + 5
        self.draw()

    def draw(self):
        if not self.visible:return
        cv = self.canvas; s = self.scale; width = self.width
        cv.delete('drawing')
        def text(x, y, value, size=11, color=TEXT, anchor='w', bold=False):
            return cv.create_text(x, y, text=value, anchor=anchor, fill=color,
                                  font=('Segoe UI', size, 'bold' if bold else 'normal'), tags='drawing')
        rgb = self.status.get('rgb', [50,210,190])
        if len(rgb)!=3:rgb=[50,210,190]
        # Keep low-brightness lighting choices legible on a dark panel.
        rgb = [max(0,min(255,int(v))) for v in rgb]
        if max(rgb)<90:rgb=[60,205,185]
        accent = '#%02x%02x%02x' % tuple(rgb)
        text(32*s, 27*s, 'RAZERLITE', 10, MUTED, bold=True)
        text(32*s, 67*s, number(self.selected), 29, bold=True)
        text(230*s, 72*s, 'DPI', 12, MUTED)
        text(width-31*s, 27*s, '×', 20, MUTED, anchor='center')
        text(width-285*s, 49*s, 'Точное значение', 10, MUTED)
        cv.coords(self.entry_window, width-34*s, 75*s)
        cv.itemconfigure(self.entry_window, width=160*s, height=34*s)
        self.entry.configure(font=('Segoe UI', 13))
        left=38*s; right=width-left; y=132*s
        knob=left+position(self.selected)*(right-left)
        cv.create_line(left,y,right,y,fill='#354052',width=7*s,capstyle='round',tags='drawing')
        cv.create_line(left,y,knob,y,fill=accent,width=7*s,capstyle='round',tags='drawing')
        for mark in MARKS:
            x=left+position(mark)*(right-left)
            cv.create_line(x,y+13*s,x,y+19*s,fill='#718197',width=s,tags='drawing')
            text(x,173*s,number(mark),10,MUTED,anchor='center')
        cv.create_oval(knob-11*s,y-11*s,knob+11*s,y+11*s,fill=TEXT,outline=accent,width=3*s,tags='drawing')
        fresh=time.time()-self.status.get('updated',0)<4
        if not fresh:message='Нет связи со службой RazerLite'
        elif not self.status.get('connected'):message='Подключите Razer Basilisk V3'
        elif self.notice and time.monotonic()<self.notice_until:message=self.notice
        elif self.status.get('error'):message=self.status['error']
        else:message=f"Мышь: {number(self.status.get('dpi') or self.selected)} DPI · Общее для всех цветов"
        text(32*s,211*s,message,10,MUTED)
        text(width-32*s,211*s,'Отпустите бегунок для применения · Esc — закрыть',10,MUTED,anchor='e')

    def poll(self):
        if not self.tray.thread.is_alive():
            raise RuntimeError('Tray window thread stopped')
        self.status=read_json(self.directory/'dpi-status.json')
        try:
            while True:
                self.tray.events.get_nowait()
                self.hide() if self.visible else self.show()
        except queue.Empty:pass
        if self.pending:
            identifier, sent=self.pending
            if self.status.get('id')==identifier:
                confirmed=self.status.get('dpi') or self.status.get('target') or self.selected
                self.notice=self.status.get('error') or f"Сохранено: {number(confirmed)} DPI"
                self.notice_until=time.monotonic()+3
                self.pending=None
            elif time.monotonic()-sent>5:
                self.notice='Служба не подтвердила настройку. Повторите выбор.'
                self.notice_until=time.monotonic()+5
                self.pending=None
        if not self.dragging and not self.pending and self.status.get('dpi'):
            self.selected=self.status['dpi']
            if self.root.focus_get()!=self.entry:
                self.entry.delete(0,'end'); self.entry.insert(0,str(self.selected))
        actual=self.status.get('dpi')
        self.tray.tooltip=f'RazerLite · {number(actual)} DPI · Нажмите для настройки' if actual and self.available() else 'RazerLite · Мышь или служба недоступна'
        self.draw()
        self.root.after(150,self.poll)

    def run(self):
        try:self.root.mainloop()
        finally:self.tray.close()
        if self.failure:raise self.failure


def run(directory):
    DpiPanel(directory).run()

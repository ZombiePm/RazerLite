"""Windows UI regression; synthetic widget events, no system input/HID changes."""
import pathlib
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from dpi_control import atomic_json, read_json
from tray_icon import dpi_awareness
from tray_panel import DpiPanel


class PanelTest(unittest.TestCase):
    def test_drag_release_numeric_and_error_paths(self):
        dpi_awareness()
        with tempfile.TemporaryDirectory() as temporary:
            path=pathlib.Path(temporary)
            status={'updated':time.time(),'connected':True,'dpi':1600,'rgb':[0,255,255],'target':1600,'id':'','error':''}
            atomic_json(path/'dpi-status.json',status)
            panel=DpiPanel(path)
            try:
                panel.status=status
                panel.show()
                panel.press(SimpleNamespace(x=100,y=132*panel.scale))
                panel.drag(SimpleNamespace(x=panel.width-38*panel.scale))
                self.assertFalse((path/'dpi-request.json').exists())
                panel.release(None)
                self.assertEqual(read_json(path/'dpi-request.json')['dpi'],26000)
                previous=read_json(path/'dpi-request.json')
                panel.entry.delete(0,'end');panel.entry.insert(0,'99999')
                panel.enter()
                self.assertEqual(read_json(path/'dpi-request.json'),previous)
                panel.entry.delete(0,'end');panel.entry.insert(0,'800')
                panel.enter()
                self.assertEqual(read_json(path/'dpi-request.json')['dpi'],800)
                panel.status['connected']=False
                panel.commit(1600)
                self.assertEqual(read_json(path/'dpi-request.json')['dpi'],800)
                with patch('tray_panel.u.GetForegroundWindow',return_value=0):panel.check_focus()
                self.assertFalse(panel.visible)
                self.assertFalse(panel.tray.error)
            finally:
                panel.tray.close()
                panel.root.destroy()

if __name__=='__main__':unittest.main()

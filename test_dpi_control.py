import pathlib
import tempfile
import unittest
from unittest.mock import patch
import dpi_control as dpi


class Mouse:
    pid=0x99
    def __init__(self):self.current=(26000,26000);self.writes=[]
    def get_dpi(self):return self.current
    def set_dpi(self,value):self.writes.append(value);self.current=(value,value)


class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.data=pathlib.Path(self.temp.name)
        self.mouse=Mouse()
        self.control=dpi.DpiControl(self.data)
        self.cfg={'dpi':26000}

    def tick(self,devices=None):
        self.control.tick([self.mouse] if devices is None else devices,self.cfg,[0,255,255],force=True)
        return dpi.read_json(self.data/'session'/'dpi-status.json')

    def test_roundtrip_persist_restart_and_profile_dpi_reset(self):
        identifier=dpi.request(self.data/'session',1600)
        status=self.tick()
        self.assertEqual((status['id'],status['dpi'],status['error']),(identifier,1600,''))
        self.control=dpi.DpiControl(self.data)
        self.mouse.current=(26000,26000) # hardware profile changed
        self.tick()
        self.assertEqual(self.mouse.current,(1600,1600))
        self.assertEqual(self.cfg,{'dpi':26000}) # no unrelated config rewritten

    def test_request_waits_for_reconnection(self):
        identifier=dpi.request(self.data/'session',800)
        self.assertFalse(self.tick([])['connected'])
        self.assertFalse((self.data/'dpi-setting.json').exists())
        self.assertEqual(self.tick()['id'],identifier)

    def test_mismatch_never_reports_saved_or_overwrites_setting(self):
        dpi.request(self.data/'session',1600);self.tick()
        identifier=dpi.request(self.data/'session',801)
        with patch.object(self.mouse,'set_dpi',side_effect=lambda n:setattr(self.mouse,'current',(800,800))),self.assertLogs(level='ERROR'):
            status=self.tick()
        self.assertEqual(status['id'],identifier)
        self.assertTrue(status['error'])
        self.assertEqual(dpi.read_json(self.data/'dpi-setting.json')['dpi'],1600)
        self.tick()
        self.assertEqual(self.mouse.current,(1600,1600))

    def test_broken_request_keeps_last_setting(self):
        dpi.request(self.data/'session',3200);self.tick()
        (self.data/'session'/'dpi-request.json').write_text('{')
        self.assertEqual(self.tick()['dpi'],3200)
        dpi.atomic_json(self.data/'session'/'dpi-request.json',{'id':'a'*32,'dpi':999999})
        self.assertTrue(self.tick()['error'])
        self.assertEqual(self.mouse.current,(3200,3200))

    def test_unsaved_value_is_not_acknowledged_as_success(self):
        dpi.request(self.data/'session',6400)
        original=dpi.atomic_json
        def fail_settings(path,value):
            if path.name=='dpi-setting.json':raise PermissionError('synthetic file lock')
            original(path,value)
        with patch.object(dpi,'atomic_json',side_effect=fail_settings),self.assertLogs(level='ERROR'):
            self.assertTrue(self.tick()['error'])
        self.assertFalse((self.data/'dpi-setting.json').exists())
        self.tick()
        self.assertEqual(self.mouse.current,(26000,26000))

    def test_slider_endpoints_monotonic_and_mark_roundtrip(self):
        self.assertEqual(dpi.from_position(0),100)
        self.assertEqual(dpi.from_position(1),26000)
        values=[dpi.from_position(i/1000) for i in range(1001)]
        self.assertEqual(values,sorted(values))
        for value in dpi.MARKS:self.assertEqual(dpi.from_position(dpi.position(value)),value)
        for value in (0,26001,True,100.5,'100'):
            with self.assertRaises(ValueError):dpi.valid_dpi(value)

if __name__=='__main__':unittest.main()

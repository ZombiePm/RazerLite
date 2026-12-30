"""Service regression: repeated maintenance must not toggle keyboard firmware."""
import json,pathlib,tempfile,unittest
from unittest.mock import patch
import hardware

class Keyboard:
    pid=0x23f;name='Synthetic keyboard'
    def __init__(self):self.reads=0;self.writes=[]
    def get_game_mode(self):self.reads+=1;return True
    def set_game_mode(self,value):self.writes.append(value)
    def has_effect(self,*args):return False

class StopAfter:
    def __init__(self):self.ticks=0
    def is_set(self):return self.ticks>=5
    def wait(self,seconds):self.ticks+=1

class Manager:
    def __init__(self,kbd):self.devices=[kbd]
    def scan(self):return self.devices
    def close(self):pass

class KeyboardModeTests(unittest.TestCase):
    def test_dpi_write_uses_live_storage_not_vendor_hardcoded_slot(self):
        from unittest.mock import Mock
        device=Mock()
        hardware.set_current_dpi(device,25900)
        request,reply=device.transport.send_payload.call_args.args
        self.assertTrue(reply)
        self.assertEqual((request.command_class,request.command_id,request.transaction_id),(4,5,31))
        self.assertEqual(bytes(request.arguments[:5]),bytes([0,0x65,0x2c,0x65,0x2c]))

    def test_profile_selection_updates_both_devices_and_ignores_stale_tap_color(self):
        kbd=Keyboard();stop=StopAfter()
        class Mouse:
            pid=0x99;name='Synthetic mouse'
            info=type('Info',(),{'dpi_max':26000})()
            def has_effect(self,*args):return False
            def get_device_mode(self):return '0:0'
            def get_dpi(self):return (26000,26000)
        mouse=Mouse();manager=Manager(kbd);manager.devices=[kbd,mouse]
        profiles=[3,4,4,5,5]
        frames=[]
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp)
            (root/'session').mkdir()
            (root/'session'/'color.json').write_text('{"index":4,"rgb":[255,0,0]}')
            (root/'config.json').write_text(json.dumps({'profile_sync':True,'color_button':True,'color':[255,0,0],'brightness':100,'dpi':26000,'profile_colors':{'5':[0,255,0]}}))
            with patch.object(hardware,'ROOT',root),patch.object(hardware,'DATA',root),patch.object(hardware,'STOP',stop), \
                 patch.object(hardware,'DeviceManager',return_value=manager), \
                 patch.object(hardware,'apply_color',side_effect=lambda d,rgb:frames.append((d.pid,list(rgb)))), \
                 patch.object(hardware.mouse_binding,'active_profile',side_effect=lambda d:profiles[stop.ticks]), \
                 patch.object(hardware.mouse_binding,'ensure') as ensure, \
                 patch.object(hardware.logging,'basicConfig'),patch.object(hardware.logging.handlers,'RotatingFileHandler'), \
                 patch.object(hardware.time,'monotonic',side_effect=lambda:stop.ticks*.2):
                hardware.run()
            for pid in (0x99,0x23f):
                self.assertEqual([rgb for device,rgb in frames if device==pid],[[0,255,0],[0,0,255],[0,255,0]])
            self.assertEqual([call.args[2] for call in ensure.call_args_list],[3,4,5])
            self.assertTrue(all(call.kwargs=={'color':False} for call in ensure.call_args_list))
            self.assertEqual(kbd.writes,[False])

    def test_service_clears_legacy_mode_once_not_on_maintenance_or_shutdown(self):
        kbd=Keyboard();stop=StopAfter()
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp)
            (root/'config.json').write_text(json.dumps({'color_button':False,'color':[0,255,0],'brightness':100}))
            with patch.object(hardware,'ROOT',root),patch.object(hardware,'DATA',root),patch.object(hardware,'STOP',stop), \
                 patch.object(hardware,'DeviceManager',return_value=Manager(kbd)), \
                 patch.object(hardware,'apply_color'),patch.object(hardware.logging,'basicConfig'), \
                 patch.object(hardware.logging.handlers,'RotatingFileHandler'), \
                 patch.object(hardware.time,'monotonic',side_effect=lambda:stop.ticks*2.):
                hardware.run()
        self.assertEqual(kbd.reads,1)
        self.assertEqual(kbd.writes,[False])

if __name__=='__main__':unittest.main()

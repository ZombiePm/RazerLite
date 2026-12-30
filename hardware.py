"""One HID owner: responsive colors, slower device discovery and DPI checks."""
import json, logging, logging.handlers, pathlib, sys, threading, time
ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'vendor'))
from openrazer_win.core.manager import DeviceManager
from openrazer_win.core.persistence import Persistence
from openrazer_win.protocol.chroma import extended_matrix_effect_static, misc_set_dpi_xy
from color_cycle import load_selection
import mouse_binding
from dpi_control import DpiControl
STOP = threading.Event()
DATA = pathlib.Path('C:/ProgramData/RazerLite')

def set_current_dpi(device,value):
    request=misc_set_dpi_xy(0,value,value)
    # The pinned helper ignores its storage argument and hardcodes 1.
    # Use the live slot (0), matching get_dpi(), without writing onboard flash.
    request.arguments[0]=0
    request.transaction_id=0x1f
    device.transport.send_payload(request,True)

def apply_color(device,rgb):
    # The same extended-static protocol as the pinned recipes; use RAM storage
    # for animation frames. The final RGB is persisted by the session helper.
    zones=(0,4,1) if device.pid==0x99 else (5,)
    for led in zones:
        request=extended_matrix_effect_static(0,led,rgb)
        request.transaction_id=0x1f if device.pid==0x99 else 0x3f
        device.transport.send_payload(request,True)

def run():
    DATA.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(DATA/'hardware.log', maxBytes=524288, backupCount=2)
    logging.basicConfig(level=logging.INFO, handlers=[handler], format='%(asctime)s %(levelname)s %(message)s')
    manager = DeviceManager(bluetooth=False, persistence=Persistence(str(DATA/'state.json')))
    dpi_control = DpiControl(DATA,setter=set_current_dpi)
    applied={};bound={};retry={};devices=[];selection=None
    keyboards_ready=set()
    profile_at=0.;profile_selection=None;last_profile=None
    scan_at=config_at=maintenance_at=0.;cfg=None
    try:
        while not STOP.is_set():
            now=time.monotonic()
            try:
                if now>=config_at:
                    cfg=json.loads((ROOT/'config.json').read_text());config_at=now+1
                if now>=scan_at:
                    devices=manager.scan();scan_at=now+3
                    keyboards_ready.intersection_update(devices)
                    applied={d:v for d,v in applied.items() if d in devices}
                    bound={d:v for d,v in bound.items() if d in devices}
                    retry={d:v for d,v in retry.items() if d in devices}
                profile_sync=bool(cfg.get('profile_sync',False))
                profile_changed=False
                if profile_sync and now>=profile_at:
                    profile_at=now+.1
                    for mouse in devices:
                        if mouse.pid!=0x99:continue
                        try:
                            profile=mouse_binding.active_profile(mouse)
                            profile_rgb=mouse_binding.profile_color(profile,cfg)
                            if last_profile!=profile or profile_selection is None or profile_selection['rgb']!=profile_rgb:
                                profile_changed=True
                                last_profile=profile
                                profile_selection={'rgb':profile_rgb,'event_ns':time.time_ns()}
                                applied.pop(mouse,None) # profile changes can replace mouse lighting
                                logging.info('Profile color selected profile=%s rgb=%s',profile,profile_rgb)
                        except Exception:
                            profile_at=now+1
                            logging.exception('Profile color read failed; retaining last color')
                        break
                if cfg.get('color_button',False) and not profile_sync:
                    try:selection=load_selection(DATA/'session'/'color.json')
                    except (OSError,ValueError,KeyError,TypeError):pass # keep last valid color
                chosen=profile_selection if profile_sync else selection if cfg.get('color_button',False) else None
                rgb=chosen['rgb'] if chosen else cfg['color']
                maintain=now>=maintenance_at or profile_changed
                dpi_control.tick(devices,cfg,rgb,force=maintain)
                for d in devices:
                    if d.pid not in (0x99,0x23f) or now<retry.get(d,0):continue
                    try:
                        if d.pid==0x23f and d not in keyboards_ready:
                            # Never switch keyboard firmware mode on focus/Alt+Tab.
                            # Clear the old hardware game lock only once on discovery.
                            if d.get_game_mode():d.set_game_mode(False)
                            keyboards_ready.add(d)
                            logging.info('Keyboard ready; Windows-key filtering is software-only')
                        signature=(tuple(rgb),cfg['brightness'])
                        previous=applied.get(d)
                        if previous is None or previous[0]!=signature or now-previous[1]>60:
                            apply_color(d,rgb)
                            if previous is None or previous[0][1]!=cfg['brightness']:
                                for zone in ('backlight','logo','scroll'):
                                    if d.has_effect('static',zone):
                                        try:d.set_brightness(cfg['brightness'],zone)
                                        except Exception as e:logging.warning('Brightness %s %s: %s',d.name,zone,e)
                            applied[d]=(signature,now)
                            event_ns=chosen.get('event_ns',0) if chosen else 0
                            latency=(time.time_ns()-event_ns)/1e6 if event_ns else -1
                            logging.info('Color applied %s rgb=%s input_latency_ms=%.1f',d.name,rgb,latency)
                        if not maintain:continue
                        if d.pid==0x99:
                            if cfg.get('color_button',False) or profile_sync:
                                profile=mouse_binding.active_profile(d)
                                binding=(profile,profile_sync)
                                if bound.get(d)!=binding:
                                    mouse_binding.ensure(d,DATA/('button-original-profile-%s.json'%profile),profile,color=not profile_sync)
                                    if d.get_device_mode()!='0:0':d.set_device_mode(0)
                                    bound[d]=binding
                                    logging.info('Top button verified in profile %s; profile_sync=%s',profile,profile_sync)
                    except Exception:
                        logging.exception('Device operation failed: %s',d.name)
                        applied.pop(d,None);retry[d]=time.monotonic()+1
                if maintain:maintenance_at=now+1
                STOP.wait(.02)
            except Exception:
                logging.exception('Hardware loop failed')
                manager.close();applied.clear();bound.clear();keyboards_ready.clear();devices=[];scan_at=0
                STOP.wait(1)
    finally:
        manager.close()

if __name__=='__main__':run()

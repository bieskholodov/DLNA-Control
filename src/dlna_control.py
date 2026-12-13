#!/usr/bin/env python3
"""DLNA Control — GTK4 remote for UPnP/DLNA media renderers."""
import concurrent.futures, json, os, re, signal, socket, subprocess, sys, threading, time, urllib.request, xml.etree.ElementTree as ET
from dataclasses import dataclass
from urllib.parse import urljoin
from pathlib import Path
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, GLib

APP_ID = "com.bieskholodov.DLNAControl"
AVT = "urn:schemas-upnp-org:service:AVTransport:1"
RC = "urn:schemas-upnp-org:service:RenderingControl:1"
SSDP = ('M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\n'
        'MAN: "ssdp:discover"\r\nMX: 2\r\n'
        'ST: urn:schemas-upnp-org:device:MediaRenderer:1\r\n\r\n')
CONFIG_DIR = Path.home() / ".config" / "dlna-control"
CONFIG_FILE = CONFIG_DIR / "settings.json"
AUTOSTART_FILE = Path.home() / ".config" / "autostart" / "com.bieskholodov.DLNAControl.desktop"
NS = {"d": "urn:schemas-upnp-org:device-1-0"}

@dataclass
class Renderer:
    name: str
    location: str
    control_av: str
    control_rc: str
    udn: str

def fetch(url, data=None, headers=None, timeout=4):
    req = urllib.request.Request(url, data=data, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.read().decode("utf-8", "replace")

def discover(timeout=3):
    locations = set()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    sock.settimeout(.3)
    try:
        sock.sendto(SSDP.encode(), ("239.255.255.250", 1900))
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try: raw, _ = sock.recvfrom(65507)
            except socket.timeout: continue
            for line in raw.decode("iso-8859-1", "replace").splitlines():
                if line.lower().startswith("location:"):
                    locations.add(line.split(":", 1)[1].strip())
    finally: sock.close()
    def parse(loc):
        try:
            root = ET.fromstring(fetch(loc, timeout=3))
            dev = root.find(".//d:device", NS)
            if dev is None or "MediaRenderer" not in dev.findtext("d:deviceType", "", NS): return None
            base = root.findtext(".//d:URLBase", loc, NS)
            av = rc = ""
            for service in dev.findall(".//d:service", NS):
                st = service.findtext("d:serviceType", "", NS)
                ctrl = urljoin(base, service.findtext("d:controlURL", "", NS))
                if AVT in st: av = ctrl
                if RC in st: rc = ctrl
            if not av: return None
            return Renderer(dev.findtext("d:friendlyName", "DLNA TV", NS), loc, av, rc,
                            dev.findtext("d:UDN", loc, NS))
        except Exception: return None
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        items = [r for r in pool.map(parse, locations) if r]
    return sorted({r.udn: r for r in items}.values(), key=lambda r: r.name.casefold())

def xml_escape(v):
    return str(v).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;").replace("'", "&apos;")

def soap(renderer, service, action, args):
    url = renderer.control_av if service == AVT else renderer.control_rc
    payload = "".join("<%s>%s</%s>" % (k, xml_escape(v), k) for k, v in args.items())
    body = ('<?xml version="1.0" encoding="utf-8"?>'
            '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
            's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
            '<s:Body><u:%s xmlns:u="%s">%s</u:%s></s:Body></s:Envelope>' %
            (action, service, payload, action)).encode()
    return fetch(url, body, {"Content-Type": 'text/xml; charset="utf-8"',
                             "SOAPACTION": '"%s#%s"' % (service, action)}, timeout=5)

class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)
        self.devices, self.selected = [], None
        self.volume_sync = False
        self.sync_stop = threading.Event()
        self.sync_process = None
        self.sync_thread = None
        self.settings = self._load_settings()
        self.tray_process = None
        self.pool = concurrent.futures.ThreadPoolExecutor(max_workers=3)
    def do_activate(self):
        if getattr(self, "window", None):
            self.window.present(); return
        self.window = Gtk.ApplicationWindow(application=self, title="DLNA Control")
        self.window.set_default_size(520, 460)
        self.window.connect("close-request", self._hide_window)
        signal.signal(signal.SIGUSR1, lambda *_: GLib.idle_add(self.window.present))
        signal.signal(signal.SIGTERM, lambda *_: GLib.idle_add(self.quit))
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.set_margin_top(18); box.set_margin_bottom(18); box.set_margin_start(18); box.set_margin_end(18)
        self.window.set_child(box)
        title = Gtk.Label(label="DLNA Control"); title.add_css_class("title-1"); title.set_halign(Gtk.Align.START); box.append(title)
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8); box.append(row)
        self.device_list = Gtk.DropDown.new_from_strings(["Нажми «Найти телевизоры»"])
        self.device_list.set_hexpand(True); row.append(self.device_list)
        self.device_list.connect("notify::selected", self._selection_changed)
        scan = Gtk.Button(label="Найти телевизоры"); scan.connect("clicked", self.scan); row.append(scan)
        self.status = Gtk.Label(label="Компьютер и телевизор должны быть в одной локальной сети.", xalign=0)
        self.status.set_wrap(True); box.append(self.status)
        sep = Gtk.Separator(); box.append(sep)
        urlrow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8); box.append(urlrow)
        self.url = Gtk.Entry(); self.url.set_placeholder_text("Прямой URL видео (HTTP/HTTPS)"); self.url.set_hexpand(True); urlrow.append(self.url)
        b = Gtk.Button(label="Открыть URL"); b.connect("clicked", self.play_url); urlrow.append(b)
        grid = Gtk.Grid(column_spacing=8, row_spacing=8); grid.set_column_homogeneous(True); box.append(grid)
        for i, (label, action) in enumerate([("⏮ Предыдущий", "Previous"), ("▶ Воспроизвести", "Play"), ("⏸ Пауза", "Pause"), ("⏹ Стоп", "Stop")]):
            b = Gtk.Button(label=label); b.connect("clicked", self.transport, action); grid.attach(b, i % 2, i // 2, 1, 1)
        vol = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8); box.append(vol)
        vol.append(Gtk.Label(label="Громкость"))
        for label, delta in [("−", -5), ("+", 5)]:
            b = Gtk.Button(label=label); b.connect("clicked", self.volume, delta); vol.append(b)
        self.sync_toggle = Gtk.CheckButton(label="Синхронизация громкости ноутбука с ТВ")
        self.sync_toggle.set_active(False)
        self.sync_toggle.connect("toggled", self.toggle_volume_sync)
        box.append(self.sync_toggle)
        self.autostart_toggle = Gtk.CheckButton(label="Запускать при входе в систему")
        self.autostart_toggle.set_active(bool(self.settings.get("autostart", True)))
        self.autostart_toggle.connect("toggled", self.toggle_autostart)
        box.append(self.autostart_toggle)
        self.feedback = Gtk.Label(label="Выбери телевизор и нажми поиск.", xalign=0); self.feedback.set_wrap(True); box.append(self.feedback)
        self.window.present()
        self._apply_autostart(self.autostart_toggle.get_active())
        self._start_tray()
        if START_HIDDEN:
            self.window.set_visible(False)
        if self.settings.get("selected_udn"):
            self.scan()
    def _load_settings(self):
        try:
            return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"volume_sync": False, "autostart": True, "selected_udn": ""}
    def _save_settings(self):
        try:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            CONFIG_FILE.write_text(json.dumps(self.settings, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass
    def _apply_autostart(self, enabled):
        try:
            if enabled:
                AUTOSTART_FILE.parent.mkdir(parents=True, exist_ok=True)
                AUTOSTART_FILE.write_text("[Desktop Entry]\nType=Application\nName=DLNA Control\nExec=dlna-control --background\nIcon=com.bieskholodov.DLNAControl\nTerminal=false\nX-GNOME-Autostart-enabled=true\n", encoding="utf-8")
            else:
                AUTOSTART_FILE.unlink(missing_ok=True)
            self.settings["autostart"] = enabled
            self._save_settings()
        except OSError as e:
            self.feedback.set_text("Не удалось сохранить автозапуск: " + str(e))
    def toggle_autostart(self, button):
        self._apply_autostart(button.get_active())
    def _hide_window(self, *_):
        self.window.set_visible(False)
        return True
    def _start_tray(self):
        helper = Path("/usr/lib/dlna-control/tray.py")
        if not helper.exists():
            helper = Path(__file__).resolve().parent / "tray.py"
        try:
            self.tray_process = subprocess.Popen([sys.executable, str(helper), str(os.getpid())],
                                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            self.feedback.set_text("Не удалось запустить значок в трее.")
    def do_shutdown(self):
        self.sync_stop.set()
        if self.tray_process:
            try: self.tray_process.terminate()
            except Exception: pass
        self._save_settings()
        Gtk.Application.do_shutdown(self)
    def scan
    def scan(self, *_):
        self.status.set_text("Поиск DLNA-устройств…")
        self.pool.submit(self._scan_worker)
    def _scan_worker(self):
        try: devices = discover()
        except Exception as e: devices = []; error = str(e)
        else: error = ""
        GLib.idle_add(self._show_devices, devices, error)
    def _show_devices(self, devices, error):
        self.devices = devices
        self.device_list.set_model(Gtk.StringList.new([d.name for d in devices] or ["Телевизоры не найдены"]))
        wanted = self.settings.get("selected_udn", "")
        index = next((i for i, d in enumerate(devices) if d.udn == wanted), 0)
        self.selected = devices[index] if devices else None
        self.device_list.set_selected(index if devices else 0)
        if self.selected:
            self.settings["selected_udn"] = self.selected.udn
            self._save_settings()
            if self.settings.get("volume_sync") and not self.volume_sync:
                self.sync_toggle.set_active(True)
        self.status.set_text(("Найдено устройств: %d" % len(devices)) if devices else ("Не найдено. Проверь сеть и firewall. " + error))
        return GLib.SOURCE_REMOVE
    def _selection_changed(self, *_):
        i = self.device_list.get_selected()
        self.selected = self.devices[i] if i < len(self.devices) else None
        if self.selected:
            self.settings["selected_udn"] = self.selected.udn
            self._save_settings()
    def command(self, action, args=None, service=AVT):
        r = self.selected
        if not r: self.feedback.set_text("Сначала найди телевизор."); return
        self.feedback.set_text("Отправляю команду: " + action)
        def work():
            try:
                soap(r, service, action, {"InstanceID": "0", **(args or {})})
                msg = "Команда отправлена: " + action
            except Exception as e: msg = "Ошибка DLNA: " + str(e)
            GLib.idle_add(self.feedback.set_text, msg)
        self.pool.submit(work)
    def transport(self, _b, action):
        self.command(action, {"Speed": "1"} if action == "Play" else {})
    def play_url(self, *_):
        uri = self.url.get_text().strip()
        if not uri.startswith(("http://", "https://")):
            self.feedback.set_text("Укажи прямой HTTP(S)-адрес медиафайла."); return
        self.command("SetAVTransportURI", {"CurrentURI": uri, "CurrentURIMetaData": ""})
        def play_later():
            time.sleep(.6)
            if self.selected:
                try: soap(self.selected, AVT, "Play", {"InstanceID": "0", "Speed": "1"})
                except Exception as e: GLib.idle_add(self.feedback.set_text, "Ошибка запуска: " + str(e))
        self.pool.submit(play_later)
    def toggle_volume_sync(self, button):
        self.volume_sync = button.get_active()
        self.settings["volume_sync"] = self.volume_sync
        self._save_settings()
        if self.volume_sync:
            if not self.selected or not self.selected.control_rc:
                self.volume_sync = False
                button.set_active(False)
                self.feedback.set_text("Выбери телевизор с поддержкой UPnP RenderingControl.")
                return
            self.sync_stop.clear()
            self.sync_thread = threading.Thread(target=self._watch_system_volume, daemon=True)
            self.sync_thread.start()
            self.feedback.set_text("Синхронизация включена.")
        else:
            self.sync_stop.set()
            if self.sync_process:
                try: self.sync_process.terminate()
                except Exception: pass
            self.feedback.set_text("Синхронизация громкости выключена.")

    def _watch_system_volume(self):
        try:
            proc = subprocess.Popen(
                ["pactl", "subscribe"], stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, text=True, bufsize=1
            )
        except (FileNotFoundError, OSError):
            GLib.idle_add(self.feedback.set_text, "Не найден pactl. Установи пакет pulseaudio-utils.")
            GLib.idle_add(self.sync_toggle.set_active, False)
            return
        self.sync_process = proc
        try:
            self._sync_volume_once()
            while not self.sync_stop.is_set():
                line = proc.stdout.readline()
                if not line:
                    if proc.poll() is not None:
                        break
                    continue
                if " on sink " in line and self.volume_sync:
                    time.sleep(0.15)
                    self._sync_volume_once()
        finally:
            try:
                proc.terminate()
            except Exception:
                pass

    def _sync_volume_once(self):
        renderer = self.selected
        if not self.volume_sync or not renderer or not renderer.control_rc:
            return
        try:
            vol_text = subprocess.check_output(
                ["pactl", "get-sink-volume", "@DEFAULT_SINK@"],
                text=True, stderr=subprocess.DEVNULL, timeout=2
            )
            match = re.search(r"/\s*(\d+)%", vol_text)
            if not match:
                raise RuntimeError("не удалось прочитать системную громкость")
            percent = max(0, min(100, int(match.group(1))))
            mute_text = subprocess.check_output(
                ["pactl", "get-sink-mute", "@DEFAULT_SINK@"],
                text=True, stderr=subprocess.DEVNULL, timeout=2
            ).lower()
            muted = "yes" in mute_text
            soap(renderer, RC, "SetVolume", {
                "InstanceID": "0", "Channel": "Master",
                "DesiredVolume": str(percent)
            })
            try:
                soap(renderer, RC, "SetMute", {
                    "InstanceID": "0", "Channel": "Master",
                    "DesiredMute": "1" if muted else "0"
                })
            except Exception:
                pass
            GLib.idle_add(self.feedback.set_text,
                          "Синхронизация: %d%%%s" % (percent, " · звук выключен" if muted else ""))
        except Exception as e:
            GLib.idle_add(self.feedback.set_text, "Не удалось синхронизировать громкость: " + str(e))

    def volume(self, _b, delta):
        r = self.selected
        if not r or not r.control_rc:
            self.feedback.set_text("Устройство не поддерживает UPnP RenderingControl."); return
        def work():
            try:
                result = ET.fromstring(soap(r, RC, "GetVolume", {"InstanceID": "0", "Channel": "Master"}))
                current = next((int(x.text) for x in result.iter() if x.tag.endswith("CurrentVolume")), 20)
                value = max(0, min(100, current + delta))
                soap(r, RC, "SetVolume", {"InstanceID": "0", "Channel": "Master", "DesiredVolume": value})
                msg = "Громкость: %d%%" % value
            except Exception as e: msg = "Регулировка громкости не поддерживается: " + str(e)
            GLib.idle_add(self.feedback.set_text, msg)
        self.pool.submit(work)

START_HIDDEN = "--background" in sys.argv
if START_HIDDEN:
    sys.argv.remove("--background")

if __name__ == "__main__":
    App().run()

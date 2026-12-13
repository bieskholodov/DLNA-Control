#!/usr/bin/env python3
"""Small GTK3 Ayatana tray companion for the GTK4 DLNA Control window."""
import os
import signal
import sys
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
try:
    gi.require_version("AyatanaAppIndicator3", "0.1")
    from gi.repository import AyatanaAppIndicator3 as AppIndicator
except (ImportError, ValueError):
    AppIndicator = None

pid = int(sys.argv[1])
def show(_item):
    try: os.kill(pid, signal.SIGUSR1)
    except ProcessLookupError: Gtk.main_quit()
def quit_app(_item):
    try: os.kill(pid, signal.SIGTERM)
    except ProcessLookupError: pass
    Gtk.main_quit()

menu = Gtk.Menu()
item_show = Gtk.MenuItem(label="Открыть DLNA Control")
item_show.connect("activate", show)
menu.append(item_show)
item_quit = Gtk.MenuItem(label="Выход")
item_quit.connect("activate", quit_app)
menu.append(item_quit)
menu.show_all()

if AppIndicator:
    indicator = AppIndicator.Indicator.new(
        "dlna-control", "com.bieskholodov.DLNAControl",
        AppIndicator.IndicatorCategory.APPLICATION_STATUS
    )
    indicator.set_status(AppIndicator.IndicatorStatus.ACTIVE)
    indicator.set_menu(menu)
    Gtk.main()
else:
    icon = Gtk.StatusIcon.new_from_icon_name("com.bieskholodov.DLNAControl")
    icon.set_title("DLNA Control")
    icon.set_visible(True)
    icon.connect("activate", show)
    icon.connect("popup-menu", lambda _i, button, time: menu.popup(None, None, None, None, button, time))
    Gtk.main()

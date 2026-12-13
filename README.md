DLNA Control
============

Standalone GTK 4 DLNA remote for Debian. It discovers UPnP/DLNA media renderers on the local network, sends play/pause/stop commands, attempts previous-track control, sends a direct HTTP(S) media URL, and adjusts volume when the TV supports UPnP RenderingControl. The optional “Синхронизация громкости ноутбука с ТВ” checkbox mirrors the Debian system output volume and mute state to a compatible TV while enabled. The app has a tray icon with Open and Exit actions, hides to the tray when the window is closed, remembers the selected TV and sync preference, and enables login autostart by default (toggle it in the window).

Requirements: Debian with Python 3, python3-gi and gir1.2-gtk-4.0.

Run from source:

    sudo apt install python3 python3-gi gir1.2-gtk-4.0 gir1.2-gtk-3.0 gir1.2-ayatanaappindicator3-0.1 pulseaudio-utils
    python3 src/dlna_control.py

Build the Debian package:

    sudo apt install dpkg-dev
    bash packaging/build-deb.sh
    sudo apt install ./dist/dlna-control_1.0.0_all.deb

The TV and computer should be on the same LAN. Guest Wi-Fi isolation/firewall rules may block SSDP. URL playback requires a direct media URL accessible to the television; local files are not uploaded by this remote. Volume synchronization uses `pactl` (works with PulseAudio or PipeWire's PulseAudio compatibility layer). It only sends volume/mute commands to the selected TV; it does not transmit laptop audio. Some TVs do not expose volume/mute over DLNA, in which case synchronization is unavailable. Commands vary by TV model.

License: MIT.
DLNA Control
============

Standalone GTK 4 DLNA remote for Debian. It discovers UPnP/DLNA media renderers on the local network, sends play/pause/stop commands, attempts previous-track control, sends a direct HTTP(S) media URL, and adjusts volume when the TV supports UPnP RenderingControl.

Requirements: Debian with Python 3, python3-gi and gir1.2-gtk-4.0.

Run from source:

    sudo apt install python3 python3-gi gir1.2-gtk-4.0
    python3 src/dlna_control.py

Build the Debian package:

    sudo apt install dpkg-dev
    bash packaging/build-deb.sh
    sudo apt install ./dist/dlna-control_1.0.0_all.deb

The TV and computer should be on the same LAN. Guest Wi-Fi isolation/firewall rules may block SSDP. URL playback requires a direct media URL accessible to the television; local files are not uploaded by this remote. Commands vary by TV model.

License: MIT.
#!/usr/bin/env python3
"""Görünmez test oturumu için sahte portal adı: gerçek portal bu oturumda 25 sn takılıyor (şifre servisi yok)
ve GTK uygulamaları açılırken onu bekliyor. Bu ad alınınca GTK hemen "yok" cevabı alıp devam ediyor."""
from gi.repository import Gio, GLib
Gio.bus_own_name(Gio.BusType.SESSION, "org.freedesktop.portal.Desktop", Gio.BusNameOwnerFlags.NONE, None, None, None)
GLib.MainLoop().run()

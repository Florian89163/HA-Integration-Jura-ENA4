# HA-Integration-Jura-ENA4

Home-Assistant-Integration für Jura-Maschinen mit **WiFi Connect**-Modul (getestet: nichts, gebaut für die ENA 4). Lokal, ohne Cloud. Nutzt die Bibliothek [`jura-connect`](https://pypi.org/project/jura-connect/).

## Funktionen

- Ein Button pro Kaffeeprodukt (Standardrezept)
- Status-Sensor (`ok` oder aktive Fehler wie Wasser leer)
- Kein Ein/Aus: das WiFi-Modul ignoriert den Standby-Befehl

## Installation

1. Per HACS als benutzerdefiniertes Repository (Kategorie Integration) hinzufügen, oder `custom_components/jura_wifi` nach `/config/custom_components/` kopieren.
2. Home Assistant neu starten.
3. Einstellungen → Geräte & Dienste → Integration hinzufügen → "Jura WiFi Connect".
4. IP der Maschine und Modell (`ENA 4` oder EF-Code) eingeben, dann auf der Maschine die Verbindungsanfrage mit OK bestätigen (60 s).

## Status

Experimentell, ungetestet an echter Hardware. Fehler bitte als Issue mit HA-Log melden.

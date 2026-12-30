# GateByKey VDS vor der Installation prüfen

**Stand der englischen [README](../README.md)** · [`f395152dab`](https://github.com/anshin000/gatebykey-vds/commit/f395152dab98152493c8f7ca534a2ff3f5fc38ec)

Diese Version ist ein Release Candidate zur öffentlichen Prüfung. Für den
ersten Test brauchst du weder ein GateByKey-Konto noch Root-Rechte oder
echte API-Schlüssel. Die Tests verwenden temporäre Identitäten und simulieren
die Anbieter.

## Welchen Weg nimmt eine Anfrage?

![Die Anwendung sendet eine signierte Anfrage an das Relay. Der VDS ruft sie ab und verbindet sich mit dem Anbieter.](request-path.svg)

Die Anwendung signiert die Anfrage. Der VDS fragt das Relay über eine
ausgehende HTTPS-Verbindung ab. Dafür muss auf dem VDS kein eingehender
Port geöffnet werden. Der Knoten prüft die Signatur und die lokalen Regeln,
reserviert den Versuch im Journal und ruft den Anbieter auf. Die signierte
Antwort gelangt über das Relay zurück zur Anwendung.

Was das Relay lesen kann, hängt vom Vorgang ab.

- **Chat** – Das Relay sieht die Routing-Metadaten. Der Prompt ist für den
  VDS verschlüsselt, die Antwort für die Anwendung. Der Modellanbieter
  verarbeitet den Prompt.
- **Checkout** – Das Relay sieht die Bestelldaten und den erzeugten
  Zahlungslink. Der Link allein belegt keinen Zahlungseingang.

Dieses öffentliche Repository enthält den Knoten und das Installationsskript.
Das Anwendungs-SDK aus dem Dashboard läuft auf dem Anwendungshost. Es wird
getrennt installiert. Auch das gehostete Relay ist ein eigener Dienst.

## Lokal unter Linux testen

Du brauchst Git, Bash und Python ab Version 3.12 mit `venv`. Die folgenden
Befehle entsprechen der [englischen Anleitung](../README.md#try-it-locally).

```sh
git clone https://github.com/anshin000/gatebykey-vds.git
cd gatebykey-vds
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r gate_connector/requirements-selfhost.txt
python -m unittest discover -s tests -v
bash setup.sh --plan
```

Prüfe die Testergebnisse und lies den Installationsplan. Mit `--plan`
zeigt das Skript die vorgesehenen Schritte an, ohne einen Dienst zu starten
oder die Firewall zu ändern. Für die lokale Prüfung kannst du hier aufhören.

## Vor einem Test auf dem Server

> **Achtung – SSH-Zugang geht verloren.** Sobald du die Firewall-Regeln
> bestätigst, wird SSH deaktiviert. Aktiviere die Sperre niemals über SSH.
> Teste vorher die Konsole des Hosters und den Wiederherstellungsstart
> unabhängig von SSH.

Verwende einen dedizierten Server mit statischer Netzwerkkonfiguration.
Maßgeblich sind die englischen Anleitungen zur [Installation auf Debian 13](../INSTALL.md)
und zu [Sicherheit und Wiederherstellung](../SECURITY.md).

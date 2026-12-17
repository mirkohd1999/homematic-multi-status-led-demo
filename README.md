# Homematic Multi-Status LED – DEMO v0.1.1

> **Öffentlicher Entwicklungsstand / Proof of Concept.** Die Software wurde
> mit simulierten Tests geprüft, aber noch nicht an einer realen CCU3 bzw.
> an einem HmIP-WRC6-230 getestet. Nicht als Produktivversion verwenden.
> Kein offizielles Projekt von Homematic IP, eQ-3 oder Home Assistant.

Erste Testversion einer eigenständigen Custom Integration für Home Assistant,
den Homematic IP Wandtaster HmIP-WRC6-230 und eine CCU3 mit Homematic(IP) Local.
Es werden **keine Zugangsdaten** zur CCU3 benötigt: die vorhandenen
farbfähigen `light.*`-Entitäten werden über Home Assistant gesteuert.

## Voraussetzungen

- Home Assistant **2026.1 oder neuer** (Zielversion, nicht auf einer echten HA-Instanz getestet).
- Die Integration **Homematic(IP) Local** von SukramJ ist eingerichtet und aktuell.
- Der HmIP-WRC6-230 ist an der CCU3 angelernt, und seine einzelnen Kontroll-LEDs
  erscheinen in HA als farbfähige `light.*`-Entitäten.
- Die LED-Kanäle lassen sich in HA manuell farbig ein- und ausschalten.
  Keine 230-V-Installation oder Verkabelung ist Teil dieser Integration.

Die Unterstützung des WRC6-230 als Fixed-Color-Light wurde in aiohomematic 2026.1.53
hinzugefügt. Wenn keine LED-Entitäten vorhanden sind, zuerst die bestehende
Homematic(IP)-Local-Integration aktualisieren und die vorhandenen,
gegebenenfalls deaktivierten Entitäten des Wandtasters prüfen.

## Installation – manuell

1. Backup von Home Assistant erstellen.
2. Dieses Repository über Code → Download ZIP herunterladen und entpacken. Den Ordner `custom_components/hmip_multistatus_led`
   mitsamt allen Dateien in das HA-Konfigurationsverzeichnis kopieren.
   Das Ergebnis muss **`/config/custom_components/hmip_multistatus_led/manifest.json`**
   sein. Falls `custom_components` fehlt, diesen Ordner anlegen.
   Bei Container/Core-Installationen entsprechend den tatsächlichen Konfigurationspfad nutzen.
3. Home Assistant neu starten.
4. Einstellungen → Geräte & Dienste → Integration hinzufügen →
   **Homematic Multi-Status LED (Demo)** suchen.
5. Die gewünschte **Kontroll-LED** auswählen (nicht den Relaisausgang und nicht
   einen gemeinsamen Kanal aller sechs LEDs). Nur farbfähige Entitäten von
   Homematic(IP) Local werden zur Auswahl angeboten.
6. Farbfelder und Optionen ausfüllen. Für weitere LEDs oder Wandtaster die
   Integration noch einmal hinzufügen; pro Kontroll-LED gibt es einen Eintrag.

Das Repository enthält HACS-Metadaten als Vorbereitung für die spätere
Veröffentlichung. Es ist **keine offizielle HACS-Integration** und es gibt
keinen regulären Release. In dieser Demo ist die manuelle Installation vorgesehen.

## Ein Beispiel: LED 1 an der Haustür

| Farbe | Entität(en), Beispiele | Aktiver Zustand |
|---|---|---|
| Rot | binary_sensor.fenster_kueche, binary_sensor.fenster_bad | on |
| Grün | alarm_control_panel.haus | armed_away\|armed_home |
| Blau | light.aussenbeleuchtung | on |
| Gelb | cover.garagentor | open\|opening |
| Violett | input_boolean.waesche_fertig | on |
| Türkis | switch.heizung | on |
| Weiß | binary_sensor.haustuer | on |

Die Entität-IDs sind Beispiele; in der Oberfläche deine tatsächlichen Entitäten
auswählen. Die Zustandswerte sind die **internen** HA-Zustände, nicht ihre
übersetzten Anzeigen. Bei einem Fenster-Binärsensor bedeutet `on` meist offen.
Im Zweifelsfall Entwicklerwerkzeuge → Zustände prüfen.

Pro Farbe können mehrere Entitäten mit ODER-Verknüpfung ausgewählt werden.
Die Farbe ist aktiv, sobald mindestens eine davon den eingetragenen Zustand
hat. Mehrere gültige Zustände mit `|` trennen (z. B. `open|opening`).
Nicht benötigte Farbfelder einfach leer lassen. Komplexere Bedingungen oder
Zahlenvergleiche zunächst über einen Template-Binärsensor oder einen Helfer abbilden.

## Anzeigeverhalten

**42 Status-Farben je Wandtaster:** sechs einzeln konfigurierte LEDs × sieben
Farben. Jede LED zeigt die ihr zugeordneten aktiven Farben in einem eigenen
Umlauf an; sie können nicht alle gleichzeitig leuchten.

**Neu in v0.1.1:** Bei zwei oder mehr aktiven Farben (z. B. Rot und Grün)
schaltet die Integration direkt **Rot → Grün → Rot → Grün**. Sie verwendet
dafür explizite HS-Farbwerte und, falls angeboten, den Geräte-Effekt ON.
Die alte Mehrfach-Blinkoption wird nicht mehr verwendet, da sie nur dieselbe
einzelne Farbe blinken ließ. Eine zusätzlich aktivierte Farbe wird unter
Beachtung der gemeinsamen Funkbegrenzung sofort in die Anzeige aufgenommen.

- Keine Farbe aktiv: LED aus.
- Eine Farbe aktiv: Dauerlicht (Standard), optional natives Blinken.
- Mehrere Farben aktiv: zyklisch durch die aktiven Farben, ohne Dunkelpause.
  Das Gerät erhält die Farben nacheinander; natives Blinken ist nur noch bei
  einem einzigen aktiven Status optional verfügbar.
- Die Reihenfolge ist Rot, Grün, Blau, Gelb, Violett, Türkis, Weiß.
- Eine neu hinzukommende Farbe wird als Nächstes angezeigt; entfällt die
  aktuelle Farbe, springt die Anzeige zu einer noch aktiven Farbe.
- Wenn ein Eingang `unknown` oder `unavailable` ist, wird er nicht als aktiv
  gewertet. Eine ausgeschaltete LED ist daher **kein Beweis**, dass alle
  überwachten Geräte in Ordnung sind.
- Änderungen an den Statusentitäten werden ereignisgesteuert erfasst.
  Unveränderte Einzelfarben erhalten keine dauernden Wiederholbefehle.

Felder über die Konfigurationsoptionen des jeweiligen Integrations-Eintrags
ändern. Nach einer Umbenennung der LED-Entität den entsprechenden Eintrag
entfernen und neu anlegen; umbenannte Statusentitäten in den Optionen korrigieren.
Die LED bleibt beim Entladen/Entfernen im letzten Zustand; sie kann über ihre
normale Licht-Entität manuell ausgeschaltet werden. Beim nächsten Laden wird
der Soll-Zustand erneut abgeglichen. Die verwaltete LED sollte ausschließlich
dieser Integration zugeordnet sein, nicht zusätzlich einer CCU-Verknüpfung,
einer anderen Automation oder einem Sammel-LED-Kanal.

## Funkverkehr / Duty Cycle

- Zeit je Farbe: Standard 10 Sekunden, einstellbar 5–300 Sekunden. 5 Sekunden nur für kurze Tests einer einzelnen LED; bestehende Einträge behalten ihren bisherigen Wert.
- Helligkeit: Standard 35 %, einstellbar 1–100 %.
- Die Integration teilt sich zwischen allen eingerichteten LEDs ein
  Befehls-Limit von mindestens fünf Sekunden nach Abschluss eines Lichtbefehls.
  Andere Homematic-Integrationen bzw. Automationen werden davon nicht begrenzt.
  Wenn alle sechs LEDs rotieren, kann der Abstand pro LED deutlich größer werden
  (bei gleichzeitig fälligen Befehlen und sechs LEDs mindestens ungefähr 30
  Sekunden pro Runde plus Übertragungszeiten). Das ist beabsichtigt.
- Optional (empfohlen): den CCU3-Duty-Cycle-Sensor in Prozent auswählen.
  Ab 70 % (einstellbar) oder bei nicht verfügbarem/ungültigem Sensor werden
  alle Befehle dieses LED-Eintrags pausiert. Das Display bleibt dann
  möglicherweise auf seinem letzten Wert stehen. Nach Entlastung wird die
  Steuerung automatisch fortgesetzt. Wähle den Sensor bei jedem LED-Eintrag,
  der geschützt werden soll.
- Bei einem Servicefehler: frühestens nach 60 Sekunden erneut versuchen.
- Beginn zunächst mit einer einzelnen LED und längeren Haltedauern. Beobachte
  den Duty Cycle der CCU3; bei steigender Auslastung Wechsel verlangsamen,
  reduzieren oder abschalten. Kurze Wechsel bei mehreren LEDs können den
  Funkverkehr stark erhöhen.

Die Softwarebegrenzung ist kein gemessener Duty-Cycle-Wert und stellt
keine Garantie gegen eine Funküberlastung dar. Die LED ist eine Komfortanzeige,
keine sicherheitskritische Alarmierung.

## Kurzer Test am echten Gerät

1. Zunächst die betreffende LED in HA Entwicklerwerkzeuge → Aktionen testen:

   ```yaml
   action: light.turn_on
   target:
     entity_id: light.deine_kontroll_led
   data:
     hs_color: [0, 100]
     brightness_pct: 35
   ```

   Prüfe anschließend Grün, Blau, Gelb, Violett, Türkis und Weiß.
   Für natives Blinken in den Zustandsattributen `effect_list` nachsehen.
   `BLINKING_SLOW` und `ON` dürfen nur verwendet werden, wenn sie dort
   angeboten werden.
2. Zwei `input_boolean`-Helfer erstellen, Rot und Blau zuordnen und jeweils
   `on` als aktiven Zustand eintragen. Option Duty-Cycle-Sensor wählen.
3. Beide Helfer aus: LED aus. Nur Rot an: Rot leuchtet dauerhaft.
   Beide an: Rot und Blau wechseln direkt, ohne natives Blinken.
   Rot aus: Blau dauerhaft. Beide aus: LED aus.
4. Status- und CCU3-Verfügbarkeit kontrollieren. Bei einer Warnung über hohen
   Duty Cycle Wechselintervall erhöhen oder LED-Steuerung pausieren.
5. Erst danach weitere LEDs einrichten.

## Update von Demo v0.1.0

1. Neueste Dateien herunterladen und den vorhandenen Integrationsordner
   unter `custom_components/hmip_multistatus_led` damit ersetzen.
2. HA neu starten. Die vorhandenen Konfigurationseinträge bleiben erhalten.
3. In den Optionen der zu testenden LED die Haltedauer auf 10 Sekunden setzen.
   Die alte Option zur Hardware-Blinkfunktion bei mehreren Farben entfällt.
4. Zum kurzen Test zwei unterschiedliche Farben mit zwei Helfern auf "on"
   aktivieren; die LED soll beide Farben abwechselnd anzeigen.

## Diagnose: Die LED zeigt nur eine Farbe

Jeder konfigurierte LED-Eintrag besitzt einen neuen Sensor **Statusfarben**.
In Entwicklerwerkzeuge → Zustände nach dem Namen der LED und "Statusfarben"
suchen. Sein Zahlenwert gibt an, wie viele Farben Home Assistant tatsächlich
als aktiv erkennt. Zu seinen Attributen gehören:

- `active_colors`: alle aktiven Farben.
- `source_states`: interne Zustände der zugeordneten HA-Entitäten.
- `requested_color`: die als Nächstes angeforderte Farbe.
- `last_sent_color`: Farbe des zuletzt abgeschlossenen HA-Serviceaufrufs
  (keine Garantie einer physischen Bestätigung).
- `reported_hs_color`, `reported_rgb_color`, `reported_effect`:
  von Homematic(IP) Local gemeldete Werte, sofern verfügbar.
- `status`: running, waiting_for_command, duty_cycle_paused,
  target_unavailable oder retry_wait.

Wenn der Sensor nur 1 anzeigt, liegt nur ein aktiver Farbstatus vor.
Wenn er 2 anzeigt und sich `last_sent_color` abwechselt, die physische LED
aber nur eine Farbe zeigt, sind für die weitere Fehlersuche die LED-Entität,
ihre gemeldeten Attribute, die Version von Homematic(IP) Local und die
CCU-Firmware nötig. Ein einzelner Status kann über die Oberfläche auf natives
Blinken gestellt werden.

## Entwicklungsstand und Tests

Die Python-Dateien wurden syntaktisch kompiliert. Automatisierte Tests prüfen
Farbwahl (alle sieben Farben), ODER-Bedingungen, zyklische Rotation,
Einzelstatus, direkte Rot-Grün-Farbwechsel, sechs unabhängige LEDs
mit je sieben Farben (42 Farbsignale), Duty-Cycle-Schutz,
Befehlsbegrenzung sowie Ausfall, Wiederanlauf und Fehlerwiederholungen mit
einer simulierten Home-Assistant-Schnittstelle.

Teste beispielsweise nach dem Entpacken:
```sh
python -m unittest discover -s tests -v
```

Nicht geprüft: Installation in einer echten Home-Assistant-/CCU3-Umgebung,
die reale Farbzuordnung und das echte Effektverhalten dieser Gerätefirmware.
Auch die grafische Konfiguration ist noch nicht live gerendert worden.
Bitte als frühe Beta-Version behandeln.

## Technische Quellen

- Hersteller: https://homematic-ip.com/de/produkt/wandtaster-6-fach-230-v
- Homematic(IP) Local: https://github.com/SukramJ/homematicip_local
- aiohomematic Changelog (2026.1.53): https://sukramj.dev/aiohomematic/changelog/
- HA-Licht-Aktion: https://www.home-assistant.io/actions/light.turn_on/
- HA-Options-Flow: https://contributors.home-assistant.io/core/integrations/options-flow/

# Homematic Multi-Status LED

**Version:** 0.1.3

**Status:** Nur Demo – noch in Entwicklung.

> [!WARNING]
> **Dieses Repository ist ausschließlich eine experimentelle Demo (Proof of Concept).**
> Es ist keine fertig entwickelte oder produktionsreife Home-Assistant-Integration.
> Der langsame Aus-/Ein-Farbwechsel wurde in einem Praxistest beobachtet; der
> gewünschte dauerhafte Farbwechsel im Sekundentakt funktioniert bisher nicht zuverlässig.
> Die technische Umsetzbarkeit auf dem HmIP-WRC6-230 mit CCU3 ist noch nicht geklärt.
> Nur zu Entwicklungs- und Testzwecken verwenden. Kein offizielles Projekt von
> Homematic IP, eQ-3 oder Home Assistant.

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
6. Entweder **Nur LED testen (ohne Statuszuordnung)** aktivieren und bestätigen,
   oder Farbfelder und Optionen ausfüllen. Für weitere LEDs oder Wandtaster die
   Integration noch einmal hinzufügen; pro Kontroll-LED gibt es einen Eintrag.

Das Repository enthält HACS-Metadaten als Vorbereitung für die spätere
Veröffentlichung. Es ist **keine offizielle HACS-Integration** und es gibt
keinen regulären Release. In dieser Demo ist die manuelle Installation vorgesehen.

## Sofortiger LED-Schnelltest ohne Status-Entitäten (v0.1.3)

1. Integration hinzufügen, eine Kontroll-LED auswählen und **Nur LED testen
   (ohne Statuszuordnung)** aktivieren. Wenn die LED bereits eingerichtet ist,
   verwende den vorhandenen Eintrag.
2. Unter Einstellungen → Geräte & Dienste → Homematic Multi-Status LED (Demo)
   → Entitäten den passenden Testknopf auswählen (Diagnose-Entitäten).
3. **Farbtest Rot Grün** drücken. Der Test läuft bis zu 12 Sekunden lang.
   Ziel ist Rot → Grün → Rot → Grün im Sekundentakt, mit einer kurzen Dunkelpause.
   Alternativ **Farbtest alle 7 Farben** für bis zu 24 Sekunden drücken.
   Die Testgeschwindigkeit ist unabhängig vom normalen Farbintervall.
4. Der Test endet automatisch. Ein reiner Testeintrag steuert die LED erst nach
   einem bewussten Tastendruck und schaltet sie anschließend aus, sofern der
   Duty-Cycle-Schutz und die Verbindung es erlauben. Ein bestehender Eintrag
   stellt danach wieder seine Statusanzeige her.
5. Nur ein Schnelltest gleichzeitig; zwischen Teststarts liegt eine Wartezeit
   von 60 Sekunden. Teste zunächst nur eine LED, während andere LED-Einträge
   nicht rotieren. Die gemeinsame Befehlsbegrenzung beträgt im Schnelltest
   mindestens eine Sekunde nach Abschluss jedes Lichtbefehls.
6. Der Test nutzt experimentell den Gerätetimer, wenn die Aktion
   `homematicip_local.light_set_on_time` verfügbar ist. Bei einer Sekunde
   Farbintervall sind 0,75 s Leuchtdauer und 0,25 s Dunkelpause vorgesehen.
   Bei fehlender/nicht nutzbarer Timer-Aktion wird auf normale Aus-/Ein-Befehle
   zurückgefallen (ca. zwei Sekunden pro Farbwechsel plus Funklaufzeiten).
   Falls der Timer zwar akzeptiert wird, die LED aber nicht richtig wechselt,
   in den LED-Optionen **Gerätetimer für Schnellmodus nutzen** deaktivieren,
   den Kompatibilitätsmodus aktiviert lassen und erneut testen.

Wenn Rot/Grün jetzt wechseln, funktioniert die physische Farbsteuerung über HA.
Zeigt die LED auch beim Test nur eine Farbe, ist der Fehler von den
Statuszuordnungen unabhängig; dann bitte die Attribute des neuen Diagnosesensors
und die Homematic(IP)-Local-/CCU3-Version für die weitere Analyse bereitstellen.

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

**Neu in v0.1.2:** Der Kompatibilitätsmodus schaltet die LED vor einem
Farbwechsel explizit aus und wieder mit der nächsten Farbe ein. Damit wird
die Farbauswahl auch bei Geräten, die Farbänderungen im eingeschalteten Zustand
ignorieren könnten, separat ausgelöst. Dieser Modus ist standardmäßig aktiv;
wenn direkte Farbwechsel funktionieren, kann die Option
**Kompatibilitätsmodus: zwischen Farben aus- und einschalten** deaktiviert werden.
Die gemeinsame Befehlsbegrenzung bleibt erhalten. Unveränderte Statusmeldungen
dürfen wartende Farbbefehle nicht mehr unnötig abbrechen.

- Keine Farbe aktiv: LED aus.
- Eine Farbe aktiv: Dauerlicht (Standard), optional natives Blinken.
- Mehrere Farben aktiv: zyklisch durch die aktiven Farben. Im
  normalen Kompatibilitätsmodus liegt eine längere Dunkelpause zwischen den
  Farben. Im schnellen Timer-Modus entfällt der zusätzliche Ausschaltbefehl:
  das Gerät soll die LED selbst ausschalten. Natives Blinken ist nur
  bei einem einzigen aktiven Status optional verfügbar.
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

- Zeit je Farbe: Standard 10 Sekunden, einstellbar 1–300 Sekunden. Bei
  bestehenden Einträgen bleibt der bisherige Wert erhalten. Unter 5 Sekunden
  läuft die dauerhafte Rotation nur mit mindestens einem ausgewählten,
  gültigen CCU3-Duty-Cycle-Sensor. Ohne Sensor gilt weiter die langsamere
  Befehlsbegrenzung (mindestens 5 s).
- Schnellmodus: **1 Sekunde** in den LED-Optionen einstellen und
  **Gerätetimer für Schnellmodus nutzen** aktivieren. Wenn unterstützt, setzt
  Homematic(IP) Local die Einschaltdauer für die nächste Farbe vor dem
  Einschalten. Die LED soll nach dem Puls selbst erlöschen. Die nächste Farbe
  folgt mit nur einem neuen Lichtbefehl. Bei deaktiviertem/nicht verfügbarem
  Timer wird die zuvor funktionierende Aus-/Ein-Methode benutzt.
- Helligkeit: Standard 35 %, einstellbar 1–100 %.
- Die Integration teilt sich zwischen allen eingerichteten LEDs eine
  Befehlsbegrenzung: mindestens eine Sekunde im Schnellmodus und mindestens
  fünf Sekunden bei normalen Befehlen. Wartezeiten zählen ab Abschluss des
  letzten Lichtbefehls. Eine Sekunde ist daher das Ziel für eine einzelne
  LED, keine garantierte tatsächliche Wechselzeit. Lichtbefehle anderer
  Automationen sind davon nicht begrenzt. Bei sechs gleichzeitig rotierenden
  LEDs dauert eine Runde entsprechend länger; im expliziten Aus-/Ein-Modus
  werden doppelt so viele Lichtbefehle benötigt.
- Duty-Cycle-Sensor: für den Schnellmodus dauerhaft erforderlich, sonst
  empfohlen. Ab 70 % (einstellbar) oder bei nicht verfügbarem/ungültigem Sensor
  werden alle Befehle dieses LED-Eintrags pausiert. Das Display bleibt dann
  möglicherweise auf seinem letzten Wert stehen oder erlischt beim Timer.
  Nach Entlastung wird die Steuerung fortgesetzt. Wähle den Sensor bei jedem
  LED-Eintrag, der geschützt werden soll. Der kurze manuelle Test ist auch
  ohne Sensor möglich, aber nicht mit einem ausgewählten ungültigen oder
  über dem Grenzwert liegenden Sensor.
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
   Beide an: Rot und Blau wechseln, im Kompatibilitätsmodus mit Dunkelpause.
   Rot aus: Blau dauerhaft. Beide aus: LED aus.
4. Status- und CCU3-Verfügbarkeit kontrollieren. Bei einer Warnung über hohen
   Duty Cycle Wechselintervall erhöhen oder LED-Steuerung pausieren.
5. Erst danach weitere LEDs einrichten.

## Update auf Demo v0.1.3

1. Neueste Dateien herunterladen und den vorhandenen Integrationsordner
   unter `custom_components/hmip_multistatus_led` damit ersetzen.
2. HA neu starten. Die vorhandenen Konfigurationseinträge bleiben erhalten.
3. **Farbtest Rot Grün** drücken. Er läuft jetzt automatisch mit dem kurzen
   Testintervall. Wenn die Farbe nicht wechselt, in den Optionen den
   Gerätetimer deaktivieren und den Test nach der Wartezeit erneut ausführen.
4. Für schnellere dauerhafte Statuswechsel in den LED-Optionen
   **Leuchtdauer je Farbe: 1 s** und den **Duty-Cycle-Sensor** der CCU3 auswählen.
   Zunächst eine einzige LED testen; bei hohem Duty Cycle das Tempo reduzieren.

## Diagnose: Die LED zeigt nur eine Farbe

Jeder konfigurierte LED-Eintrag besitzt einen neuen Sensor **Statusfarben**.
In Entwicklerwerkzeuge → Zustände nach dem Namen der LED und "Statusfarben"
suchen. Sein Zahlenwert gibt an, wie viele Farben Home Assistant tatsächlich
als aktiv erkennt. Zu seinen Attributen gehören:

- `active_colors`: alle aktiven Farben aus tatsächlichen Statusquellen.
- `display_colors`: die momentan zu durchlaufenden Farben, einschließlich Test.
- `test_active`: ist ein manueller Farbtest aktiv?
- `test_message`: Test beendet oder Wartezeit aufgrund eines anderen Tests.
- `speed_mode`: `timer_fast`, `compatibility_fast`, `direct_fast`,
  `slow_missing_duty_sensor` oder `normal`.
- `requested_seconds_per_color`, `seconds_per_color`: konfiguriertes und
  tatsächlich für die Rotation eingeplantes Intervall (ohne Funkwartezeit).
- `last_sent_action`: zuletzt angeforderte Lichtaktion (turn_on/turn_off).
- `source_states`: interne Zustände der zugeordneten HA-Entitäten.
- `requested_color`: die als Nächstes angeforderte Farbe.
- `last_sent_color`: Farbe des zuletzt abgeschlossenen HA-Serviceaufrufs
  (keine Garantie einer physischen Bestätigung).
- `reported_hs_color`, `reported_rgb_color`, `reported_effect`:
  von Homematic(IP) Local gemeldete Werte, sofern verfügbar.
- `status`: running, waiting_for_command, dark_pause, test_ready,
  duty_cycle_paused, target_unavailable oder retry_wait.

Wenn der Sensor nur 1 anzeigt, liegt nur ein aktiver Farbstatus vor.
Wenn er 2 anzeigt und sich `last_sent_color` abwechselt, die physische LED
aber nur eine Farbe zeigt, sind für die weitere Fehlersuche die LED-Entität,
ihre gemeldeten Attribute, die Version von Homematic(IP) Local und die
CCU-Firmware nötig. Ein einzelner Status kann über die Oberfläche auf natives
Blinken gestellt werden.

## Entwicklungsstand und Tests

Die Python-Dateien wurden syntaktisch kompiliert. Automatisierte Tests prüfen
Farbwahl (alle sieben Farben), ODER-Bedingungen, zyklische Rotation,
Einzelstatus, direkte und Aus-/Ein-Rot-Grün-Farbwechsel, sechs unabhängige
LEDs mit je sieben Farben (42 Farbsignale), Testmodus ohne Statusquellen,
Testende, Duty-Cycle-Schutz, Befehlsbegrenzung sowie Ausfall, Wiederanlauf und
Fehlerwiederholungen mit einer simulierten Home-Assistant-Schnittstelle.
37 Tests wurden in der Entwicklung erfolgreich ausgeführt; ein simulierter
LED-Treiber ignoriert absichtlich Farbwechsel im eingeschalteten Zustand.
Zusätzliche Tests prüfen den simulierten Gerätetimer, das Zurücksetzen
auf Dauerlicht, den Timer-Ausfall und die gemeinsame Test-Wartezeit.

Teste beispielsweise nach dem Entpacken:
```sh
python -m unittest discover -s tests -v
```

Nicht geprüft: Installation in einer echten Home-Assistant-/CCU3-Umgebung,
die reale Farbzuordnung, die Timer-Auflösung sowie die tatsächliche
Geschwindigkeit und das echte Effektverhalten dieser Gerätefirmware.
Auch die grafische Konfiguration ist noch nicht live gerendert worden.
Bitte als frühe Beta-Version behandeln.

## Technische Quellen

- Hersteller: https://homematic-ip.com/de/produkt/wandtaster-6-fach-230-v
- Homematic(IP) Local: https://github.com/SukramJ/homematicip_local
- aiohomematic Changelog (2026.1.53): https://sukramj.dev/aiohomematic/changelog/
- Homematic(IP) Local Aktionen (Einschaltzeit): https://sukramj.dev/homematicip_local/de/features/homeassistant_actions/
- HA-Licht-Aktion: https://www.home-assistant.io/actions/light.turn_on/
- HA-Options-Flow: https://contributors.home-assistant.io/core/integrations/options-flow/

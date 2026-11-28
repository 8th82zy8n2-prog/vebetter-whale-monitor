# VeBetter Whale Monitor

Der Sammler läuft mit Python 3.11+ und curl. Er liest die öffentliche VeChainStats-Rangliste über dieselbe anonyme Seitensitzung wie die Webseite und liest die VeChainThor-Mainnet-API. Der Leser benötigt nur HTTPS-GET. In den öffentlichen Dateien stehen keine Authentifizierungsdaten. Alle Rohbeträge sind ganzzahlige Strings mit 18 Nachkommastellen.

## Betrieb

Mit `python3 publish.py` wird eine neue UTC-Tagesausgabe erzeugt. GitHub Actions startet täglich um 06:30 Uhr Europe/Berlin mit bis zu drei Sammelversuchen. status.json beschreibt den letzten Sammelversuch und den letzten gültigen Stand. Bei jeder Ausführung wird erneut live geprüft. Neuere Blöcke am selben UTC-Tag stehen unter history/YYYY-MM-DD/blocks/BLOCK. Der erste Tagesstand bleibt erhalten. Die Daten-Commits und das Pages-Artefakt entstehen nur nach erfolgreicher Prüfung. GitHub Pages muss die Quelle „GitHub Actions“ verwenden. Vor einer Veröffentlichung außerhalb von GitHub sollte der Betreiber den erzeugten Ordner dist als komplette Version austauschen.

Zur einmaligen Einrichtung das vollständige ZIP entpacken und `bash activate.sh` ausführen. Benötigt Git und GitHub CLI sowie die Berechtigung, ein öffentliches Repository und einen Workflow im eigenen Konto anzulegen. Auf einem bereits eingerichteten Repository den enthaltenen Workflow übernehmen. Die unabhängige Ausführung ist erst nach einem erfolgreichen GitHub-Actions-Lauf belegt. GitHub kann geplante Läufe verzögern. Um 08:15 Uhr Europe/Berlin prüft ein unabhängiger Ersatzlauf den öffentlich erreichbaren Status und sammelt erneut, wenn der erfolgreiche Tagesstand fehlt. Bei längerfristigen Hosting- oder Quellenausfällen bleibt der letzte gültige Stand online.

## Bestände und Vollständigkeit

Die Verträge sind in https://docs.vebetterdao.org/vebetter/b3tr-and-vot3-tokens dokumentiert. B3TR: 0x5ef79995FE8a89e0812330E4378eB2660ceDe699. VOT3: 0x76Ca782B59C74d088C7D2Cce2f211BC00836c602. Der wirtschaftliche Bestand einer Adresse ist B3TR + VOT3. Nur am VOT3-Vertrag wird das durch die VOT3-totalSupply belegte B3TR zusätzlich abgezogen. Überschüsse und vom Vertrag selbst gehaltene VOT3 bleiben erhalten. Das Ranking umfasst auch Verträge, Treasury, Börsen und Pools. Gleichstände sortieren nach Adresse. Der hypothetische Rang ist eins plus die Anzahl strikt größerer Bestände.

Die öffentliche Rangquelle ist eine Vertrauensannahme. Die Tabellen melden Ränge und Zeitstempel, keine signierte Block-ID. Der Nachweis setzt voraus, dass die beiden verwendeten Einzelränge tatsächlich einen Indexstand im geprüften Zeitfenster darstellen. Das Programm verlangt, dass die 2.000 gelesenen Tabellenbeträge in den aus On-Chain-Daten rekonstruierten Wertebereichen liegen. Das ist ein Konsistenztest, kein kryptografischer Beweis des Indexzeitpunkts.

Für jede Adresse aus den Tabellen und jede Adresse aus den Transfer-Events des Beobachtungsfensters werden beide balanceOf am selben finalisierten Block abgefragt. Das Programm spielt alle nachfolgenden Transfers bis zum Beobachtungsende nach. Für jede berührte Adresse müssen beide Endbestände mit einem erneuten balanceOf übereinstimmen. Das Ende muss auf derselben beobachteten Hauptkette liegen. Es kann jünger als die Finalitätsgrenze sein. Der veröffentlichte Bestandsblock muss final sein.

Für jeden Token wird ein öffentlicher Zeuge mit Rang r und Wert v gesucht. Mindestens r−1 bekannte Adressen müssen während des gesamten Fensters strikt über v liegen. Eine weitere unbekannte Adresse mit mehr als v hätte damit dem öffentlichen Rang widersprochen. Jede außerhalb der Kandidatenmenge liegende Adresse war im Fenster unberührt. Ihr kombinierter Bestand liegt daher höchstens bei der Summe der beiden Schranken. Der letzte veröffentlichte Bestand muss diese Summe strikt übersteigen. Dieselbe Prüfung schützt den hypothetischen Rang. Sortieren und Prüfen erfolgen mit Ganzzahlen.

Graph.vet ist im Modul collector.py als unabhängiger Prüfweg enthalten. Ein POST an https://graph.vet/subgraphs/name/vebetter/dao funktionierte. Am ersten Bestandsblock wichen sechs B3TR-Indexwerte im untersuchten Kandidatenkreis von balanceOf ab. Dieser alternative Indexstand wurde verworfen. Die Datenherkunft des aktiven Sammlers steht in jeder Ausgabe.

## Historie und Analyse

history/YYYY-MM-DD enthält den unveränderlichen Snapshot als JSON und CSV, den Bericht und die Analyse. sha256.json enthält die Dateihashes. Schreibrechte auf das Repository erlauben einem Betreiber technisch auch das Umschreiben der Git-Historie. Der Monitor selbst überschreibt keine archivierte Ausgabe. ranks stehen in den Tagesdateien. history.json enthält die verfügbaren Tage. Ungültige Datenläufe führen zu einem Fehlerstatus.

Für 1/7/30/90 Tage werden Bestandssalden auf historischem Blockstand verglichen. Bei verfügbarer Vergleichsrangliste berücksichtigt die Analyse deren Vereinigung mit der heutigen Liste, einschließlich Austritten. Sonst sind nur heutige Adressen abgedeckt. Historische Gegenbestände werden auch bei Ein- und Austritten per balanceOf ermittelt. In analysis.json stehen alle Nettoveränderungen, Ranglistenwechsel und die Veränderung der Konzentration in Prozentpunkten. Die Rangzugehörigkeit ist adressbezogen. Eine Person kann mehrere Adressen kontrollieren.

Die Bewegungsanalyse prüft die zwanzig größten Transfer-Logs mit Beteiligung heutiger Top-Adressen aus dem Tagesintervall. Die Belege stammen aus derselben Clause des erfolgreichen Mainnet-Receipts. Pool-Swaps ohne identifizierte direkte Gegenleistung werden als Poolseite ausgewiesen. Börsenlabels belegen die Richtung der Übertragung. Zweck und wirtschaftlich Berechtigter können unbekannt sein. Mehrere Logs einer Konversion können in der Liste stehen und dürfen nicht als unabhängiges Handelsvolumen addiert werden. Quellen der Vertragsnamen sind https://docs.vebetterdao.org/vebetter/smart-contracts und die beiliegenden öffentlichen Rich-List-Seiten.

## Reproduktion

Für den Live-Snapshot `WHALE_CACHE=$(mktemp -d) python3 reproduce.py dist/history/2026-11-26` ausführen. Der Befehl liest alle verwendeten öffentlichen Blockchain-Daten erneut. Der Archivbeleg proof.json enthält die öffentlichen Tabellen, die beiden Blockköpfe und keine Sitzungsdaten. Für eine historische Rückrechnung dient backfill.previous. Dabei wird der aktuelle Ausschlusswert um den Nettoabfluss jeder potenziell betroffenen Adresse korrigiert. Alle Kandidaten, die den historischen Schwellenwert erreichen könnten, werden am historischen Block abgefragt.

Die Top-Adressen und die öffentlich gemeldeten Rangzeugen erfordern die fortgesetzte Verfügbarkeit der Rich List und einer öffentlichen Thor-Node mit Historie. THOR_URL kann auf eine kompatible Archiv-Node zeigen. URLs mit Zugangsdaten dürfen nicht in THOR_URL verwendet werden, weil die öffentliche Quellenangabe den Node-URL nennt.

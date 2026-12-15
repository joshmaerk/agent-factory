# ADR 0002 — Authentifizierung und lokale Suchendpunkte

Status: Implementierung zur unabhängigen Prüfung, CI ausstehend.

Ein nicht aufgelöster Azure-Key-Vault-Verweis ist kein Geheimnis. API-Start verweigern, bevor die Datenbank initialisiert wird. Suchprofil-Registrierung und Ausführung verwenden dieselbe Endpunktvalidierung. HTTP bleibt auf die drei bereits erlaubten lokalen Hostnamen ohne Schlüssel beschränkt; Betreiber konfigurieren die Endpunkte serverseitig, keine Weiterleitungen. Keine Erweiterung des bestehenden HTTPS-Vertrauensmodells. Regressionsfälle: synthetische Key-Vault-Verweise, gültiges Token, lokale Hosts, unerlaubte HTTP-Endpunkte, Zugangsdaten/Query/Fragment und Redirect-Handler. CI und unabhängiger Review des neuen Commits erforderlich.

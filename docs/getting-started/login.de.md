# Zugang zur Plattform

## Anmelden

![Anmeldebildschirm](../assets/img/de/24_anmeldung.png)

Beim Zugriff auf die Plattform wird der Anmeldebildschirm angezeigt, in dem Sie Ihre E-Mail-Adresse und Ihr Passwort eingeben müssen.

**Schritte zur Anmeldung:**

1. Öffnen Sie Ihren Webbrowser und geben Sie die Plattform-URL ein
2. Geben Sie im Feld **E-Mail** Ihre registrierte E-Mail-Adresse ein
3. Geben Sie im Feld **Passwort** Ihr Passwort ein
4. Klicken Sie auf die Schaltfläche **Anmelden**

**Wichtiger Hinweis:** Der erste Benutzer, der sich auf der Plattform registriert, erhält automatisch die **Administrator**-Rolle, die ihm die Konfiguration des gesamten Systems ermöglicht.

## Anmeldung mit SSO (Single Sign-On)

Wenn Ihre Organisation SSO konfiguriert hat, erscheint unterhalb des Passwortformulars auf der Anmeldeseite eine Schaltfläche **Anmelden mit [Anbieter]**. Die Beschriftung der Schaltfläche zeigt den konfigurierten Anbieternamen an (z.B. «Anmelden mit Microsoft», «Anmelden mit Okta», «Anmelden mit SSO»).

**Schritte zur Anmeldung mit SSO:**

1. Öffnen Sie Ihren Webbrowser und geben Sie die Plattform-URL ein
2. Klicken Sie auf die Schaltfläche **Anmelden mit [Anbieter]**
3. Sie werden zur Anmeldeseite Ihres Identitätsanbieters weitergeleitet (z.B. Microsoft Entra ID, Google Workspace, Okta oder der OIDC-Anbieter Ihrer Organisation)
4. Authentifizieren Sie sich mit Ihren Unternehmensanmeldedaten
5. Nach erfolgreicher Authentifizierung werden Sie zurück zu Turbo EA weitergeleitet und automatisch angemeldet

**Hinweise:**

- Wenn Ihr Konto noch nicht in Turbo EA existiert, wird es bei der ersten SSO-Anmeldung automatisch erstellt (sofern die Selbstregistrierung aktiviert ist) oder mit einer zuvor erstellten Einladung verknüpft
- Wenn ein Administrator Sie bereits per E-Mail eingeladen hat, wird Ihre SSO-Anmeldung mit diesem Konto verknüpft und Sie erhalten die zugewiesene Rolle
- SSO-Benutzer können zusätzlich ein lokales Passwort als Fallback haben, sofern dies vom Administrator konfiguriert wurde

## Neue Benutzer registrieren

Wenn Sie die Plattform zum ersten Mal nutzen, können Sie sich registrieren, indem Sie auf «Registrieren» klicken. Administratoren können Benutzer auch über die Administrationsoberfläche einladen (siehe [Benutzer & Rollen](../admin/users.md)).

## Orientierung in der Navigation

Nach der Anmeldung folgt die Hauptnavigation dieser Reihenfolge:

| Menü | Inhalt |
|---|---|
| **Dashboard** | Ihr Dashboard und Arbeitsbereich |
| **Inventar** | Karten des Metamodells |
| **Berichte** | Berichte; **Kosten & Lizenzen** gruppiert **Entwicklungskosten**, **Betriebskosten**, **Lizenzierung** und **End of Life** |
| **Architektur → Geschäft** | **Wertschöpfungskette**, **Kundenreise**, **Geschäftsprozessmanagement** und **Business-Diagramm** |
| **Architektur → Anwendungen** | **Data Modeller**, **Datenfluss**, installierte Anwendungserweiterungen wie **What-if Analysis** und **Anwendungsdiagramm** |
| **Architektur → Technologie** | **Technologie-Diagramm** |
| **Architektur → Diagramme** | Allgemeine Diagrammgalerie |
| **Projektmanagement → Projektliste** | Der bestehende Arbeitsbereich Projektstammliste |
| **Governance** | **Unternehmensarchitektur**, **Risiko** und **Compliance** sowie installierte Governance-Erweiterungen |

![Architektur-Navigationsmenü](../assets/img/de/109_navigation_architektur.png)

**Kundenreise** öffnet eine Seite im Aufbau. Auch **Datenfluss** ist noch in Arbeit. What-if Analysis erscheint nur, wenn die Erweiterung installiert und für Ihre Rolle verfügbar ist. Menüs und Inhalte richten sich nach Ihren Berechtigungen und den aktivierten Modulen; leere Gruppen werden ausgeblendet.

Öffnen Sie am Desktop ein Menü und dessen Untermenüs, um eine Seite zu erreichen. Auf kleineren Bildschirmen öffnen Sie dieselben Gruppen in der Navigationsleiste. **Aufgaben** bleibt ein Serviceeintrag; **Admin**, Kontoeinstellungen, Suche und Benachrichtigungen bleiben an ihrem bisherigen Platz. Unter **Governance** öffnet **Unternehmensarchitektur** den bestehenden Governance-Bereich mit Prinzipien und Entscheidungen; Risiko und Compliance öffnen ihre jeweiligen Bereiche direkt.

## Sprache ändern

Die Plattform unterstützt acht Sprachen. Um die Sprache zu ändern:

1. Klicken Sie auf Ihr Profilsymbol (rechte obere Ecke)
2. Wählen Sie **Sprache**
3. Wählen Sie die gewünschte Sprache:
   - English
   - Español
   - Français
   - Deutsch
   - Italiano
   - Português
   - 中文 (Chinese)
   - Русский (Russian)

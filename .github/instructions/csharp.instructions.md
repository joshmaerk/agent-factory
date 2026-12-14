---
name: csharp
description: "Engineering-Standard f\u00fcr csharp"
applyTo: "**/*.cs,**/*.csproj,**/*.cdsproj"
---
# csharp

C#/.NET nur bei echtem Bedarf; vorhandenes .NET Framework 4.6.2 des Solution-Projekts nicht eigenmächtig ändern. Prüfe Plugin-Runtime separat. Kleine Methoden, Nullable nur wenn unterstützt, ITracingService ohne PII, minimaler Dataverse-ColumnSet, keine externen langen Aufrufe im synchronen Plugin; keine rekursiven Updates, kein hartcodierter Tenant. Build und Analyzer nach lokaler Version.

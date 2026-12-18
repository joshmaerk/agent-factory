# Azure App Service — code deployment (no custom Docker image)

Prepared, not deployed to a real tenant. Single operator, synthetic/public data only until reviewed. Requires Azure CLI with Bicep, Python 3.12, Node.js 22, existing resource group, App Service integration subnet delegated to Microsoft.Web/serverFarms with Microsoft.Storage service endpoint and routing/DNS to a dedicated Azure Database for PostgreSQL Flexible Server (private access). Existing RBAC-enabled Key Vault in the same RG; its network must allow the app's identity and VNet. Create the dedicated database/schema owner and DSN with sslmode=verify-full (and trusted CA, e.g. sslrootcert=system if supported by your libpq). Use a non-admin database account with schema DDL rights, not server admin. Store DSN and a random 32-byte token in Key Vault via your approved secret-management process. Do not put secret values in parameters or command history. Managed identity is used for Blob/Table, PostgreSQL currently uses the Key Vault-referenced DSN.

The template creates B1 Linux Python App Service plan, single Web App with Always On, system-assigned identity, HTTPS-only and narrow client/SCM IP restrictions, StorageV2 with shared keys and public blobs disabled, VNet service endpoint ACL, documents container and DocumentCatalog table. Scoped RBAC role assignments for the container, table and vault. Storage uses service endpoints, not Private Link; the existing PostgreSQL/network/Key Vault are prerequisites rather than automatically provisioned. B1 is a starting SKU, check regional availability and capacity. No autoscale or deployment slots against the same DB. On App Service Microsoft manages the underlying runtime; this is ZIP/code deployment, not custom container deployment.

## Steps
From portable/:
1. Copy azure/parameters.example.json to a private file and set real resource names, secret URIs and approved client IP range. Use Azure CLI login and select subscription explicitly. Review what-if:
   python azure/deploy.py what-if --group YOUR_RG --app YOUR_APP --parameters azure/parameters.local.json
2. Only after reviewing costs and changes:
   python azure/deploy.py infra --group YOUR_RG --app YOUR_APP --parameters azure/parameters.local.json --apply
3. Build code-only package:
   python azure/package.py azure/factory.zip
4. Deploy:
   python azure/deploy.py code --group YOUR_RG --app YOUR_APP --package azure/factory.zip --apply
5. Verify Key Vault references resolved, PostgreSQL connectivity and TLS, app health and token login, synthetic factory job and RAG upload/retrieval, Blob original and Table row. Confirm app and SCM access are restricted. Role propagation may require waiting/restart; do not broaden access to work around it. Inspect logs without exposing secrets.

The supervisor runs one Uvicorn process and one agent worker, both with the same SQL state. It stops both if either exits. Start in mock mode. Review model provider/embedding/search settings before switching to live. Do not enable Ollama host networking on Azure. Always On does not guarantee scheduling SLA; restarts can interrupt calls. Scale-out and slots require a future dedicated distributed worker design.

## Data architecture
PostgreSQL is authoritative for transactions, grants, workflow history and SQL vectors; no SQLite on Azure network filesystem. New document uploads archive raw bytes under originals/<sha256> in Blob and write metadata to DocumentCatalog Table. SQL insert occurs only after archive operations succeed; an interrupted import may leave unreferenced blobs/table rows. Do not treat the table as an ACL or authoritative catalog. No direct browser storage access. SQL backups/PITR and Blob retention are separate; Azure restore/reconciliation must be validated before production. Existing Qdrant documents must be reimported into SQL index, no silent vector migration. No Azure cloud tests performed; CI validates package and infrastructure syntax only. Azure costs incurred only when you explicitly deploy.

A standalone host holds a PostgreSQL session advisory lock to prevent overlapping native host lifetimes. Do not run Docker workers against that same database at the same time. Worker-only chat and MCP credentials are not forwarded to the API child. VNet Route All is enabled; validate firewall/NSG egress for package installation, Key Vault, managed identity, storage and configured model endpoints. Windows/macOS startup and ZIP/Bicep checks are exercised separately in CI; live Azure provisioning remains untested.

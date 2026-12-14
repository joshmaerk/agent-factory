# PostgreSQL migration – design, not implemented

SQLite remains the only supported runtime in RC2. Never substitute a PostgreSQL connection string for FACTORY_DB.

## Planned cutover
1. Freeze scheduling and stop all services. Verify cold SQLite and Qdrant backup; preserve original volumes.
2. Run scripts/migration-assessment.py against a local recovered SQLite copy. Require quick_check and foreign_key_check success. Capture table counts and column/key inventory.
3. Introduce explicit dialect-aware persistence and migrations. Replace SQLite-specific PRAGMA, row factories, placeholders, BEGIN IMMEDIATE, autoincrement, upserts and schema checks. Design atomic claims with row locks and global single-worker constraints. Preserve immutable IDs, digests and evidence.
4. Provision a separate PostgreSQL database and user (no public port), import in foreign-key order; verify counts, constraints, canonical digests, sequences and Qdrant references. Do not copy secrets into reports.
5. Test cancellation, concurrent claims, leases, workflow handoffs, grants, revocation, retries, backup/restore and crash recovery on PostgreSQL before cutover.
6. Only after explicit review start the PostgreSQL deployment. Rollback before accepting new writes by restarting the original stopped SQLite stack. After new writes, reverse migration requires a separate validated plan; never imply lossless automatic rollback.

Inventory command: python scripts/migration-assessment.py /path/to/recovered/factory.sqlite3

No row content is exported by the inventory. It is not a migration or proof of PostgreSQL compatibility.

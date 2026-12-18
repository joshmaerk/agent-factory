"""Optional Azure originals/catalog. SQL is authoritative for documents and grants."""
import os
import re
def enabled():
    return bool(os.getenv("FACTORY_AZURE_STORAGE_ACCOUNT"))

def archive_document(doc_id,collection_id,name,sha,data,data_class):
    if not enabled(): return
    account=os.environ["FACTORY_AZURE_STORAGE_ACCOUNT"]
    if not re.fullmatch(r"[a-z0-9]{3,24}",account):raise ValueError("Invalid Azure storage account")
    from azure.identity import ManagedIdentityCredential
    from azure.storage.blob import BlobClient,ContentSettings
    from azure.data.tables import TableClient
    from azure.core.exceptions import ResourceExistsError
    credential=ManagedIdentityCredential()
    try:
        # Content-addressed original, no public access or browser SAS.
        key="originals/"+sha
        blob=BlobClient(account_url="https://"+account+".blob.core.windows.net",
                        container_name="documents",blob_name=key,credential=credential,retry_total=2,
                        connection_timeout=10,read_timeout=20)
        with blob:
            try: blob.upload_blob(data,overwrite=False,metadata={"sha256":sha},content_settings=ContentSettings(content_type="application/octet-stream"))
            except ResourceExistsError:
                props=blob.get_blob_properties()
                if props.size!=len(data) or props.metadata.get("sha256")!=sha:raise ValueError("Archive metadata mismatch")
        with TableClient(endpoint="https://"+account+".table.core.windows.net",table_name="DocumentCatalog",
                         credential=credential,retry_total=2,connection_timeout=10,read_timeout=20) as table:
            table.create_entity({"PartitionKey":collection_id,"RowKey":doc_id,"Name":name,
                                 "Sha256":sha,"BlobName":key,"DataClass":data_class,"Bytes":len(data)})
    finally: credential.close()

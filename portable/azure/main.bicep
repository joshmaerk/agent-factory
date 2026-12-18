targetScope = 'resourceGroup'
@description('Globally unique Web App name')
param appName string
@minLength(3)
@maxLength(24)
param storageName string
param location string = resourceGroup().location
param planName string = '${appName}-plan'
@description('Existing Key Vault in this resource group with Azure RBAC enabled')
param vaultName string
@description('Secret URI of dedicated PostgreSQL DSN, including sslmode=verify-full')
param postgresSecretUri string
@description('Secret URI of randomly generated application token (at least 24 characters)')
param tokenSecretUri string
@description('Existing App Service delegated subnet with Microsoft.Storage service endpoint and access to private PostgreSQL and DNS')
param integrationSubnetId string
@description('Explicit allowed client and deployment CIDR, e.g. company VPN egress /32')
param allowedClientCidr string

resource vault 'Microsoft.KeyVault/vaults@2023-07-01' existing = {
  name: vaultName
}
resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: storageName
  location: location
  kind: 'StorageV2'
  sku: {
    name: 'Standard_LRS'
  }
  properties: {
    allowBlobPublicAccess: false
    allowSharedKeyAccess: false
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
    publicNetworkAccess: 'Enabled'
    networkAcls: {
      bypass: 'None'
      defaultAction: 'Deny'
      virtualNetworkRules: [
        {
          id: integrationSubnetId
          action: 'Allow'
        }
      ]
    }
  }
}
resource blobs 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
  parent: storage
  name: 'default'
  properties: {
    deleteRetentionPolicy: {
      enabled: true
      days: 14
    }
    containerDeleteRetentionPolicy: {
      enabled: true
      days: 14
    }
  }
}
resource documents 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobs
  name: 'documents'
  properties: {
    publicAccess: 'None'
  }
}
resource tables 'Microsoft.Storage/storageAccounts/tableServices@2023-05-01' = {
  parent: storage
  name: 'default'
}
resource catalog 'Microsoft.Storage/storageAccounts/tableServices/tables@2023-05-01' = {
  parent: tables
  name: 'DocumentCatalog'
}
resource plan 'Microsoft.Web/serverfarms@2023-12-01' = {
  name: planName
  location: location
  kind: 'linux'
  sku: {
    name: 'B1'
    capacity: 1
  }
  properties: {
    reserved: true
  }
}
resource app 'Microsoft.Web/sites@2023-12-01' = {
  name: appName
  location: location
  kind: 'app,linux'
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    serverFarmId: plan.id
    httpsOnly: true
    virtualNetworkSubnetId: integrationSubnetId
    siteConfig: {
      linuxFxVersion: 'PYTHON|3.12'
      appCommandLine: 'bash startup.sh'
      alwaysOn: true
      vnetRouteAllEnabled: true
      minTlsVersion: '1.2'
      ftpsState: 'Disabled'
      http20Enabled: true
      healthCheckPath: '/api/health'
      ipSecurityRestrictionsDefaultAction: 'Deny'
      scmIpSecurityRestrictionsUseMain: true
      ipSecurityRestrictions: [
        {
          name: 'Approved client network'
          ipAddress: allowedClientCidr
          priority: 100
          action: 'Allow'
        }
      ]
      appSettings: [
        {
          name: 'SCM_DO_BUILD_DURING_DEPLOYMENT'
          value: 'true'
        }
        {
          name: 'FACTORY_DEPLOYMENT'
          value: 'azure'
        }
        {
          name: 'FACTORY_VECTOR_BACKEND'
          value: 'sql'
        }
        {
          name: 'FACTORY_PROVIDER'
          value: 'mock'
        }
        {
          name: 'SEARCH_PROVIDER'
          value: 'disabled'
        }
        {
          name: 'FACTORY_MODEL_CONCURRENCY'
          value: '1'
        }
        {
          name: 'FACTORY_AZURE_STORAGE_ACCOUNT'
          value: storage.name
        }
        {
          name: 'FACTORY_POSTGRES_DSN'
          value: '@Microsoft.KeyVault(SecretUri=${postgresSecretUri})'
        }
        {
          name: 'FACTORY_TOKEN'
          value: '@Microsoft.KeyVault(SecretUri=${tokenSecretUri})'
        }
      ]
    }
  }
}
resource blobRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: documents
  name: guid(documents.id,app.id,'blob-contributor')
  properties: {
    principalId: app.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions','ba92f5b4-2d11-453d-a403-e96b0029c9fe')
  }
}
resource tableRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: catalog
  name: guid(catalog.id,app.id,'table-contributor')
  properties: {
    principalId: app.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions','0a9a7e1f-b9d0-4cc4-a60d-0319b160aaa3')
  }
}
resource vaultRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: vault
  name: guid(vault.id,app.id,'secrets-user')
  properties: {
    principalId: app.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions','4633458b-17de-408a-b874-0445c86b69e6')
  }
}
output appUrl string = 'https://${app.properties.defaultHostName}'

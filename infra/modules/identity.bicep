
@description('Azure region for the managed identity.')
param location string

@description('Name of the user-assigned managed identity.')
param identityName string

@description('Resource governance tags.')
param tags object

resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: identityName
  location: location
  tags: tags
}

output resourceId string = identity.id
output principalId string = identity.properties.principalId
output clientId string = identity.properties.clientId
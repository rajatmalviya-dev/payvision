
@description('Azure region for the container registry.')
param location string

@description('Globally unique container registry name.')
param registryName string

@description('Container registry pricing tier.')
@allowed([
  'Basic'
  'Standard'
])
param skuName string = 'Standard'

@description('Resource governance tags.')
param tags object

resource registry 'Microsoft.ContainerRegistry/registries@2025-11-01' = {
  name: registryName
  location: location
  tags: tags
  sku: {
    name: skuName
  }
  properties: {
    adminUserEnabled: false
    anonymousPullEnabled: false
    publicNetworkAccess: 'Enabled'
    roleAssignmentMode: 'LegacyRegistryPermissions'
    policies: {
      azureADAuthenticationAsArmPolicy: {
        status: 'enabled'
      }
    }
  }
}

output resourceId string = registry.id
output name string = registry.name
output loginServer string = registry.properties.loginServer

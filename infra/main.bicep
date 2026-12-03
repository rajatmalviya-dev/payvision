
targetScope = 'resourceGroup'

@description('Azure deployment region.')
param location string = resourceGroup().location

@description('Deployment environment.')
@allowed([
  'dev'
  'demo'
])
param environment string = 'demo'

@description('Azure Container Registry pricing tier.')
@allowed([
  'Basic'
  'Standard'
])
param registrySku string = 'Standard'

var resourcePrefix = 'payvision-${environment}'

var registryName = 'payvision${uniqueString(resourceGroup().id)}'

var tags = {
  project: 'payvision'
  environment: environment
  managedBy: 'bicep'
  purpose: 'ai-engineering-portfolio'
}

module registry './modules/registry.bicep' = {
  name: 'deploy-container-registry'
  params: {
    location: location
    registryName: registryName
    skuName: registrySku
    tags: tags
  }
}

module runtimeIdentity './modules/identity.bicep' = {
  name: 'deploy-runtime-identity'
  params: {
    location: location
    identityName: '${resourcePrefix}-runtime-mi'
    tags: tags
  }
}

module registryAccess './modules/rbac.bicep' = {
  name: 'deploy-registry-access'
  params: {
    registryName: registry.outputs.name
    principalId: runtimeIdentity.outputs.principalId
  }
}

output registryResourceId string = registry.outputs.resourceId
output registryNameOutput string = registry.outputs.name
output registryLoginServer string = registry.outputs.loginServer

output runtimeIdentityResourceId string = runtimeIdentity.outputs.resourceId
output runtimeIdentityPrincipalId string = runtimeIdentity.outputs.principalId
output runtimeIdentityClientId string = runtimeIdentity.outputs.clientId

output registryPullRoleAssignmentId string = registryAccess.outputs.roleAssignmentId

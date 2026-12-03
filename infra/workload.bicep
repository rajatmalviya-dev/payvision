
targetScope = 'resourceGroup'

@description('Azure deployment region.')
param location string = resourceGroup().location

@description('Deployment environment.')
@allowed([
  'dev'
  'demo'
])
param environment string = 'demo'

@description('Registry login server from the foundation deployment.')
param registryLoginServer string

@description('Managed identity resource ID from the foundation deployment.')
param runtimeIdentityResourceId string

@description('Approved API image digest, including sha256 prefix.')
@minLength(71)
@maxLength(71)
param apiImageDigest string

@description('Approved frontend image digest, including sha256 prefix.')
@minLength(71)
@maxLength(71)
param frontendImageDigest string

@description('Microsoft Entra directory tenant ID.')
@minLength(36)
@maxLength(36)
param entraTenantId string

@description('Frontend authentication application client ID.')
@minLength(36)
@maxLength(36)
param entraClientId string

@description('Frontend authentication application secret.')
@secure()
@minLength(1)
param entraClientSecret string

@description('Approved Entra user object IDs.')
@minLength(1)
param allowedUserObjectIds array

var resourcePrefix = 'payvision-${environment}'

var apiImageReference = '${registryLoginServer}/payvision-api@${apiImageDigest}'

var frontendImageReference = '${registryLoginServer}/payvision-frontend@${frontendImageDigest}'

var tags = {
  project: 'payvision'
  environment: environment
  managedBy: 'bicep'
  purpose: 'ai-engineering-portfolio'
}

module hostingEnvironment './modules/environment.bicep' = {
  name: 'deploy-hosting-environment'
  params: {
    location: location
    environmentName: '${resourcePrefix}-env'
    tags: tags
  }
}

module inferenceApi './modules/api.bicep' = {
  name: 'deploy-inference-api'
  params: {
    location: location
    appName: '${resourcePrefix}-api'
    environmentResourceId: hostingEnvironment.outputs.resourceId
    registryLoginServer: registryLoginServer
    runtimeIdentityResourceId: runtimeIdentityResourceId
    imageReference: apiImageReference
    tags: tags
  }
}

module frontend './modules/frontend.bicep' = {
  name: 'deploy-frontend'
  params: {
    location: location
    appName: '${resourcePrefix}-frontend'
    environmentResourceId: hostingEnvironment.outputs.resourceId
    registryLoginServer: registryLoginServer
    runtimeIdentityResourceId: runtimeIdentityResourceId
    imageReference: frontendImageReference
    apiBaseUrl: 'https://${inferenceApi.outputs.fqdn}'
    tags: tags
    entraTenantId: entraTenantId
    entraClientId: entraClientId
    entraClientSecret: entraClientSecret
    allowedUserObjectIds: allowedUserObjectIds
  }
}

output environmentResourceId string = hostingEnvironment.outputs.resourceId
output environmentName string = hostingEnvironment.outputs.name

output apiResourceId string = inferenceApi.outputs.resourceId
output apiName string = inferenceApi.outputs.name
output apiFqdn string = inferenceApi.outputs.fqdn

output frontendResourceId string = frontend.outputs.resourceId
output frontendName string = frontend.outputs.name
output frontendFqdn string = frontend.outputs.fqdn

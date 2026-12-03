
@description('Name of the container registry.')
param registryName string

@description('Object ID of the runtime managed identity.')
param principalId string

// Built-in AcrPull role for RBAC-only registries.
var acrPullRoleId = '7f951dda-4ed3-4680-a7ca-43fe172d538d'

resource registry 'Microsoft.ContainerRegistry/registries@2025-11-01' existing = {
  name: registryName
}

resource acrPullRole 'Microsoft.Authorization/roleDefinitions@2022-04-01' existing = {
  scope: subscription()
  name: acrPullRoleId
}

resource pullAssignment 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(registry.id, principalId, acrPullRoleId)
  scope: registry
  properties: {
    roleDefinitionId: acrPullRole.id
    principalId: principalId
    principalType: 'ServicePrincipal'
  }
}

output roleAssignmentId string = pullAssignment.id


@description('Azure deployment region.')
param location string

@description('Frontend Container App name.')
param appName string

@description('Container Apps environment resource ID.')
param environmentResourceId string

@description('Azure Container Registry login server.')
param registryLoginServer string

@description('Managed identity resource ID for image pulls.')
param runtimeIdentityResourceId string

@description('Immutable frontend container image reference.')
param imageReference string

@description('Internal HTTPS URL of the inference API.')
param apiBaseUrl string

@description('Resource governance tags.')
param tags object

@description('Microsoft Entra directory tenant ID.')
@minLength(36)
@maxLength(36)
param entraTenantId string

@description('Application client ID for frontend authentication.')
@minLength(36)
@maxLength(36)
param entraClientId string

@description('Client secret for the Entra application registration.')
@secure()
@minLength(1)
param entraClientSecret string

@description('Approved user object IDs in the Entra tenant.')
@minLength(1)
param allowedUserObjectIds array

var authSecretName = 'entra-client-secret'

resource frontendApp 'Microsoft.App/containerApps@2025-01-01' = {
  name: appName
  location: location
  tags: tags

  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${runtimeIdentityResourceId}': {}
    }
  }

  properties: {
    environmentId: environmentResourceId
    workloadProfileName: 'Consumption'

    configuration: {
      activeRevisionsMode: 'Single'
      secrets: [
      {
        name: authSecretName
        value: entraClientSecret
      }
      ]

      identitySettings: [
        {
          identity: runtimeIdentityResourceId
          lifecycle: 'None'
        }
      ]

      registries: [
        {
          server: registryLoginServer
          identity: runtimeIdentityResourceId
        }
      ]

      ingress: {
        external: false
        targetPort: 8501
        transport: 'http'
        allowInsecure: false
      }
    }

    template: {
      containers: [
        {
          name: 'payvision-frontend'
          image: imageReference

          resources: {
            cpu: json('0.25')
            memory: '0.5Gi'
          }

          env: [
            {
              name: 'PAYVISION_API_URL'
              value: apiBaseUrl
            }
          ]

          probes: [
            {
              type: 'Startup'
              httpGet: {
                path: '/_stcore/health'
                port: 8501
              }
              initialDelaySeconds: 5
              periodSeconds: 5
              timeoutSeconds: 3
              failureThreshold: 24
            }
            {
              type: 'Liveness'
              httpGet: {
                path: '/_stcore/health'
                port: 8501
              }
              periodSeconds: 15
              timeoutSeconds: 5
              failureThreshold: 3
            }
            {
              type: 'Readiness'
              httpGet: {
                path: '/_stcore/health'
                port: 8501
              }
              periodSeconds: 10
              timeoutSeconds: 5
              failureThreshold: 3
            }
          ]
        }
      ]

      scale: {
        minReplicas: 0
        maxReplicas: 1

        rules: [
          {
            name: 'http-requests'
            http: {
              metadata: {
                concurrentRequests: '1'
              }
            }
          }
        ]
      }
    }
  }
}


resource frontendAuth 'Microsoft.App/containerApps/authConfigs@2025-01-01' = {
  parent: frontendApp
  name: 'current'

  properties: {
    platform: {
      enabled: true
    }

    globalValidation: {
      unauthenticatedClientAction: 'RedirectToLoginPage'
      excludedPaths: []
    }

    httpSettings: {
      requireHttps: true
    }

    identityProviders: {
      azureActiveDirectory: {
        enabled: true

        registration: {
          clientId: entraClientId
          clientSecretSettingName: authSecretName
          openIdIssuer: uri(environment().authentication.loginEndpoint, '${entraTenantId}/v2.0')
        }

        validation: {
          allowedAudiences: [
            entraClientId
          ]

          defaultAuthorizationPolicy: {
            allowedPrincipals: {
              identities: allowedUserObjectIds
            }
          }
        }
      }
    }

    login: {
      tokenStore: {
        enabled: false
      }
    }
  }
}


output resourceId string = frontendApp.id
output name string = frontendApp.name
output fqdn string = frontendApp.properties.configuration.ingress.fqdn

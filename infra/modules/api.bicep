
@description('Azure deployment region.')
param location string

@description('Inference API Container App name.')
param appName string

@description('Container Apps environment resource ID.')
param environmentResourceId string

@description('Azure Container Registry login server.')
param registryLoginServer string

@description('Managed identity resource ID for image pulls.')
param runtimeIdentityResourceId string

@description('Immutable API container image reference.')
param imageReference string

@description('Resource governance tags.')
param tags object

resource apiApp 'Microsoft.App/containerApps@2025-01-01' = {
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
        targetPort: 8000
        transport: 'http'
        allowInsecure: false
      }
    }

    template: {
      containers: [
        {
          name: 'payvision-api'
          image: imageReference

          resources: {
            cpu: 3
            memory: '6Gi'
          }

          env: [
            {
              name: 'PAYVISION_DEVICE'
              value: 'cpu'
            }
            {
              name: 'PAYVISION_RELEASE_DIR'
              value: '/opt/payvision-release'
            }
            {
              name: 'HF_HUB_OFFLINE'
              value: '1'
            }
            {
              name: 'TRANSFORMERS_OFFLINE'
              value: '1'
            }
            {
              name: 'HF_HUB_DISABLE_TELEMETRY'
              value: '1'
            }
            {
              name: 'TOKENIZERS_PARALLELISM'
              value: 'false'
            }
            {
              name: 'OMP_NUM_THREADS'
              value: '2'
            }
            {
              name: 'MKL_NUM_THREADS'
              value: '2'
            }
            {
              name: 'PAYVISION_MAX_UPLOAD_BYTES'
              value: '10485760'
            }
            {
              name: 'PAYVISION_MAX_IMAGE_PIXELS'
              value: '12000000'
            }
            {
              name: 'PAYVISION_UPLOAD_TIMEOUT_SECONDS'
              value: '15'
            }
          ]

          probes: [
            {
              type: 'Startup'
              httpGet: {
                path: '/health/ready'
                port: 8000
              }
              initialDelaySeconds: 5
              periodSeconds: 5
              timeoutSeconds: 3
              failureThreshold: 48
            }
            {
              type: 'Liveness'
              httpGet: {
                path: '/health/live'
                port: 8000
              }
              periodSeconds: 15
              timeoutSeconds: 5
              failureThreshold: 3
            }
            {
              type: 'Readiness'
              httpGet: {
                path: '/health/ready'
                port: 8000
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

output resourceId string = apiApp.id
output name string = apiApp.name
output fqdn string = apiApp.properties.configuration.ingress.fqdn

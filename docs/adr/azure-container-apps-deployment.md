
# ADR: Azure Container Apps Deployment Architecture

## Status

Accepted for local infrastructure implementation.

Cloud deployment remains pending financial approval and
runtime validation.

Decision date: 2026-12-03.

## Context

PayVision is a multimodal receipt extraction system using
a fine-tuned SmolVLM model, a FastAPI inference service
and a Streamlit frontend.

The deployment architecture must support:

- Self-contained model releases.
- Immutable container image references.
- Secure access to the demonstration application.
- Reproducible infrastructure.
- Bounded resource consumption.
- Automated infrastructure regression testing.
- Operational documentation and rollback procedures.
- Minimal financial exposure for a portfolio deployment.

Local container measurements observed an API memory peak
of approximately 3.73 GiB.

The deployment target is a low-traffic demonstration
environment, not a high-availability payment processing system.

## Alternatives considered

### Azure Virtual Machines

Advantages:

- Full operating system and runtime control.
- Eligible free burstable VM offerings.

Disadvantages:

- Additional operating system maintenance.
- Manual service supervision and networking.
- More responsibility for security patching.
- Potential memory and CPU constraints on free VM sizes.

### Azure Kubernetes Service

Advantages:

- Extensive workload orchestration capabilities.
- Flexible networking and deployment patterns.

Disadvantages:

- Unnecessary operational complexity for two services.
- Worker node and supporting resource costs.
- Greater infrastructure maintenance requirements.

### Azure Container Apps

Advantages:

- Managed container hosting.
- Consumption-based resource allocation.
- Scale-to-zero support.
- Managed identity integration.
- Built-in authentication.
- Internal service communication.
- Revision-based deployment.

Disadvantages:

- Cold-start latency.
- Platform-specific configuration.
- Shared subscription-level consumption allowances.
- Limited infrastructure control compared with VMs.

## Decision

Use Azure Container Apps with a workload profiles environment
containing only the Consumption workload profile.

Deploy the following components:

- FastAPI inference API: 3 vCPU and 6 GiB memory.
- Streamlit frontend: 0.25 vCPU and 0.5 GiB memory.
- Minimum replicas: zero.
- Maximum replicas: one.
- Single active revision per application.
- Internal API ingress.
- Initially internal frontend ingress.
- Microsoft Entra authentication with explicit user authorization.
- Standard Azure Container Registry.
- User-assigned managed identity for registry image pulls.

The Standard registry tier is selected based on the displayed
subscription free-service benefit and published Azure offer.

Use Bicep for infrastructure definitions.

Separate foundation infrastructure from workload deployment
so that approved container images can be published before
deploying the applications.

Use registry manifest digests rather than mutable image tags.

Package model weights and adapters into the inference release
image to eliminate runtime model downloads.

## Security and governance

Disable registry admin credentials and anonymous image pulls.

Scope the AcrPull role assignment to the registry.

Use the managed identity for image pulls without exposing
it to application containers.

Keep the inference API internal.

Require authentication and explicit user authorization before
enabling external frontend access.

Use secure parameters for authentication credentials.

Do not store credentials or subscription identifiers in Git.

Require infrastructure compilation and regression tests.

Require vulnerability review of the exact release images.

Require an approved subscription and enabled spending limit
under the current local financial policy.

## Consequences

Positive consequences:

- Reduced infrastructure maintenance.
- Reusable deployment patterns.
- Reproducible infrastructure configuration.
- Reduced idle compute consumption.
- Passwordless registry authentication.
- Explicit release and security gates.
- Separation of application and infrastructure testing.

Trade-offs:

- Scale-to-zero introduces cold starts.
- CPU inference is slower than local GPU inference.
- A single replica limits availability and throughput.
- Platform-specific authentication requires runtime testing.
- Internal network isolation is not equivalent to
  service-to-service authentication.
- Persistent centralized logging is initially disabled.
- Registry and supporting services may incur charges
  independently of application replica runtime.

## Validation evidence

- Bicep foundation and workload templates compile locally.
- Authentication templates compile without reported warnings.
- Infrastructure regression tests include positive and
  negative security scenarios.
- Financial preflight rejects disabled spending limits.
- Infrastructure tests run without ML dependencies.
- Original GPU development environment remains independent.

The infrastructure CI workflow requires no Azure credentials.

Azure deployment, runtime authorization, regional capacity,
cold-start performance and actual billing remain unverified.

## Future considerations

- Shared registry lifecycle across portfolio projects.
- Authenticated service-to-service API communication.
- Cost-controlled persistent monitoring.
- Cloud latency and resource benchmarking.
- Workload identity federation for controlled deployment.
- Release rollback validation.
- Availability and scaling changes based on measured demand.

## Related documentation

- [Azure deployment runbook](../azure-deployment-runbook.md)
- [Model release documentation](../model-release.md)
- [Container security hardening](../security-hardening.md)


# PayVision Azure Deployment Runbook

## 1. Deployment status

Status: BLOCKED pending subscription billing resolution.

The Azure infrastructure is locally compiled and statically tested.
No successful Azure deployment is claimed.

The deployment objective is zero out-of-pocket expenditure.
This is an operational objective, not a guaranteed billing outcome.

## 2. Target architecture

- Region: UK South.
- Environment: demo.
- Proposed resource group: rg-payvision-demo-uksouth.
- Azure Container Apps workload profiles environment.
- Consumption workload profile only.
- API: 3 vCPU, 6 GiB memory.
- Frontend: 0.25 vCPU, 0.5 GiB memory.
- Minimum replicas: zero for both applications.
- Maximum replicas: one for both applications.
- API ingress: internal only.
- Frontend ingress: internal until authentication is configured
  and reviewed.
- Container registry: Standard, selected based on the subscription's
  displayed 12-month free-service entitlement.
- Registry deployment remains subject to entitlement, regional
  availability and financial approval checks.
- Registry authentication: user-assigned managed identity.
- Frontend authentication: Microsoft Entra ID.
- Authorization: explicitly approved user identities.
- Model: self-contained, integrity-verified offline release.

## 3. Financial safeguards

The published monthly Container Apps Consumption allowance is:

- 180,000 vCPU-seconds.
- 360,000 GiB-seconds.
- 2,000,000 HTTP requests.

These allowances are shared across the subscription.

Initial PayVision planning target:

- API replica runtime: 2 hours per month.
- Frontend replica runtime: 4 hours per month.
- Estimated CPU consumption: 25,200 vCPU-seconds.
- Estimated memory consumption: 50,400 GiB-seconds.
- Estimated compute allowance utilization: 14%.

These estimates exclude other workloads, registry charges,
networking, logging and additional Azure services.

Budget alerts are notifications, not hard spending limits.

### Subscription-specific free-service evidence

Azure portal review on 3 December 2026 showed:

- Twelve-month free-service expiration: 1 December 2027.
- Standard Container Registry: 0 of 31 registry-days used.
- PostgreSQL Flexible Server burstable compute: 0 of 750 hours used.
- PostgreSQL storage: 0 of 32 GB-month used.
- PostgreSQL backup storage: 0 of 32 GB-month used.

The Standard registry tier is selected based on this evidence
and Microsoft's published free-service offer.

The intended future portfolio architecture reuses one eligible
registry across PayVision, PayGuard and DisputeFlow.

The portal warns that usage data may be delayed by up to 24 hours.

Displayed free-service benefits do not establish a hard spending
limit or guarantee that all deployment-related charges are covered.

Before deployment:

1. Resolve the subscription billing support request.
2. Confirm the intended subscription and tenant.
3. Confirm remaining credits and their expiration.
4. Confirm applicable free-service entitlements.
5. Review regional pricing and available quotas.
6. Confirm subscription spending limit is On.
7. Configure supported cost alerts in the billing currency.
8. Obtain explicit deployment approval.

Do not deploy if any mandatory condition is unresolved.

## 4. Subscription preflight

The local validator is infra/preflight.py.

It requires:

- An explicitly approved subscription ID.
- Matching subscription metadata.
- Subscription state Enabled.
- Subscription spending limit On.

Missing or malformed information is rejected.

Before a future deployment, retrieve fresh subscription metadata
using an authenticated, read-only Azure Resource Manager request
and pass it to the validator.

Synthetic test data must never be used to authorize a deployment.

The validator does not verify credit balances, entitlement
eligibility, pricing or deployment authorization.

No automatic deployment is triggered by a successful preflight.

## 5. Release prerequisites

- Clean and reviewed Git commit.
- Successful application CI.
- Successful container CI.
- Successful infrastructure CI.
- Approved model release manifest.
- Successful model integrity verification.
- Successful offline container smoke tests.
- Exact release images scanned for vulnerabilities.
- No unresolved Critical or High vulnerabilities.
- Reviewed remaining vulnerability findings.
- Reviewed model and dataset distribution obligations.
- Explicit deployment authorization.

Registry manifest digests must be verified after publishing.

Local Docker image IDs must not be substituted for registry
manifest digests.

Both deployment image digests must match:

    ^sha256:[0-9a-f]{64}$

## 6. Deployment sequence

Execute only after financial and release prerequisites pass.

1. Authenticate to the approved Azure subscription.
2. Retrieve fresh subscription metadata and run preflight.
3. Review cost estimates and free-service eligibility.
4. Create the dedicated PayVision resource group.
5. Review foundation infrastructure using ARM what-if.
6. Deploy the foundation Bicep template.
7. Verify registry security and managed identity role assignment.
8. Publish the approved API and frontend images.
9. Record and verify their registry manifest digests.
10. Prepare the Entra application registration and approved users.
11. Supply authentication secrets through secure deployment inputs.
12. Review workload infrastructure using ARM what-if.
13. Deploy workload with both applications internally accessible only.
14. Verify image pulls, revision health and authentication settings.
15. Configure the final Entra callback URI.
16. Review and explicitly approve the external frontend ingress change.
17. Enable external frontend ingress through controlled infrastructure.
18. Execute authentication and application smoke tests.
19. Monitor resource consumption and record deployment evidence.

Never enable external API ingress.

ARM what-if is a change preview, not a cost estimate or a
guarantee that deployment will succeed.

The external frontend ingress change requires a reviewed update
to the current infrastructure security contract and its tests.

## 7. Authentication acceptance criteria

- Unauthenticated users cannot access the application.
- Approved Entra users can authenticate.
- Unapproved identities are denied.
- Invalid or expired tokens are rejected.
- The inference API is not externally accessible.
- Streamlit WebSocket connections work after authentication.
- Authenticated receipt uploads return expected results.
- Authentication secrets are absent from application environment
  variables and logs.
- Sign-out prevents subsequent unauthorized access.

Disable external frontend ingress immediately if authorization
or authentication tests fail.

## 8. Runtime acceptance criteria

- Both applications use the approved image digests.
- Startup, readiness and liveness probes succeed.
- API starts without downloading model weights.
- Model release integrity verification succeeds.
- A known public or synthetic receipt returns the expected total.
- Standard and agreement-checked inference modes work.
- Cold-start and warm-request latency are measured.
- CPU and memory consumption are measured.
- Resource limits are not exceeded.
- No receipt images or extracted totals appear in application logs.
- Scale-to-zero behaviour is verified after inactivity.

Use public or synthetic receipts only.

Do not perform real payment processing.

## 9. Observability

The application provides:

- Structured request logs.
- Request correlation identifiers.
- Prometheus metrics.
- Health endpoints.
- Request latency and status monitoring.

The initial Azure environment does not configure persistent
log ingestion.

This limits historical troubleshooting and audit capabilities.

Review platform metrics and available live logs during deployment.

Persistent monitoring must be evaluated separately for cost,
retention, security and operational requirements.

## 10. Rollback

Record the last known-good Git commit and registry image digests.

If a release fails:

1. Restrict external frontend access if necessary.
2. Capture non-sensitive failure evidence.
3. Identify whether the failure concerns infrastructure,
   authentication, application code or the model release.
4. Restore the approved infrastructure configuration.
5. Redeploy the last known-good image digests.
6. Repeat health, authentication and inference smoke tests.

If no previous successful release exists, disable access and
remove the failed workload rather than claiming a successful rollback.

## 11. Cost incident response

If unexpected charges, abnormal traffic or excessive resource
consumption are detected:

1. Disable external frontend ingress.
2. Stop or remove affected workloads.
3. Inspect all resources in the dedicated resource group.
4. Review subscription-wide costs and remaining credits.
5. Remove unnecessary resources after explicit confirmation.
6. Verify that deletion has completed.
7. Recheck billing after usage reporting has updated.

Scale-to-zero does not eliminate registry or other resource charges.

Deleting a resource group is destructive and requires confirmation
that it contains only the intended PayVision resources.

## 12. Teardown

- Preserve approved source code and release evidence.
- Record deployed image digests.
- Confirm no other workloads depend on PayVision resources.
- Remove the dedicated resource group after approval.
- Review and remove dedicated Entra application credentials
  and registrations when no longer required.
- Review dedicated GitHub deployment identities and permissions.
- Verify resource deletion and subsequent billing updates.

Do not delete the Azure subscription or billing credit resource.

## 13. Known limitations

- Azure runtime deployment remains unverified.
- Relevant free-service meters have been observed in the Azure portal.
- Actual deployment eligibility and billing outcomes remain unverified.
- The spending limit is currently disabled.
- Budget alerts do not prevent spending.
- Cold-start performance remains unmeasured in Azure.
- Streamlit sessions can prolong frontend runtime.
- Internal API callers are not independently authenticated.
- Persistent centralized logging is not configured.
- No production availability or latency SLA is claimed.
- No PCI DSS compliance certification is claimed.

## 14. References

- Azure Container Apps billing:
  https://learn.microsoft.com/azure/container-apps/billing

- Azure spending limits:
  https://learn.microsoft.com/azure/cost-management-billing/manage/spending-limit

- Azure budgets:
  https://learn.microsoft.com/azure/cost-management-billing/costs/tutorial-acm-create-budgets

- Azure free services:
  https://azure.microsoft.com/pricing/free-services/

- Azure Container Registry pricing:
  https://azure.microsoft.com/pricing/details/container-registry/

"""Compile and validate PayVision infrastructure without Azure deployment."""

import json
import subprocess
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]

ACR_PULL_ROLE_ID = "7f951dda-4ed3-4680-a7ca-43fe172d538d"

Template = dict[str, Any]


def compile_template(
    source: str,
    destination: Path,
    operation: str = "build",
) -> Template:
    """Compile a fresh ARM template and reject compiler diagnostics."""
    result = subprocess.run(
        [
            "az",
            "bicep",
            operation,
            "--file",
            source,
            "--outfile",
            str(destination),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )

    diagnostics = f"{result.stdout}\n{result.stderr}".strip()

    assert result.returncode == 0, f"Compilation failed for {source}:\n{diagnostics}"

    assert not result.stderr.strip(), f"Compiler diagnostics for {source}:\n{diagnostics}"

    assert "warning" not in result.stdout.lower(), diagnostics
    assert destination.is_file(), f"Missing compiled file: {destination}"

    return json.loads(destination.read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def compiled_templates(
    tmp_path_factory: pytest.TempPathFactory,
) -> dict[str, Template]:
    """Compile once per test session into an isolated directory."""
    directory = tmp_path_factory.mktemp("payvision-infra")

    return {
        "foundation": compile_template(
            "infra/main.bicep",
            directory / "foundation.json",
        ),
        "parameters": compile_template(
            "infra/main.bicepparam",
            directory / "parameters.json",
            operation="build-params",
        ),
        "workload": compile_template(
            "infra/workload.bicep",
            directory / "workload.json",
        ),
    }


def modules(template: Template) -> dict[str, Template]:
    """Return nested deployments indexed by name."""
    return {resource["name"]: resource for resource in template["resources"]}


def nested_template(
    template: Template,
    module_name: str,
) -> Template:
    return modules(template)[module_name]["properties"]["template"]


def resource_of_type(
    template: Template,
    resource_type: str,
) -> Template:
    matches = [
        resource
        for resource in template["resources"]
        if resource["type"].lower() == resource_type.lower()
    ]

    assert len(matches) == 1, f"Expected exactly one {resource_type}; found {len(matches)}"

    return matches[0]


def registry_resource(template: Template) -> Template:
    return resource_of_type(
        nested_template(template, "deploy-container-registry"),
        "Microsoft.ContainerRegistry/registries",
    )


def container_app(
    template: Template,
    module_name: str,
) -> Template:
    return resource_of_type(
        nested_template(template, module_name),
        "Microsoft.App/containerApps",
    )


def auth_resource(template: Template) -> Template:
    return resource_of_type(
        nested_template(template, "deploy-frontend"),
        "Microsoft.App/containerApps/authConfigs",
    )


def check_registry_security(registry: Template) -> None:
    properties = registry["properties"]

    assert registry["apiVersion"] == "2025-11-01"
    assert properties["adminUserEnabled"] is False, (
        "Registry admin credentials must remain disabled"
    )
    assert properties["anonymousPullEnabled"] is False, (
        "Anonymous registry pulls must remain disabled"
    )
    assert properties["roleAssignmentMode"] == ("LegacyRegistryPermissions")
    assert properties["policies"]["azureADAuthenticationAsArmPolicy"]["status"] == "enabled"


def check_internal_ingress(app: Template, port: int) -> None:
    configuration = app["properties"]["configuration"]
    ingress = configuration["ingress"]

    assert ingress["external"] is False, "External ingress must remain disabled"
    assert ingress["allowInsecure"] is False
    assert ingress["targetPort"] == port
    assert ingress["transport"] == "http"
    assert configuration["activeRevisionsMode"] == "Single"


def check_managed_identity(app: Template) -> None:
    assert app["identity"]["type"] == "UserAssigned"

    configuration = app["properties"]["configuration"]

    assert configuration["identitySettings"][0]["lifecycle"] == "None"

    registry = configuration["registries"][0]

    assert "identity" in registry
    assert "username" not in registry
    assert "passwordSecretRef" not in registry


def check_replica_limits(app: Template) -> None:
    scale = app["properties"]["template"]["scale"]

    assert scale["minReplicas"] == 0
    assert scale["maxReplicas"] == 1


def check_auth_security(auth: Template) -> None:
    assert auth["apiVersion"] == "2025-01-01"

    properties = auth["properties"]

    assert properties["platform"]["enabled"] is True, "Platform authentication must remain enabled"

    validation = properties["globalValidation"]

    assert validation["unauthenticatedClientAction"] == ("RedirectToLoginPage")
    assert validation["excludedPaths"] == []
    assert properties["httpSettings"]["requireHttps"] is True

    provider = properties["identityProviders"]["azureActiveDirectory"]

    assert provider["enabled"] is True

    registration = provider["registration"]
    issuer = registration["openIdIssuer"]

    assert "environment()" in issuer
    assert "authentication.loginEndpoint" in issuer
    assert "entraTenantId" in issuer
    assert "/v2.0" in issuer
    assert "login.microsoftonline.com" not in issuer

    assert registration["clientId"] == ("[parameters('entraClientId')]")

    validation = provider["validation"]

    assert validation["allowedAudiences"] == ["[parameters('entraClientId')]"]

    assert (
        validation["defaultAuthorizationPolicy"]["allowedPrincipals"]["identities"]
        == "[parameters('allowedUserObjectIds')]"
    )

    assert properties["login"]["tokenStore"]["enabled"] is False


def test_foundation_module_graph(
    compiled_templates: dict[str, Template],
) -> None:
    template = compiled_templates["foundation"]
    deployments = modules(template)

    assert set(deployments) == {
        "deploy-container-registry",
        "deploy-runtime-identity",
        "deploy-registry-access",
    }

    dependencies = deployments["deploy-registry-access"]["dependsOn"]

    for dependency in (
        "deploy-container-registry",
        "deploy-runtime-identity",
    ):
        assert any(dependency in item for item in dependencies)

    assert len(template["outputs"]) == 7


def test_registry_security(
    compiled_templates: dict[str, Template],
) -> None:
    check_registry_security(registry_resource(compiled_templates["foundation"]))


def test_registry_scoped_rbac(
    compiled_templates: dict[str, Template],
) -> None:
    foundation = compiled_templates["foundation"]

    identity = resource_of_type(
        nested_template(foundation, "deploy-runtime-identity"),
        "Microsoft.ManagedIdentity/userAssignedIdentities",
    )

    assert identity["apiVersion"] == "2023-01-31"

    rbac = nested_template(foundation, "deploy-registry-access")

    assignment = resource_of_type(
        rbac,
        "Microsoft.Authorization/roleAssignments",
    )

    assert assignment["scope"] == (
        "[resourceId('Microsoft.ContainerRegistry/registries', parameters('registryName'))]"
    )

    properties = assignment["properties"]

    assert properties["principalType"] == "ServicePrincipal"
    assert properties["principalId"] == "[parameters('principalId')]"

    role = properties["roleDefinitionId"]

    if "variables('acrPullRoleId')" in role:
        assert rbac["variables"]["acrPullRoleId"] == ACR_PULL_ROLE_ID
    else:
        assert ACR_PULL_ROLE_ID in role

    assert "guid(" in assignment["name"]


def test_foundation_parameters(
    compiled_templates: dict[str, Template],
) -> None:
    parameters = compiled_templates["parameters"]["parameters"]

    assert parameters["location"]["value"] == "uksouth"
    assert parameters["environment"]["value"] == "demo"
    assert parameters["registrySku"]["value"] == "Standard"


def test_workload_module_graph(
    compiled_templates: dict[str, Template],
) -> None:
    workload = compiled_templates["workload"]
    deployments = modules(workload)

    assert set(deployments) == {
        "deploy-hosting-environment",
        "deploy-inference-api",
        "deploy-frontend",
    }

    environment = resource_of_type(
        nested_template(workload, "deploy-hosting-environment"),
        "Microsoft.App/managedEnvironments",
    )

    properties = environment["properties"]

    assert properties["workloadProfiles"] == [
        {
            "name": "Consumption",
            "workloadProfileType": "Consumption",
        }
    ]

    assert properties["appLogsConfiguration"]["destination"] == "none"
    assert properties["zoneRedundant"] is False

    dependencies = deployments["deploy-inference-api"]["dependsOn"]

    assert any("deploy-hosting-environment" in item for item in dependencies)

    frontend = deployments["deploy-frontend"]

    for dependency in (
        "deploy-hosting-environment",
        "deploy-inference-api",
    ):
        assert any(dependency in item for item in frontend["dependsOn"])

    api_url = frontend["properties"]["parameters"]["apiBaseUrl"]["value"]

    assert "https://" in api_url
    assert "deploy-inference-api" in api_url
    assert "fqdn" in api_url

    for name in ("apiImageDigest", "frontendImageDigest"):
        parameter = workload["parameters"][name]

        assert parameter["minLength"] == 71
        assert parameter["maxLength"] == 71
        assert "defaultValue" not in parameter

    for name, repository, digest in (
        ("apiImageReference", "payvision-api", "apiImageDigest"),
        (
            "frontendImageReference",
            "payvision-frontend",
            "frontendImageDigest",
        ),
    ):
        expression = workload["variables"][name]

        assert f"/{repository}@" in expression
        assert digest in expression
        assert "registryLoginServer" in expression

    assert set(workload["outputs"]) == {
        "environmentResourceId",
        "environmentName",
        "apiResourceId",
        "apiName",
        "apiFqdn",
        "frontendResourceId",
        "frontendName",
        "frontendFqdn",
    }


def test_inference_api(
    compiled_templates: dict[str, Template],
) -> None:
    api = container_app(
        compiled_templates["workload"],
        "deploy-inference-api",
    )

    check_internal_ingress(api, 8000)
    check_managed_identity(api)
    check_replica_limits(api)

    properties = api["properties"]
    assert properties["workloadProfileName"] == "Consumption"

    template = properties["template"]
    container = template["containers"][0]

    assert container["resources"]["cpu"] == 3
    assert container["resources"]["memory"] == "6Gi"

    assert container["image"] == "[parameters('imageReference')]"

    env = {item["name"]: item["value"] for item in container["env"]}

    expected = {
        "PAYVISION_DEVICE": "cpu",
        "PAYVISION_RELEASE_DIR": "/opt/payvision-release",
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "PAYVISION_MAX_UPLOAD_BYTES": "10485760",
        "PAYVISION_MAX_IMAGE_PIXELS": "12000000",
        "PAYVISION_UPLOAD_TIMEOUT_SECONDS": "15",
    }

    for name, value in expected.items():
        assert env[name] == value

    probes = {
        probe["type"]: (
            probe["httpGet"]["path"],
            probe["httpGet"]["port"],
        )
        for probe in container["probes"]
    }

    assert probes == {
        "Startup": ("/health/ready", 8000),
        "Liveness": ("/health/live", 8000),
        "Readiness": ("/health/ready", 8000),
    }

    assert not template.get("volumes")
    assert not container.get("volumeMounts")


def test_frontend(
    compiled_templates: dict[str, Template],
) -> None:
    frontend = container_app(
        compiled_templates["workload"],
        "deploy-frontend",
    )

    check_internal_ingress(frontend, 8501)
    check_managed_identity(frontend)
    check_replica_limits(frontend)

    properties = frontend["properties"]
    assert properties["workloadProfileName"] == "Consumption"

    template = properties["template"]
    container = template["containers"][0]

    assert container["resources"]["cpu"] in (
        0.25,
        "[json('0.25')]",
    )
    assert container["resources"]["memory"] == "0.5Gi"

    assert container["image"] == "[parameters('imageReference')]"

    env = {item["name"]: item["value"] for item in container["env"]}

    assert env["PAYVISION_API_URL"] == "[parameters('apiBaseUrl')]"

    probes = {
        probe["type"]: (
            probe["httpGet"]["path"],
            probe["httpGet"]["port"],
        )
        for probe in container["probes"]
    }

    assert probes == {
        "Startup": ("/_stcore/health", 8501),
        "Liveness": ("/_stcore/health", 8501),
        "Readiness": ("/_stcore/health", 8501),
    }

    assert not template.get("volumes")
    assert not container.get("volumeMounts")


def test_authentication(
    compiled_templates: dict[str, Template],
) -> None:
    auth = auth_resource(compiled_templates["workload"])

    check_auth_security(auth)

    assert auth.get("dependsOn")


def test_secret_handling(
    compiled_templates: dict[str, Template],
) -> None:
    workload = compiled_templates["workload"]

    frontend_template = nested_template(
        workload,
        "deploy-frontend",
    )

    for scope in (workload, frontend_template):
        secret = scope["parameters"]["entraClientSecret"]

        assert secret["type"].lower() == "securestring"
        assert secret["minLength"] == 1
        assert "defaultValue" not in secret

        allowed = scope["parameters"]["allowedUserObjectIds"]

        assert allowed["type"].lower() == "array"
        assert allowed["minLength"] == 1
        assert "defaultValue" not in allowed

    frontend = container_app(workload, "deploy-frontend")
    auth = auth_resource(workload)

    configuration = frontend["properties"]["configuration"]
    secret = configuration["secrets"][0]

    assert secret["value"] == "[parameters('entraClientSecret')]"

    registration = auth["properties"]["identityProviders"]["azureActiveDirectory"]["registration"]

    assert registration["clientSecretSettingName"] == secret["name"]

    for container in frontend["properties"]["template"]["containers"]:
        for variable in container.get("env", []):
            assert "entraClientSecret" not in str(variable)
            assert variable.get("secretRef") != secret["name"]


def test_rejects_anonymous_registry(
    compiled_templates: dict[str, Template],
) -> None:
    registry = deepcopy(registry_resource(compiled_templates["foundation"]))

    registry["properties"]["anonymousPullEnabled"] = True

    with pytest.raises(AssertionError, match="Anonymous registry pulls"):
        check_registry_security(registry)


def test_rejects_public_api(
    compiled_templates: dict[str, Template],
) -> None:
    api = deepcopy(
        container_app(
            compiled_templates["workload"],
            "deploy-inference-api",
        )
    )

    api["properties"]["configuration"]["ingress"]["external"] = True

    with pytest.raises(AssertionError, match="External ingress"):
        check_internal_ingress(api, 8000)


def test_rejects_public_frontend(
    compiled_templates: dict[str, Template],
) -> None:
    frontend = deepcopy(
        container_app(
            compiled_templates["workload"],
            "deploy-frontend",
        )
    )

    frontend["properties"]["configuration"]["ingress"]["external"] = True

    with pytest.raises(AssertionError, match="External ingress"):
        check_internal_ingress(frontend, 8501)


def test_rejects_disabled_authentication(
    compiled_templates: dict[str, Template],
) -> None:
    auth = deepcopy(auth_resource(compiled_templates["workload"]))

    auth["properties"]["platform"]["enabled"] = False

    with pytest.raises(AssertionError, match="Platform authentication"):
        check_auth_security(auth)

from __future__ import annotations

from typing import Iterable


TASK_INPUT_ALIASES: dict[str, set[str]] = {
    "service_connection_id": {
        "ConnectedServiceName",
        "ConnectedServiceNameARM",
        "connectedServiceName",
        "connectedServiceNameARM",
        "azureSubscription",
        "azureSubscriptionEndpoint",
    },
    "resource_group": {
        "ResourceGroupName",
        "resourceGroupName",
        "resourceGroup",
        "ResourceGroup",
    },
    "web_app_name": {
        "WebAppName",
        "webAppName",
        "webApp",
        "appName",
        "app_name",
    },
    "package_path": {
        "Package",
        "package",
        "packagePath",
        "packageForLinux",
        "WebAppPackage",
    },
    "app_name": {"appName", "AppName", "applicationName", "app_name"},
    "env_name": {"environmentName", "EnvironmentName", "envName", "env_name"},
    "kubernetes_service_connection_id": {
        "kubernetesServiceEndpoint",
        "kubernetesServiceConnection",
        "kubernetesCluster",
    },
    "namespace": {"namespace", "kubernetesNamespace", "Namespace"},
    "manifest_path": {"manifests", "manifestPath", "configuration", "yamlPath"},
    "container_image": {"containers", "containerImage", "imageName", "image"},
    "helm_chart_path": {"chartPath", "chartName", "chart"},
}

QUICK_FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    field: tuple(aliases) for field, aliases in TASK_INPUT_ALIASES.items()
}

APP_SERVICE_FIELDS = {
    "service_connection_id",
    "resource_group",
    "web_app_name",
    "package_path",
}

KUBERNETES_FIELDS = {
    "kubernetes_service_connection_id",
    "namespace",
    "manifest_path",
    "container_image",
    "helm_chart_path",
}


def alias_keys_for(fields: Iterable[str]) -> set[str]:
    keys: set[str] = set()
    for field in fields:
        keys.update(TASK_INPUT_ALIASES.get(field, set()))
    return keys


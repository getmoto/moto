"""Route53RecoveryControlConfigBackend class with methods for supported APIs."""

from typing import Any

from moto.core.base_backend import BackendDict, BaseBackend
from moto.core.common_models import BaseModel
from moto.moto_api._internal import mock_random
from moto.utilities.paginator import paginate
from moto.utilities.tagging_service import TaggingService
from moto.utilities.utils import PARTITION_NAMES, get_partition

from .exceptions import ResourceNotFoundException, ValidationException

# Every ARC cluster exposes one data-plane endpoint in each of these Regions.
CLUSTER_ENDPOINT_REGIONS = [
    "ap-northeast-1",
    "ap-southeast-2",
    "eu-west-1",
    "us-east-1",
    "us-west-2",
]

DEFAULT_CONTROL_PANEL_NAME = "DefaultControlPanel"
VALID_NETWORK_TYPES = ["IPV4", "DUALSTACK"]

PAGINATION_MODEL = {
    "list_clusters": {
        "input_token": "next_token",
        "limit_key": "max_results",
        "limit_default": 100,
        "unique_attribute": "arn",
    },
    "list_control_panels": {
        "input_token": "next_token",
        "limit_key": "max_results",
        "limit_default": 100,
        "unique_attribute": "arn",
    },
}


class Cluster(BaseModel):
    def __init__(
        self,
        account_id: str,
        partition: str,
        name: str,
        network_type: str | None,
    ):
        self.id = str(mock_random.uuid4())
        self.arn = (
            f"arn:{partition}:route53-recovery-control::{account_id}:cluster/{self.id}"
        )
        self.name = name
        self.owner = account_id
        self.status = "DEPLOYED"
        self.network_type = network_type or "IPV4"
        self.endpoints = [
            {
                "Endpoint": (
                    f"https://{mock_random.get_random_hex(8)}"
                    f".route53-recovery-cluster.{region}.amazonaws.com/v1"
                ),
                "Region": region,
            }
            for region in CLUSTER_ENDPOINT_REGIONS
        ]

    def to_dict(self) -> dict[str, Any]:
        return {
            "ClusterArn": self.arn,
            "ClusterEndpoints": self.endpoints,
            "Name": self.name,
            "Status": self.status,
            "Owner": self.owner,
            "NetworkType": self.network_type,
        }


class ControlPanel(BaseModel):
    def __init__(
        self,
        account_id: str,
        partition: str,
        cluster_arn: str,
        name: str,
        default: bool = False,
    ):
        self.id = mock_random.get_random_hex(32)
        self.arn = (
            f"arn:{partition}:route53-recovery-control::{account_id}"
            f":controlpanel/{self.id}"
        )
        self.cluster_arn = cluster_arn
        self.name = name
        self.default = default
        self.owner = account_id
        self.status = "DEPLOYED"
        # Routing controls arrive in a follow-up PR; until then this stays 0.
        self.routing_control_count = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "ClusterArn": self.cluster_arn,
            "ControlPanelArn": self.arn,
            "DefaultControlPanel": self.default,
            "Name": self.name,
            "RoutingControlCount": self.routing_control_count,
            "Status": self.status,
            "Owner": self.owner,
        }


class Route53RecoveryControlConfigBackend(BaseBackend):
    """
    Implementation of the Route 53 Application Recovery Controller (ARC)
    recovery control configuration API.

    ARC is a global service: resources are stored once per account, whichever
    Region the client is configured for. Clusters and control panels are
    created in the DEPLOYED state immediately. Deleting a cluster also deletes
    its control panels.
    """

    def __init__(self, region_name: str, account_id: str):
        super().__init__(region_name, account_id)
        self.clusters: dict[str, Cluster] = {}
        self.control_panels: dict[str, ControlPanel] = {}
        self.tagger = TaggingService()
        # Maps "<operation>:<ClientToken>" to the ARN that request created,
        # so that retried requests are idempotent.
        self._client_tokens: dict[str, str] = {}

    @property
    def _partition(self) -> str:
        return get_partition(self.region_name)

    # ------------------------------------------------------------------ helpers

    def _lookup_idempotent(
        self, operation: str, client_token: str | None
    ) -> str | None:
        if not client_token:
            return None
        return self._client_tokens.get(f"{operation}:{client_token}")

    def _remember_token(
        self, operation: str, client_token: str | None, arn: str
    ) -> None:
        if client_token:
            self._client_tokens[f"{operation}:{client_token}"] = arn

    def _apply_tags(self, arn: str, tags: dict[str, str] | None) -> None:
        if tags:
            self.tagger.tag_resource(
                arn, TaggingService.convert_dict_to_tags_input(tags)
            )

    def _resource_exists(self, arn: str) -> bool:
        return arn in self.clusters or arn in self.control_panels

    # ----------------------------------------------------------------- clusters

    def create_cluster(
        self,
        name: str,
        client_token: str | None,
        tags: dict[str, str] | None,
        network_type: str | None,
    ) -> Cluster:
        if network_type is not None and network_type not in VALID_NETWORK_TYPES:
            raise ValidationException(
                f"Value '{network_type}' at 'networkType' failed to satisfy "
                f"constraint: Member must satisfy enum value set: {VALID_NETWORK_TYPES}"
            )

        existing_arn = self._lookup_idempotent("CreateCluster", client_token)
        if existing_arn and existing_arn in self.clusters:
            return self.clusters[existing_arn]

        cluster = Cluster(
            account_id=self.account_id,
            partition=self._partition,
            name=name,
            network_type=network_type,
        )
        self.clusters[cluster.arn] = cluster
        self._remember_token("CreateCluster", client_token, cluster.arn)
        self._apply_tags(cluster.arn, tags)

        # ARC creates a default control panel with every cluster.
        default_panel = ControlPanel(
            account_id=self.account_id,
            partition=self._partition,
            cluster_arn=cluster.arn,
            name=DEFAULT_CONTROL_PANEL_NAME,
            default=True,
        )
        self.control_panels[default_panel.arn] = default_panel
        return cluster

    def describe_cluster(self, cluster_arn: str) -> Cluster:
        if cluster_arn not in self.clusters:
            raise ResourceNotFoundException(f"Cluster {cluster_arn} not found.")
        return self.clusters[cluster_arn]

    def delete_cluster(self, cluster_arn: str) -> None:
        self.describe_cluster(cluster_arn)
        panel_arns = [
            arn
            for arn, panel in self.control_panels.items()
            if panel.cluster_arn == cluster_arn
        ]
        for arn in panel_arns:
            self.tagger.delete_all_tags_for_resource(arn)
            del self.control_panels[arn]
        self.tagger.delete_all_tags_for_resource(cluster_arn)
        del self.clusters[cluster_arn]

    @paginate(pagination_model=PAGINATION_MODEL)
    def list_clusters(self) -> list[Cluster]:
        return list(self.clusters.values())

    # ----------------------------------------------------------- control panels

    def create_control_panel(
        self,
        cluster_arn: str,
        name: str,
        client_token: str | None,
        tags: dict[str, str] | None,
    ) -> ControlPanel:
        self.describe_cluster(cluster_arn)

        existing_arn = self._lookup_idempotent("CreateControlPanel", client_token)
        if existing_arn and existing_arn in self.control_panels:
            return self.control_panels[existing_arn]

        panel = ControlPanel(
            account_id=self.account_id,
            partition=self._partition,
            cluster_arn=cluster_arn,
            name=name,
        )
        self.control_panels[panel.arn] = panel
        self._remember_token("CreateControlPanel", client_token, panel.arn)
        self._apply_tags(panel.arn, tags)
        return panel

    def describe_control_panel(self, control_panel_arn: str) -> ControlPanel:
        if control_panel_arn not in self.control_panels:
            raise ResourceNotFoundException(
                f"Control panel {control_panel_arn} not found."
            )
        return self.control_panels[control_panel_arn]

    def update_control_panel(
        self, control_panel_arn: str, control_panel_name: str
    ) -> ControlPanel:
        panel = self.describe_control_panel(control_panel_arn)
        panel.name = control_panel_name
        return panel

    def delete_control_panel(self, control_panel_arn: str) -> None:
        panel = self.describe_control_panel(control_panel_arn)
        if panel.default:
            raise ValidationException(
                "The default control panel can't be deleted. "
                "It is deleted when its cluster is deleted."
            )
        self.tagger.delete_all_tags_for_resource(control_panel_arn)
        del self.control_panels[control_panel_arn]

    @paginate(pagination_model=PAGINATION_MODEL)
    def list_control_panels(self, cluster_arn: str | None = None) -> list[ControlPanel]:
        if cluster_arn:
            self.describe_cluster(cluster_arn)
            return [
                panel
                for panel in self.control_panels.values()
                if panel.cluster_arn == cluster_arn
            ]
        return list(self.control_panels.values())

    # --------------------------------------------------------------------- tags

    def tag_resource(self, resource_arn: str, tags: dict[str, str]) -> None:
        if not self._resource_exists(resource_arn):
            raise ResourceNotFoundException(f"Resource {resource_arn} not found.")
        self._apply_tags(resource_arn, tags)

    def untag_resource(self, resource_arn: str, tag_keys: list[str]) -> None:
        if not self._resource_exists(resource_arn):
            raise ResourceNotFoundException(f"Resource {resource_arn} not found.")
        self.tagger.untag_resource_using_names(resource_arn, tag_keys)

    def list_tags_for_resource(self, resource_arn: str) -> dict[str, str]:
        if not self._resource_exists(resource_arn):
            raise ResourceNotFoundException(f"Resource {resource_arn} not found.")
        return self.tagger.get_tag_dict_for_resource(resource_arn)


# ARC is a global service: one backend per partition, like Route 53 and IAM.
route53recoverycontrolconfig_backends = BackendDict(
    Route53RecoveryControlConfigBackend,
    "route53-recovery-control-config",
    use_boto3_regions=False,
    additional_regions=PARTITION_NAMES,
)

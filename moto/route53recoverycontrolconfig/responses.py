"""Handles incoming route53-recovery-control-config requests, invokes methods, returns responses."""

import json
from typing import Any
from urllib.parse import unquote

from moto.core.responses import BaseResponse

from .models import (
    Route53RecoveryControlConfigBackend,
    route53recoverycontrolconfig_backends,
)


class Route53RecoveryControlConfigResponse(BaseResponse):
    """Handler for Route53RecoveryControlConfig requests and responses."""

    def __init__(self) -> None:
        super().__init__(service_name="route53-recovery-control-config")

    @property
    def backend(self) -> Route53RecoveryControlConfigBackend:
        # Global service: one backend per partition, whichever Region
        # the client was created in.
        return route53recoverycontrolconfig_backends[self.current_account][
            self.partition
        ]

    def _arn_from_path(self, prefix: str) -> str:
        # ARNs are sent URL-encoded in the path, e.g.
        # /cluster/arn%3Aaws%3Aroute53-recovery-control%3A%3A123%3Acluster%2F<id>
        return unquote(self.path.split(f"/{prefix}/", 1)[1])

    @staticmethod
    def _with_next_token(body: dict[str, Any], next_token: Any) -> str:
        if next_token:
            body["NextToken"] = next_token
        return json.dumps(body)

    # ----------------------------------------------------------------- clusters

    def create_cluster(self) -> str:
        cluster = self.backend.create_cluster(
            name=self._get_param("ClusterName"),
            client_token=self._get_param("ClientToken"),
            tags=self._get_param("Tags"),
            network_type=self._get_param("NetworkType"),
        )
        return json.dumps({"Cluster": cluster.to_dict()})

    def describe_cluster(self) -> str:
        cluster = self.backend.describe_cluster(self._arn_from_path("cluster"))
        return json.dumps({"Cluster": cluster.to_dict()})

    def delete_cluster(self) -> str:
        self.backend.delete_cluster(self._arn_from_path("cluster"))
        return "{}"

    def list_clusters(self) -> str:
        clusters, next_token = self.backend.list_clusters(
            max_results=self._get_int_param("MaxResults"),
            next_token=self._get_param("NextToken"),
        )
        return self._with_next_token(
            {"Clusters": [cluster.to_dict() for cluster in clusters]}, next_token
        )

    # ----------------------------------------------------------- control panels

    def create_control_panel(self) -> str:
        panel = self.backend.create_control_panel(
            cluster_arn=self._get_param("ClusterArn"),
            name=self._get_param("ControlPanelName"),
            client_token=self._get_param("ClientToken"),
            tags=self._get_param("Tags"),
        )
        return json.dumps({"ControlPanel": panel.to_dict()})

    def describe_control_panel(self) -> str:
        panel = self.backend.describe_control_panel(self._arn_from_path("controlpanel"))
        return json.dumps({"ControlPanel": panel.to_dict()})

    def update_control_panel(self) -> str:
        panel = self.backend.update_control_panel(
            control_panel_arn=self._get_param("ControlPanelArn"),
            control_panel_name=self._get_param("ControlPanelName"),
        )
        return json.dumps({"ControlPanel": panel.to_dict()})

    def delete_control_panel(self) -> str:
        self.backend.delete_control_panel(self._arn_from_path("controlpanel"))
        return "{}"

    def list_control_panels(self) -> str:
        panels, next_token = self.backend.list_control_panels(
            cluster_arn=self._get_param("ClusterArn"),
            max_results=self._get_int_param("MaxResults"),
            next_token=self._get_param("NextToken"),
        )
        return self._with_next_token(
            {"ControlPanels": [panel.to_dict() for panel in panels]}, next_token
        )

    # --------------------------------------------------------------------- tags

    def tag_resource(self) -> str:
        self.backend.tag_resource(
            resource_arn=self._arn_from_path("tags"),
            tags=self._get_param("Tags"),
        )
        return "{}"

    def untag_resource(self) -> str:
        self.backend.untag_resource(
            resource_arn=self._arn_from_path("tags"),
            tag_keys=self.querystring.get("TagKeys", []),
        )
        return "{}"

    def list_tags_for_resource(self) -> str:
        tags = self.backend.list_tags_for_resource(self._arn_from_path("tags"))
        return json.dumps({"Tags": tags})

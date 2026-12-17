"""Handles incoming s3files requests, invokes methods, returns responses."""

from moto.core.responses import (
    ActionResult,
    BaseResponse,
    EmptyResult,
    PaginatedResult,
)

from .models import S3FilesBackend, s3files_backends


def _tags_to_dict(tags: list[dict[str, str]] | None) -> dict[str, str]:
    return {tag["key"]: tag["value"] for tag in tags or []}


class S3FilesResponse(BaseResponse):
    """Handler for S3Files requests and responses."""

    def __init__(self) -> None:
        super().__init__(service_name="s3files")
        self.automated_parameter_parsing = True

    @property
    def s3files_backend(self) -> S3FilesBackend:
        return s3files_backends[self.current_account][self.region]

    def create_file_system(self) -> ActionResult:
        file_system = self.s3files_backend.create_file_system(
            bucket=self._get_param("bucket"),
            prefix=self._get_param("prefix"),
            client_token=self._get_param("clientToken"),
            kms_key_id=self._get_param("kmsKeyId"),
            role_arn=self._get_param("roleArn"),
            tags=_tags_to_dict(self._get_param("tags")),
        )
        return ActionResult(file_system.to_dict())

    def get_file_system(self) -> ActionResult:
        file_system = self.s3files_backend.get_file_system(
            file_system_id=self._get_param("fileSystemId")
        )
        return ActionResult(file_system.to_dict())

    def list_file_systems(self) -> ActionResult:
        file_systems = self.s3files_backend.list_file_systems(
            bucket=self._get_param("bucket")
        )
        return PaginatedResult(
            {"fileSystems": [fs.to_summary_dict() for fs in file_systems]}
        )

    def delete_file_system(self) -> ActionResult:
        self.s3files_backend.delete_file_system(
            file_system_id=self._get_param("fileSystemId")
        )
        return EmptyResult()

    def put_file_system_policy(self) -> ActionResult:
        self.s3files_backend.put_file_system_policy(
            file_system_id=self._get_param("fileSystemId"),
            policy=self._get_param("policy"),
        )
        return EmptyResult()

    def get_file_system_policy(self) -> ActionResult:
        file_system_id, policy = self.s3files_backend.get_file_system_policy(
            file_system_id=self._get_param("fileSystemId")
        )
        return ActionResult({"fileSystemId": file_system_id, "policy": policy})

    def delete_file_system_policy(self) -> ActionResult:
        self.s3files_backend.delete_file_system_policy(
            file_system_id=self._get_param("fileSystemId")
        )
        return EmptyResult()

    def put_synchronization_configuration(self) -> ActionResult:
        self.s3files_backend.put_synchronization_configuration(
            file_system_id=self._get_param("fileSystemId"),
            latest_version_number=self._get_param("latestVersionNumber"),
            import_data_rules=self._get_param("importDataRules"),
            expiration_data_rules=self._get_param("expirationDataRules"),
        )
        return EmptyResult()

    def get_synchronization_configuration(self) -> ActionResult:
        configuration = self.s3files_backend.get_synchronization_configuration(
            file_system_id=self._get_param("fileSystemId")
        )
        return ActionResult(configuration)

    def create_mount_target(self) -> ActionResult:
        mount_target = self.s3files_backend.create_mount_target(
            file_system_id=self._get_param("fileSystemId"),
            subnet_id=self._get_param("subnetId"),
            ipv4_address=self._get_param("ipv4Address"),
            security_groups=self._get_param("securityGroups"),
        )
        return ActionResult(mount_target.to_dict())

    def get_mount_target(self) -> ActionResult:
        mount_target = self.s3files_backend.get_mount_target(
            mount_target_id=self._get_param("mountTargetId")
        )
        return ActionResult(mount_target.to_dict())

    def list_mount_targets(self) -> ActionResult:
        mount_targets = self.s3files_backend.list_mount_targets(
            file_system_id=self._get_param("fileSystemId"),
            access_point_id=self._get_param("accessPointId"),
        )
        return PaginatedResult(
            {"mountTargets": [mt.to_summary_dict() for mt in mount_targets]}
        )

    def update_mount_target(self) -> ActionResult:
        mount_target = self.s3files_backend.update_mount_target(
            mount_target_id=self._get_param("mountTargetId"),
            security_groups=self._get_param("securityGroups"),
        )
        return ActionResult(mount_target.to_dict())

    def delete_mount_target(self) -> ActionResult:
        self.s3files_backend.delete_mount_target(
            mount_target_id=self._get_param("mountTargetId")
        )
        return EmptyResult()

    def create_access_point(self) -> ActionResult:
        access_point = self.s3files_backend.create_access_point(
            file_system_id=self._get_param("fileSystemId"),
            client_token=self._get_param("clientToken"),
            posix_user=self._get_param("posixUser"),
            root_directory=self._get_param("rootDirectory"),
            tags=_tags_to_dict(self._get_param("tags")),
        )
        return ActionResult(access_point.to_dict())

    def get_access_point(self) -> ActionResult:
        access_point = self.s3files_backend.get_access_point(
            access_point_id=self._get_param("accessPointId")
        )
        return ActionResult(access_point.to_dict())

    def list_access_points(self) -> ActionResult:
        access_points = self.s3files_backend.list_access_points(
            file_system_id=self._get_param("fileSystemId")
        )
        return PaginatedResult(
            {"accessPoints": [ap.to_summary_dict() for ap in access_points]}
        )

    def delete_access_point(self) -> ActionResult:
        self.s3files_backend.delete_access_point(
            access_point_id=self._get_param("accessPointId")
        )
        return EmptyResult()

    def list_tags_for_resource(self) -> ActionResult:
        tags = self.s3files_backend.list_tags_for_resource(
            resource_id=self._get_param("resourceId")
        )
        return PaginatedResult(
            {"tags": [{"key": key, "value": value} for key, value in tags.items()]}
        )

    def tag_resource(self) -> ActionResult:
        self.s3files_backend.tag_resource(
            self._get_param("resourceId"), _tags_to_dict(self._get_param("tags"))
        )
        return EmptyResult()

    def untag_resource(self) -> ActionResult:
        self.s3files_backend.untag_resource(
            self._get_param("resourceId"), self._get_param("tagKeys", [])
        )
        return EmptyResult()

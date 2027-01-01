"""S3FilesBackend class with methods for supported APIs."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from moto.core.base_backend import BackendDict, BaseBackend
from moto.core.common_models import BaseModel
from moto.core.resource_tagging import TaggableResourcesMixin, TaggedResource
from moto.core.utils import utcnow
from moto.ec2 import ec2_backends
from moto.ec2.exceptions import InvalidSubnetIdError
from moto.ec2.models import EC2Backend
from moto.ec2.models.subnets import Subnet
from moto.moto_api._internal import mock_random
from moto.utilities.utils import get_partition

from .exceptions import (
    ConflictException,
    ResourceNotFoundException,
    ValidationException,
)


def _resource_id(identifier: str) -> str:
    # Resources can be identified by their ID or their ARN
    return identifier.rsplit("/", 1)[-1]


def _without_none(dct: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in dct.items() if v is not None}


class FileSystem(BaseModel):
    def __init__(
        self,
        account_id: str,
        region_name: str,
        bucket: str,
        prefix: str | None,
        client_token: str | None,
        kms_key_id: str | None,
        role_arn: str,
        tags: dict[str, str],
    ):
        self.id = f"fs-{mock_random.get_random_hex(17)}"
        self.arn = f"arn:{get_partition(region_name)}:s3files:{region_name}:{account_id}:file-system/{self.id}"
        self.owner_id = account_id
        self.bucket = bucket
        self.prefix = prefix or ""
        self.client_token = client_token
        self.kms_key_id = kms_key_id
        self.role_arn = role_arn
        self.tags = tags
        self.status = "available"
        self.creation_time = utcnow()
        self.policy: str | None = None
        self.synchronization_configuration: dict[str, Any] | None = None

    def to_summary_dict(self) -> dict[str, Any]:
        return _without_none(
            {
                "creationTime": self.creation_time,
                "fileSystemArn": self.arn,
                "fileSystemId": self.id,
                "name": self.tags.get("Name"),
                "bucket": self.bucket,
                "status": self.status,
                "roleArn": self.role_arn,
                "ownerId": self.owner_id,
            }
        )

    def to_dict(self) -> dict[str, Any]:
        return _without_none(
            {
                **self.to_summary_dict(),
                "prefix": self.prefix,
                "clientToken": self.client_token,
                "kmsKeyId": self.kms_key_id,
                "tags": [{"key": k, "value": v} for k, v in self.tags.items()],
            }
        )


class MountTarget(BaseModel):
    def __init__(
        self,
        file_system: FileSystem,
        subnet: Subnet,
        ipv4_address: str | None,
        security_groups: list[str],
        network_interface_id: str,
    ):
        self.id = f"fsmt-{mock_random.get_random_hex(17)}"
        self.owner_id = file_system.owner_id
        self.file_system_id = file_system.id
        self.subnet = subnet
        self.ipv4_address = ipv4_address
        self.security_groups = security_groups
        self.network_interface_id = network_interface_id
        self.status = "available"

    def to_summary_dict(self) -> dict[str, Any]:
        return {
            "availabilityZoneId": self.subnet.availability_zone_id,
            "ownerId": self.owner_id,
            "mountTargetId": self.id,
            "fileSystemId": self.file_system_id,
            "subnetId": self.subnet.id,
            "ipv4Address": self.ipv4_address,
            "networkInterfaceId": self.network_interface_id,
            "vpcId": self.subnet.vpc_id,
            "status": self.status,
        }

    def to_dict(self) -> dict[str, Any]:
        return {**self.to_summary_dict(), "securityGroups": self.security_groups}


class AccessPoint(BaseModel):
    def __init__(
        self,
        file_system: FileSystem,
        client_token: str | None,
        posix_user: dict[str, Any] | None,
        root_directory: dict[str, Any] | None,
        tags: dict[str, str],
    ):
        self.id = f"fsap-{mock_random.get_random_hex(17)}"
        self.arn = f"{file_system.arn}/access-point/{self.id}"
        self.owner_id = file_system.owner_id
        self.file_system_id = file_system.id
        self.client_token = client_token
        self.posix_user = posix_user
        self.root_directory = root_directory or {"path": "/"}
        self.tags = tags
        self.status = "available"

    def to_summary_dict(self) -> dict[str, Any]:
        return _without_none(
            {
                "accessPointArn": self.arn,
                "accessPointId": self.id,
                "fileSystemId": self.file_system_id,
                "status": self.status,
                "ownerId": self.owner_id,
                "posixUser": self.posix_user,
                "rootDirectory": self.root_directory,
                "name": self.tags.get("Name"),
            }
        )

    def to_dict(self) -> dict[str, Any]:
        return _without_none(
            {
                **self.to_summary_dict(),
                "clientToken": self.client_token,
                "tags": [{"key": k, "value": v} for k, v in self.tags.items()],
            }
        )


class S3FilesBackend(BaseBackend, TaggableResourcesMixin):
    """Implementation of S3Files APIs.

    File systems only keep track of their configuration: the contents of the
    backing S3 bucket are not exposed, and the bucket itself is not validated.

    A mount target creates a network interface in EC2, so the subnet and
    security groups have to exist.
    """

    SERVICE_NAMESPACE = "s3files"

    def __init__(self, region_name: str, account_id: str):
        super().__init__(region_name, account_id)
        self.file_systems: dict[str, FileSystem] = {}
        self.mount_targets: dict[str, MountTarget] = {}
        self.access_points: dict[str, AccessPoint] = {}

    @property
    def ec2_backend(self) -> EC2Backend:
        return ec2_backends[self.account_id][self.region_name]

    # File systems

    def create_file_system(
        self,
        bucket: str,
        prefix: str | None,
        client_token: str | None,
        kms_key_id: str | None,
        role_arn: str,
        tags: dict[str, str],
    ) -> FileSystem:
        """
        The acceptBucketWarning-parameter is not yet implemented
        """
        if client_token:
            for existing in self.file_systems.values():
                if existing.client_token == client_token:
                    return existing
        file_system = FileSystem(
            account_id=self.account_id,
            region_name=self.region_name,
            bucket=bucket,
            prefix=prefix,
            client_token=client_token,
            kms_key_id=kms_key_id,
            role_arn=role_arn,
            tags=tags,
        )
        self.file_systems[file_system.id] = file_system
        return file_system

    def get_file_system(self, file_system_id: str) -> FileSystem:
        file_system = self.file_systems.get(_resource_id(file_system_id))
        if not file_system:
            raise ResourceNotFoundException(
                f"File system '{file_system_id}' does not exist."
            )
        return file_system

    def list_file_systems(self, bucket: str | None) -> list[FileSystem]:
        return [
            file_system
            for file_system in self.file_systems.values()
            if bucket in (None, file_system.bucket)
        ]

    def delete_file_system(self, file_system_id: str) -> None:
        """
        A file system that still has mount targets cannot be deleted. The
        forceDelete-parameter is not yet implemented, as there is never any
        data pending export.
        """
        file_system = self.get_file_system(file_system_id)
        if self.list_mount_targets(file_system.id, None):
            raise ConflictException(
                f"File system '{file_system.id}' has mount targets and cannot be deleted.",
                resource_id=file_system.id,
                resource_type="file-system",
            )
        for access_point in self.list_access_points(file_system.id):
            del self.access_points[access_point.id]
        del self.file_systems[file_system.id]

    def put_file_system_policy(self, file_system_id: str, policy: str) -> None:
        self.get_file_system(file_system_id).policy = policy

    def get_file_system_policy(self, file_system_id: str) -> tuple[str, str]:
        file_system = self.get_file_system(file_system_id)
        if file_system.policy is None:
            raise ResourceNotFoundException("File system policy does not exist.")
        return file_system.id, file_system.policy

    def delete_file_system_policy(self, file_system_id: str) -> None:
        self.get_file_system(file_system_id).policy = None

    def put_synchronization_configuration(
        self,
        file_system_id: str,
        latest_version_number: int | None,
        import_data_rules: list[dict[str, Any]],
        expiration_data_rules: list[dict[str, Any]],
    ) -> None:
        file_system = self.get_file_system(file_system_id)
        current = file_system.synchronization_configuration
        current_version = current["latestVersionNumber"] if current else None
        if latest_version_number not in (None, current_version):
            raise ConflictException(
                f"Version number {latest_version_number} does not match the current synchronization configuration.",
                resource_id=file_system.id,
                resource_type="file-system",
            )
        file_system.synchronization_configuration = {
            "latestVersionNumber": (current_version or 0) + 1,
            "importDataRules": import_data_rules,
            "expirationDataRules": expiration_data_rules,
        }

    def get_synchronization_configuration(self, file_system_id: str) -> dict[str, Any]:
        """
        A synchronization configuration is only available after calling put_synchronization_configuration.
        """
        file_system = self.get_file_system(file_system_id)
        if file_system.synchronization_configuration is None:
            raise ResourceNotFoundException(
                "Synchronization configuration does not exist."
            )
        return file_system.synchronization_configuration

    # Mount targets

    def _validate_security_groups(
        self, security_groups: list[str], subnet: Subnet
    ) -> None:
        for group_id in security_groups:
            group = self.ec2_backend.get_security_group_from_id(group_id)
            if group is None or group.vpc_id != subnet.vpc_id:
                raise ValidationException(
                    f"Security group '{group_id}' does not exist in VPC '{subnet.vpc_id}'."
                )

    def create_mount_target(
        self,
        file_system_id: str,
        subnet_id: str,
        ipv4_address: str | None,
        security_groups: list[str] | None,
    ) -> MountTarget:
        """
        Only one mount target can be created per Availability Zone. Only IPv4
        addresses are supported: the ipv6Address- and ipAddressType-parameters
        are not yet implemented.
        """
        file_system = self.get_file_system(file_system_id)
        try:
            subnet = self.ec2_backend.get_subnet(subnet_id)
        except InvalidSubnetIdError:
            raise ValidationException(f"Subnet '{subnet_id}' does not exist.")
        for existing in self.list_mount_targets(file_system.id, None):
            if existing.subnet.availability_zone == subnet.availability_zone:
                raise ConflictException(
                    f"Mount target already exists in Availability Zone '{subnet.availability_zone}'.",
                    resource_id=existing.id,
                    resource_type="mount-target",
                )
        if security_groups:
            self._validate_security_groups(security_groups, subnet)
        else:
            default_group = self.ec2_backend.get_default_security_group(subnet.vpc_id)
            security_groups = [default_group.id] if default_group else []
        network_interface = self.ec2_backend.create_network_interface(
            subnet, ipv4_address or [], group_ids=security_groups
        )
        mount_target = MountTarget(
            file_system=file_system,
            subnet=subnet,
            ipv4_address=network_interface.private_ip_address,
            security_groups=security_groups,
            network_interface_id=network_interface.id,
        )
        self.mount_targets[mount_target.id] = mount_target
        return mount_target

    def get_mount_target(self, mount_target_id: str) -> MountTarget:
        mount_target = self.mount_targets.get(mount_target_id)
        if not mount_target:
            raise ResourceNotFoundException(
                f"Mount target '{mount_target_id}' does not exist."
            )
        return mount_target

    def list_mount_targets(
        self, file_system_id: str | None, access_point_id: str | None
    ) -> list[MountTarget]:
        """
        Returns the mount targets of all file systems if neither the fileSystemId nor the accessPointId is provided.
        """
        if access_point_id:
            file_system_id = self.get_access_point(access_point_id).file_system_id
        elif file_system_id:
            file_system_id = self.get_file_system(file_system_id).id
        return [
            mount_target
            for mount_target in self.mount_targets.values()
            if file_system_id in (None, mount_target.file_system_id)
        ]

    def update_mount_target(
        self, mount_target_id: str, security_groups: list[str]
    ) -> MountTarget:
        mount_target = self.get_mount_target(mount_target_id)
        self._validate_security_groups(security_groups, mount_target.subnet)
        mount_target.security_groups = security_groups
        self.ec2_backend.modify_network_interface_attribute(
            eni_id=mount_target.network_interface_id, group_ids=security_groups
        )
        return mount_target

    def delete_mount_target(self, mount_target_id: str) -> None:
        mount_target = self.get_mount_target(mount_target_id)
        self.ec2_backend.delete_network_interface(mount_target.network_interface_id)
        del self.mount_targets[mount_target.id]

    # Access points

    def create_access_point(
        self,
        file_system_id: str,
        client_token: str | None,
        posix_user: dict[str, Any] | None,
        root_directory: dict[str, Any] | None,
        tags: dict[str, str],
    ) -> AccessPoint:
        file_system = self.get_file_system(file_system_id)
        if client_token:
            for existing in self.access_points.values():
                if existing.client_token == client_token:
                    return existing
        access_point = AccessPoint(
            file_system=file_system,
            client_token=client_token,
            posix_user=posix_user,
            root_directory=root_directory,
            tags=tags,
        )
        self.access_points[access_point.id] = access_point
        return access_point

    def get_access_point(self, access_point_id: str) -> AccessPoint:
        access_point = self.access_points.get(_resource_id(access_point_id))
        if not access_point:
            raise ResourceNotFoundException(
                f"Access point '{access_point_id}' does not exist."
            )
        return access_point

    def list_access_points(self, file_system_id: str) -> list[AccessPoint]:
        file_system = self.get_file_system(file_system_id)
        return [
            access_point
            for access_point in self.access_points.values()
            if access_point.file_system_id == file_system.id
        ]

    def delete_access_point(self, access_point_id: str) -> None:
        del self.access_points[self.get_access_point(access_point_id).id]

    # Tags

    def _get_tagged_resource(self, resource_id: str) -> FileSystem | AccessPoint:
        if _resource_id(resource_id).startswith("fsap-"):
            return self.get_access_point(resource_id)
        return self.get_file_system(resource_id)

    def list_tags_for_resource(self, resource_id: str) -> dict[str, str]:
        return self._get_tagged_resource(resource_id).tags

    def tag_resource(self, arn: str, tags: dict[str, str]) -> None:
        self._get_tagged_resource(arn).tags.update(tags)

    def untag_resource(self, arn: str, tag_keys: list[str]) -> None:
        resource = self._get_tagged_resource(arn)
        for key in tag_keys:
            resource.tags.pop(key, None)

    def iter_tagged_resources(self) -> Iterator[TaggedResource]:
        for file_system in self.file_systems.values():
            yield TaggedResource(
                arn=file_system.arn,
                tags=file_system.tags,
                resource_type="s3files:file-system",
            )
        for access_point in self.access_points.values():
            yield TaggedResource(
                arn=access_point.arn,
                tags=access_point.tags,
                resource_type="s3files:access-point",
            )


s3files_backends = BackendDict(
    S3FilesBackend,
    "s3files",
    # botocore does not list any regions for s3files yet
    use_boto3_regions=False,
    additional_regions=[
        "af-south-1",
        "ap-east-1",
        "ap-east-2",
        "ap-northeast-1",
        "ap-northeast-2",
        "ap-northeast-3",
        "ap-south-1",
        "ap-south-2",
        "ap-southeast-1",
        "ap-southeast-2",
        "ap-southeast-3",
        "ap-southeast-4",
        "ap-southeast-5",
        "ap-southeast-6",
        "ap-southeast-7",
        "ca-central-1",
        "ca-west-1",
        "eu-central-1",
        "eu-central-2",
        "eu-north-1",
        "eu-south-1",
        "eu-south-2",
        "eu-west-1",
        "eu-west-2",
        "eu-west-3",
        "il-central-1",
        "me-central-1",
        "me-south-1",
        "mx-central-1",
        "sa-east-1",
        "us-east-1",
        "us-east-2",
        "us-west-1",
        "us-west-2",
    ],
)

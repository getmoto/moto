"""FSxBackend class with methods for supported APIs."""

import time
from collections.abc import Iterator
from typing import Any

from moto.core.base_backend import BackendDict, BaseBackend
from moto.core.common_models import BaseModel
from moto.core.resource_tagging import TaggableResourcesMixin, TaggedResource
from moto.moto_api._internal import mock_random
from moto.utilities.paginator import paginate
from moto.utilities.tagging_service import TaggingService
from moto.utilities.utils import filter_resources

from .exceptions import (
    BadRequest,
    FileSystemNotFound,
    MissingVolumeConfiguration,
    ResourceNotFoundException,
    StorageVirtualMachineNotFound,
    VolumeNotFound,
)
from .utils import FileSystemType

PAGINATION_MODEL = {
    "describe_file_systems": {
        "input_token": "next_token",
        "limit_key": "max_results",
        "limit_default": 50,
        "unique_attribute": "resource_arn",
    },
    "describe_backups": {
        "input_token": "next_token",
        "limit_key": "max_results",
        "limit_default": 50,
        "unique_attribute": "resource_arn",
    },
    "describe_storage_virtual_machines": {
        "input_token": "next_token",
        "limit_key": "max_results",
        "limit_default": 50,
        "unique_attribute": "resource_arn",
    },
    "describe_volumes": {
        "input_token": "next_token",
        "limit_key": "max_results",
        "limit_default": 50,
        "unique_attribute": "resource_arn",
    },
}


class FileSystem(BaseModel):
    def __init__(
        self,
        account_id: str,
        region_name: str,
        file_system_type: str,
        storage_capacity: int,
        storage_type: str,
        subnet_ids: list[str],
        security_group_ids: list[str],
        tags: list[dict[str, str]] | None,
        kms_key_id: str | None,
        windows_configuration: dict[str, Any] | None,
        lustre_configuration: dict[str, Any] | None,
        ontap_configuration: dict[str, Any] | None,
        open_zfs_configuration: dict[str, Any] | None,
        backend: "FSxBackend",
    ) -> None:
        self.file_system_id = f"fs-{mock_random.uuid4().hex[:8]}"
        self.file_system_type = file_system_type
        if self.file_system_type not in FileSystemType.list_values():
            raise ValueError(f"Invalid FileSystemType: {self.file_system_type}")
        self.storage_capacity = storage_capacity
        self.storage_type = storage_type
        self.subnet_ids = subnet_ids
        self.security_group_ids = security_group_ids
        self.dns_name = f"{self.file_system_id}.fsx.{region_name}.amazonaws.com"
        self.kms_key_id = kms_key_id
        self.resource_arn = (
            f"arn:aws:fsx:{region_name}:{account_id}:file-system/{self.file_system_id}"
        )
        self.windows_configuration = windows_configuration
        self.lustre_configuration = lustre_configuration
        self.ontap_configuration = ontap_configuration
        self.open_zfs_configuration = open_zfs_configuration
        self.backend = backend
        if tags:
            self.backend.tagger.tag_resource(self.resource_arn, tags)

    def to_dict(self) -> dict[str, Any]:
        dct = {
            "FileSystemId": self.file_system_id,
            "FileSystemType": self.file_system_type,
            "StorageCapacity": self.storage_capacity,
            "StorageType": self.storage_type,
            "SubnetIds": self.subnet_ids,
            "SecurityGroupIds": self.security_group_ids,
            "Tags": self.backend.list_tags_for_resource(self.resource_arn),
            "DNSName": self.dns_name,
            "KmsKeyId": self.kms_key_id,
            "ResourceARN": self.resource_arn,
            "WindowsConfiguration": self.windows_configuration,
            "LustreConfiguration": self.lustre_configuration,
            "OntapConfiguration": self.ontap_configuration,
            "OpenZFSConfiguration": self.open_zfs_configuration,
        }
        return {k: v for k, v in dct.items() if v}


class Backup(BaseModel):
    def __init__(
        self,
        account_id: str,
        region_name: str,
        file_system_id: str,
        client_request_token: str | None,
        volume_id: str | None,
        tags: list[dict[str, str]] | None,
        backend: "FSxBackend",
    ) -> None:
        self.backup_id = f"backup-{mock_random.uuid4().hex[:8]}"
        self.file_system_id = file_system_id
        self.client_request_token = client_request_token or str(mock_random.uuid4())
        self.volume_id = volume_id
        self.resource_arn = (
            f"arn:aws:fsx:{region_name}:{account_id}:backup/{self.backup_id}"
        )
        self.lifecycle = "CREATING"
        self.creation_time = time.time()
        self.backend = backend
        if tags:
            self.backend.tagger.tag_resource(self.resource_arn, tags)

    def to_dict(self) -> dict[str, Any]:
        dct = {
            "BackupId": self.backup_id,
            "FileSystemId": self.file_system_id,
            "VolumeId": self.volume_id,
            "Lifecycle": self.lifecycle,
            "CreationTime": self.creation_time,
            "Tags": self.backend.list_tags_for_resource(self.resource_arn),
            "ResourceARN": self.resource_arn,
            "ClientRequestToken": self.client_request_token,
        }
        return {k: v for k, v in dct.items() if v is not None}


class StorageVirtualMachine(BaseModel):
    def __init__(
        self,
        account_id: str,
        region_name: str,
        file_system_id: str,
        name: str,
        active_directory_configuration: dict[str, Any] | None,
        root_volume_security_style: str | None,
        tags: list[dict[str, str]] | None,
        backend: "FSxBackend",
    ) -> None:
        self.storage_virtual_machine_id = f"svm-{mock_random.uuid4().hex[:17]}"
        self.file_system_id = file_system_id
        self.name = name
        self.resource_arn = (
            f"arn:aws:fsx:{region_name}:{account_id}:storage-virtual-machine/"
            f"{file_system_id}/{self.storage_virtual_machine_id}"
        )
        self.uuid = str(mock_random.uuid4())
        self.lifecycle = "CREATING"
        self.subtype = "DEFAULT"
        self.creation_time = time.time()
        self.root_volume_security_style = root_volume_security_style or "UNIX"
        self.active_directory_configuration: dict[str, Any] | None = None
        self.update_active_directory_configuration(active_directory_configuration)

        dns_suffix = (
            f"{self.storage_virtual_machine_id}.{file_system_id}"
            f".fsx.{region_name}.amazonaws.com"
        )
        ip_addresses = [
            f"198.19.{mock_random.randint(0, 255)}.{mock_random.randint(1, 254)}"
        ]
        self.endpoints: dict[str, dict[str, Any]] = {
            "Iscsi": {"DNSName": f"iscsi.{dns_suffix}", "IpAddresses": ip_addresses},
            "Management": {"DNSName": dns_suffix, "IpAddresses": ip_addresses},
            "Nfs": {"DNSName": dns_suffix, "IpAddresses": ip_addresses},
        }

        self.backend = backend
        if tags:
            self.backend.tagger.tag_resource(self.resource_arn, tags)

    def update_active_directory_configuration(
        self, configuration: dict[str, Any] | None
    ) -> None:
        if not configuration:
            return
        current = self.active_directory_configuration or {}
        if configuration.get("NetBiosName"):
            current["NetBiosName"] = configuration["NetBiosName"]
        self_managed = configuration.get("SelfManagedActiveDirectoryConfiguration")
        if self_managed:
            # The password is write-only and never returned by AWS
            current.setdefault("SelfManagedActiveDirectoryConfiguration", {}).update(
                {k: v for k, v in self_managed.items() if k != "Password"}
            )
        self.active_directory_configuration = current

    def to_dict(self) -> dict[str, Any]:
        endpoints = dict(self.endpoints)
        if self.active_directory_configuration:
            # The SMB endpoint only exists once the SVM is joined to a domain
            endpoints["Smb"] = {
                "DNSName": self.active_directory_configuration.get(
                    "NetBiosName", self.name
                ),
                "IpAddresses": self.endpoints["Nfs"]["IpAddresses"],
            }
        dct = {
            "ActiveDirectoryConfiguration": self.active_directory_configuration,
            "CreationTime": self.creation_time,
            "Endpoints": endpoints,
            "FileSystemId": self.file_system_id,
            "Lifecycle": self.lifecycle,
            "Name": self.name,
            "ResourceARN": self.resource_arn,
            "StorageVirtualMachineId": self.storage_virtual_machine_id,
            "Subtype": self.subtype,
            "UUID": self.uuid,
            "Tags": self.backend.list_tags_for_resource(self.resource_arn),
            "RootVolumeSecurityStyle": self.root_volume_security_style,
        }
        return {k: v for k, v in dct.items() if v}


class Volume(BaseModel):
    def __init__(
        self,
        account_id: str,
        region_name: str,
        file_system_id: str,
        volume_type: str,
        name: str,
        ontap_configuration: dict[str, Any] | None,
        open_zfs_configuration: dict[str, Any] | None,
        tags: list[dict[str, str]] | None,
        backend: "FSxBackend",
        is_root: bool = False,
    ) -> None:
        self.volume_id = f"fsvol-{mock_random.uuid4().hex[:17]}"
        self.file_system_id = file_system_id
        self.volume_type = volume_type
        self.name = name
        self.is_root = is_root
        self.resource_arn = (
            f"arn:aws:fsx:{region_name}:{account_id}:volume/"
            f"{file_system_id}/{self.volume_id}"
        )
        self.creation_time = time.time()
        self.ontap_configuration = ontap_configuration
        self.open_zfs_configuration = open_zfs_configuration
        # Root volumes are created as part of their parent and are ready at once
        self.lifecycle = self.ready_lifecycle if is_root else "CREATING"
        self.backend = backend
        if tags:
            self.backend.tagger.tag_resource(self.resource_arn, tags)

    @property
    def ready_lifecycle(self) -> str:
        return "CREATED" if self.volume_type == "ONTAP" else "AVAILABLE"

    @property
    def storage_virtual_machine_id(self) -> str | None:
        return (self.ontap_configuration or {}).get("StorageVirtualMachineId")

    @property
    def parent_volume_id(self) -> str | None:
        return (self.open_zfs_configuration or {}).get("ParentVolumeId")

    def update(
        self,
        name: str | None,
        ontap_configuration: dict[str, Any] | None,
        open_zfs_configuration: dict[str, Any] | None,
    ) -> None:
        if name:
            self.name = name
        if ontap_configuration and self.ontap_configuration is not None:
            self.ontap_configuration.update(ontap_configuration)
            _sync_ontap_volume_size(self.ontap_configuration, ontap_configuration)
        if open_zfs_configuration and self.open_zfs_configuration is not None:
            self.open_zfs_configuration.update(open_zfs_configuration)

    def to_dict(self) -> dict[str, Any]:
        dct = {
            "CreationTime": self.creation_time,
            "FileSystemId": self.file_system_id,
            "Lifecycle": self.lifecycle,
            "Name": self.name,
            "OntapConfiguration": self.ontap_configuration,
            "ResourceARN": self.resource_arn,
            "Tags": self.backend.list_tags_for_resource(self.resource_arn),
            "VolumeId": self.volume_id,
            "VolumeType": self.volume_type,
            "OpenZFSConfiguration": self.open_zfs_configuration,
        }
        return {k: v for k, v in dct.items() if v}


def _sync_ontap_volume_size(
    configuration: dict[str, Any], requested: dict[str, Any]
) -> None:
    """Keep SizeInMegabytes and SizeInBytes consistent with whichever was given."""
    if requested.get("SizeInBytes") is not None:
        configuration["SizeInMegabytes"] = requested["SizeInBytes"] // (1024 * 1024)
    elif requested.get("SizeInMegabytes") is not None:
        configuration["SizeInBytes"] = requested["SizeInMegabytes"] * 1024 * 1024


class FSxBackend(BaseBackend, TaggableResourcesMixin):
    """Implementation of FSx APIs."""

    SERVICE_NAMESPACE = "fsx"

    def __init__(self, region_name: str, account_id: str) -> None:
        super().__init__(region_name, account_id)
        self.file_systems: dict[str, FileSystem] = {}
        self.backups: dict[str, Backup] = {}
        self.storage_virtual_machines: dict[str, StorageVirtualMachine] = {}
        self.volumes: dict[str, Volume] = {}
        self.tagger = TaggingService()

    def create_file_system(
        self,
        client_request_token: str,
        file_system_type: str,
        storage_capacity: int,
        storage_type: str,
        subnet_ids: list[str],
        security_group_ids: list[str],
        tags: list[dict[str, str]] | None,
        kms_key_id: str | None,
        windows_configuration: dict[str, Any] | None,
        lustre_configuration: dict[str, Any] | None,
        ontap_configuration: dict[str, Any] | None,
        file_system_type_version: str | None,
        open_zfs_configuration: dict[str, Any] | None,
    ) -> FileSystem:
        file_system = FileSystem(
            account_id=self.account_id,
            region_name=self.region_name,
            file_system_type=file_system_type,
            storage_capacity=storage_capacity,
            storage_type=storage_type,
            subnet_ids=subnet_ids,
            security_group_ids=security_group_ids,
            tags=tags,
            kms_key_id=kms_key_id,
            windows_configuration=windows_configuration,
            ontap_configuration=ontap_configuration,
            open_zfs_configuration=open_zfs_configuration,
            lustre_configuration=lustre_configuration,
            backend=self,
        )

        file_system_id = file_system.file_system_id

        self.file_systems[file_system_id] = file_system
        if tags:
            self.tagger.tag_resource(file_system.resource_arn, tags)
        if file_system_type == FileSystemType.OPEN_ZFS:
            # Every OpenZFS file system comes with a root volume
            root_volume = self._add_volume(
                file_system_id=file_system_id,
                volume_type="OPENZFS",
                name="fsx",
                open_zfs_configuration=self._open_zfs_volume_configuration(
                    {"VolumePath": "/fsx"}
                ),
                is_root=True,
            )
            file_system.open_zfs_configuration = {
                **(open_zfs_configuration or {}),
                "RootVolumeId": root_volume.volume_id,
            }
        return file_system

    @paginate(pagination_model=PAGINATION_MODEL)
    def describe_file_systems(self, file_system_ids: list[str]) -> list[FileSystem]:
        file_systems = []
        if not file_system_ids:
            file_systems = list(self.file_systems.values())
        else:
            for id in file_system_ids:
                if id in self.file_systems:
                    file_systems.append(self.file_systems[id])
        return file_systems

    def delete_file_system(
        self,
        file_system_id: str,
        client_request_token: str,
        windows_configuration: dict[str, Any] | None,
        lustre_configuration: dict[str, Any] | None,
        open_zfs_configuration: dict[str, Any] | None,
    ) -> tuple[
        str,
        str,
        dict[str, Any] | None,
        dict[str, Any] | None,
        dict[str, Any] | None,
    ]:
        if file_system_id not in self.file_systems:
            raise FileSystemNotFound(file_system_id)
        file_system_type = self.file_systems[file_system_id].file_system_type
        if any(
            svm.file_system_id == file_system_id
            for svm in self.storage_virtual_machines.values()
        ):
            raise BadRequest(
                f"Cannot delete file system {file_system_id} while it has "
                "storage virtual machines. Delete the storage virtual machines first."
            )
        fs_volumes = [
            v for v in self.volumes.values() if v.file_system_id == file_system_id
        ]
        options = (open_zfs_configuration or {}).get("Options") or []
        if (
            any(not v.is_root for v in fs_volumes)
            and "DELETE_CHILD_VOLUMES_AND_SNAPSHOTS" not in options
        ):
            raise BadRequest(
                f"Cannot delete file system {file_system_id} while it has child "
                "volumes. Delete the volumes first, or use the "
                "DELETE_CHILD_VOLUMES_AND_SNAPSHOTS option."
            )
        for volume in fs_volumes:
            self._remove_volume(volume)

        lifecycle = "DELETING"
        self.file_systems.pop(file_system_id)

        windows_response = None
        lustre_response = None
        open_zfs_response = None

        # No final backup is taken, so only the requested tags are echoed back
        def final_backup_response(
            configuration: dict[str, Any] | None,
        ) -> dict[str, Any]:
            return {"FinalBackupTags": (configuration or {}).get("FinalBackupTags", [])}

        if file_system_type == FileSystemType.WINDOWS:
            windows_response = final_backup_response(windows_configuration)
        elif file_system_type == FileSystemType.LUSTRE:
            lustre_response = final_backup_response(lustre_configuration)
        elif file_system_type == FileSystemType.OPEN_ZFS:
            open_zfs_response = final_backup_response(open_zfs_configuration)

        return (
            file_system_id,
            lifecycle,
            windows_response,
            lustre_response,
            open_zfs_response,
        )

    def create_backup(
        self,
        file_system_id: str | None,
        client_request_token: str | None,
        volume_id: str | None,
        tags: list[dict[str, str]] | None,
    ) -> Backup:
        if volume_id and not file_system_id:
            # Volume backups are requested with only the VolumeId
            file_system_id = self._get_volume(volume_id).file_system_id
        if not file_system_id or file_system_id not in self.file_systems:
            raise ResourceNotFoundException(
                msg=f"FSx resource, {file_system_id} does not exist"
            )
        backup = Backup(
            account_id=self.account_id,
            region_name=self.region_name,
            file_system_id=file_system_id,
            client_request_token=client_request_token,
            volume_id=volume_id,
            tags=tags,
            backend=self,
        )
        self.backups[backup.backup_id] = backup
        if tags:
            self.tagger.tag_resource(backup.resource_arn, tags)
        return backup

    def delete_backup(
        self, backup_id: str, client_request_token: str | None
    ) -> dict[str, Any]:
        if backup_id not in self.backups:
            raise ResourceNotFoundException(
                msg=f"FSx resource, {backup_id} does not exist"
            )
        self.backups.pop(backup_id)

        return {"BackupId": backup_id, "Lifecycle": "DELETED"}

    @paginate(pagination_model=PAGINATION_MODEL)
    def describe_backups(
        self,
        backup_ids: list[str],
        filters: list[dict[str, Any]] | None = None,
    ) -> list[Backup]:
        backups = []
        if not backup_ids:
            backups = list(self.backups.values())
        else:
            for id in backup_ids:
                if id in self.backups:
                    backups.append(self.backups[id])

        attr_pairs = (
            ("file-system-id", "file_system_id"),
            ("backup-type", "backup_type"),
            ("file-system-type", "file_system_type"),
            ("volume-id", "volume_id"),
            ("data-repository-type", "data_repository_type"),
            ("file-cache-id", "file_cache_id"),
            ("file-cache-type", "file_cache_type"),
        )

        if filters:
            filter_dict = {f["Name"]: f["Values"] for f in filters}
            backups = filter_resources(backups, filter_dict, attr_pairs)
        return backups

    def create_storage_virtual_machine(
        self,
        file_system_id: str,
        name: str,
        active_directory_configuration: dict[str, Any] | None,
        client_request_token: str | None,
        svm_admin_password: str | None,
        root_volume_security_style: str | None,
        tags: list[dict[str, str]] | None,
    ) -> StorageVirtualMachine:
        if file_system_id not in self.file_systems:
            raise FileSystemNotFound(file_system_id)
        if self.file_systems[file_system_id].file_system_type != FileSystemType.ONTAP:
            raise BadRequest(
                f"File system {file_system_id} is not an ONTAP file system. "
                "Storage virtual machines can only be created on ONTAP file systems."
            )
        svm = StorageVirtualMachine(
            account_id=self.account_id,
            region_name=self.region_name,
            file_system_id=file_system_id,
            name=name,
            active_directory_configuration=active_directory_configuration,
            root_volume_security_style=root_volume_security_style,
            tags=tags,
            backend=self,
        )
        self.storage_virtual_machines[svm.storage_virtual_machine_id] = svm
        # Every SVM comes with a root volume
        self._add_volume(
            file_system_id=file_system_id,
            volume_type="ONTAP",
            name=f"{name}_root",
            ontap_configuration=self._ontap_volume_configuration(
                svm, {"JunctionPath": "/", "SizeInMegabytes": 1024}, is_root=True
            ),
            is_root=True,
        )
        return svm

    def _get_storage_virtual_machine(
        self, storage_virtual_machine_id: str
    ) -> StorageVirtualMachine:
        if storage_virtual_machine_id not in self.storage_virtual_machines:
            raise StorageVirtualMachineNotFound(storage_virtual_machine_id)
        return self.storage_virtual_machines[storage_virtual_machine_id]

    @paginate(pagination_model=PAGINATION_MODEL)
    def describe_storage_virtual_machines(
        self,
        storage_virtual_machine_ids: list[str] | None = None,
        filters: list[dict[str, Any]] | None = None,
    ) -> list[StorageVirtualMachine]:
        if storage_virtual_machine_ids:
            svms = [
                self._get_storage_virtual_machine(svm_id)
                for svm_id in storage_virtual_machine_ids
            ]
        else:
            svms = list(self.storage_virtual_machines.values())

        if filters:
            filter_dict = {f["Name"]: f["Values"] for f in filters}
            attr_pairs = (("file-system-id", "file_system_id"),)
            svms = filter_resources(svms, filter_dict, attr_pairs)

        # Creation completes as soon as the SVM is first described
        for svm in svms:
            if svm.lifecycle == "CREATING":
                svm.lifecycle = "CREATED"
        return svms

    def update_storage_virtual_machine(
        self,
        storage_virtual_machine_id: str,
        active_directory_configuration: dict[str, Any] | None,
        client_request_token: str | None,
        svm_admin_password: str | None,
    ) -> StorageVirtualMachine:
        svm = self._get_storage_virtual_machine(storage_virtual_machine_id)
        svm.update_active_directory_configuration(active_directory_configuration)
        return svm

    def delete_storage_virtual_machine(
        self, storage_virtual_machine_id: str, client_request_token: str | None
    ) -> StorageVirtualMachine:
        svm = self._get_storage_virtual_machine(storage_virtual_machine_id)
        svm_volumes = [
            v
            for v in self.volumes.values()
            if v.storage_virtual_machine_id == storage_virtual_machine_id
        ]
        if any(not v.is_root for v in svm_volumes):
            raise BadRequest(
                f"Cannot delete storage virtual machine {storage_virtual_machine_id} "
                "while it has non-root volumes. Delete the volumes first."
            )
        for volume in svm_volumes:
            self._remove_volume(volume)
        self.storage_virtual_machines.pop(storage_virtual_machine_id)
        self.tagger.delete_all_tags_for_resource(svm.resource_arn)
        svm.lifecycle = "DELETING"
        return svm

    @staticmethod
    def _ontap_volume_configuration(
        svm: StorageVirtualMachine, requested: dict[str, Any], is_root: bool = False
    ) -> dict[str, Any]:
        configuration = {
            "FlexCacheEndpointType": "NONE",
            "SecurityStyle": svm.root_volume_security_style,
            "StorageEfficiencyEnabled": False,
            "StorageVirtualMachineId": svm.storage_virtual_machine_id,
            "StorageVirtualMachineRoot": is_root,
            "TieringPolicy": {"Name": "SNAPSHOT_ONLY", "CoolingPeriod": 2},
            "UUID": str(mock_random.uuid4()),
            "OntapVolumeType": "RW",
            "SnapshotPolicy": "default",
            "CopyTagsToBackups": False,
            "VolumeStyle": "FLEXVOL",
            **requested,
        }
        _sync_ontap_volume_size(configuration, requested)
        return configuration

    @staticmethod
    def _open_zfs_volume_configuration(requested: dict[str, Any]) -> dict[str, Any]:
        return {
            "RecordSizeKiB": 128,
            "DataCompressionType": "NONE",
            "CopyTagsToSnapshots": False,
            "ReadOnly": False,
            **requested,
        }

    def _add_volume(
        self,
        file_system_id: str,
        volume_type: str,
        name: str,
        ontap_configuration: dict[str, Any] | None = None,
        open_zfs_configuration: dict[str, Any] | None = None,
        tags: list[dict[str, str]] | None = None,
        is_root: bool = False,
    ) -> Volume:
        volume = Volume(
            account_id=self.account_id,
            region_name=self.region_name,
            file_system_id=file_system_id,
            volume_type=volume_type,
            name=name,
            ontap_configuration=ontap_configuration,
            open_zfs_configuration=open_zfs_configuration,
            tags=tags,
            backend=self,
            is_root=is_root,
        )
        self.volumes[volume.volume_id] = volume
        return volume

    def _remove_volume(self, volume: Volume) -> None:
        self.volumes.pop(volume.volume_id, None)
        self.tagger.delete_all_tags_for_resource(volume.resource_arn)

    def _get_volume(self, volume_id: str) -> Volume:
        if volume_id not in self.volumes:
            raise VolumeNotFound(volume_id)
        return self.volumes[volume_id]

    def _child_volumes(self, volume: Volume) -> list[Volume]:
        """All OpenZFS descendants of the given volume."""
        children = []
        for candidate in list(self.volumes.values()):
            if candidate.parent_volume_id == volume.volume_id:
                children.append(candidate)
                children.extend(self._child_volumes(candidate))
        return children

    def create_volume(
        self,
        volume_type: str,
        name: str,
        ontap_configuration: dict[str, Any] | None,
        open_zfs_configuration: dict[str, Any] | None,
        client_request_token: str | None,
        tags: list[dict[str, str]] | None,
    ) -> Volume:
        if volume_type == "ONTAP":
            if not ontap_configuration:
                raise MissingVolumeConfiguration(volume_type)
            svm = self._get_storage_virtual_machine(
                ontap_configuration["StorageVirtualMachineId"]
            )
            return self._add_volume(
                file_system_id=svm.file_system_id,
                volume_type=volume_type,
                name=name,
                ontap_configuration=self._ontap_volume_configuration(
                    svm, ontap_configuration
                ),
                tags=tags,
            )

        if not open_zfs_configuration:
            raise MissingVolumeConfiguration(volume_type)
        parent = self._get_volume(open_zfs_configuration["ParentVolumeId"])
        if parent.volume_type != "OPENZFS":
            raise BadRequest(
                f"Parent volume {parent.volume_id} is not an OpenZFS volume."
            )
        parent_path = (parent.open_zfs_configuration or {}).get("VolumePath", "")
        return self._add_volume(
            file_system_id=parent.file_system_id,
            volume_type=volume_type,
            name=name,
            open_zfs_configuration=self._open_zfs_volume_configuration(
                {**open_zfs_configuration, "VolumePath": f"{parent_path}/{name}"}
            ),
            tags=tags,
        )

    @paginate(pagination_model=PAGINATION_MODEL)
    def describe_volumes(
        self,
        volume_ids: list[str] | None = None,
        filters: list[dict[str, Any]] | None = None,
    ) -> list[Volume]:
        if volume_ids:
            volumes = [self._get_volume(volume_id) for volume_id in volume_ids]
        else:
            volumes = list(self.volumes.values())

        if filters:
            filter_dict = {f["Name"]: f["Values"] for f in filters}
            attr_pairs = (
                ("file-system-id", "file_system_id"),
                ("storage-virtual-machine-id", "storage_virtual_machine_id"),
            )
            volumes = filter_resources(volumes, filter_dict, attr_pairs)

        # Creation completes as soon as the volume is first described
        for volume in volumes:
            if volume.lifecycle == "CREATING":
                volume.lifecycle = volume.ready_lifecycle
        return volumes

    def update_volume(
        self,
        volume_id: str,
        name: str | None,
        ontap_configuration: dict[str, Any] | None,
        open_zfs_configuration: dict[str, Any] | None,
        client_request_token: str | None,
    ) -> Volume:
        volume = self._get_volume(volume_id)
        volume.update(name, ontap_configuration, open_zfs_configuration)
        return volume

    def delete_volume(
        self,
        volume_id: str,
        ontap_configuration: dict[str, Any] | None,
        open_zfs_configuration: dict[str, Any] | None,
        client_request_token: str | None,
    ) -> tuple[Volume, dict[str, Any] | None]:
        """
        Deleting an ONTAP volume takes a final backup, unless SkipFinalBackup is set.
        """
        volume = self._get_volume(volume_id)
        if volume.is_root:
            raise BadRequest(
                f"Cannot delete root volume {volume_id}. It is deleted together "
                "with its storage virtual machine or file system."
            )

        ontap_response = None
        if volume.volume_type == "ONTAP":
            ontap_configuration = ontap_configuration or {}
            if not ontap_configuration.get("SkipFinalBackup"):
                final_backup_tags = ontap_configuration.get("FinalBackupTags")
                backup = self.create_backup(
                    file_system_id=volume.file_system_id,
                    client_request_token=None,
                    volume_id=volume_id,
                    tags=final_backup_tags,
                )
                ontap_response = {"FinalBackupId": backup.backup_id}
                if final_backup_tags:
                    ontap_response["FinalBackupTags"] = final_backup_tags
        else:
            children = self._child_volumes(volume)
            options = (open_zfs_configuration or {}).get("Options") or []
            if children and "DELETE_CHILD_VOLUMES_AND_SNAPSHOTS" not in options:
                raise BadRequest(
                    f"Cannot delete volume {volume_id} while it has child volumes. "
                    "Use the DELETE_CHILD_VOLUMES_AND_SNAPSHOTS option."
                )
            for child in children:
                self._remove_volume(child)

        self._remove_volume(volume)
        volume.lifecycle = "DELETING"
        return volume, ontap_response

    def list_tags_for_resource(self, resource_arn: str) -> list[dict[str, str]]:
        """
        Pagination is not yet implemented
        """
        if self.tagger.has_tags(resource_arn):
            return self.tagger.list_tags_for_resource(resource_arn)["Tags"]
        return []

    # Resource Groups Tagging API (TaggableResourcesMixin method overrides)
    def iter_tagged_resources(self) -> Iterator[TaggedResource]:
        for backup in self.backups.values():
            yield TaggedResource(
                arn=backup.resource_arn,
                tags=self.tagger.get_tag_dict_for_resource(backup.resource_arn),
                resource_type="fsx:backup",
            )
        for fs in self.file_systems.values():
            yield TaggedResource(
                arn=fs.resource_arn,
                tags=self.tagger.get_tag_dict_for_resource(fs.resource_arn),
                resource_type="fsx:file-system",
            )
        for svm in self.storage_virtual_machines.values():
            yield TaggedResource(
                arn=svm.resource_arn,
                tags=self.tagger.get_tag_dict_for_resource(svm.resource_arn),
                resource_type="fsx:storage-virtual-machine",
            )
        for volume in self.volumes.values():
            yield TaggedResource(
                arn=volume.resource_arn,
                tags=self.tagger.get_tag_dict_for_resource(volume.resource_arn),
                resource_type="fsx:volume",
            )

    def tag_resource(self, arn: str, tags: dict[str, str]) -> None:
        self.tagger.tag_resource(arn, self.tagger.convert_dict_to_tags_input(tags))

    def untag_resource(self, arn: str, tag_keys: list[str]) -> None:
        self.tagger.untag_resource_using_names(arn, tag_keys)


fsx_backends = BackendDict(FSxBackend, "fsx")

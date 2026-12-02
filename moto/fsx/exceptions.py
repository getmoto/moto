"""Exceptions raised by the fsx service."""

from moto.core.exceptions import JsonRESTError


class ResourceNotFoundException(JsonRESTError):
    def __init__(self, msg: str):
        super().__init__("ResourceNotFoundException", f"{msg}")


class FileSystemNotFound(JsonRESTError):
    def __init__(self, file_system_id: str):
        super().__init__(
            "FileSystemNotFound", f"File system '{file_system_id}' does not exist."
        )


class StorageVirtualMachineNotFound(JsonRESTError):
    def __init__(self, storage_virtual_machine_id: str):
        super().__init__(
            "StorageVirtualMachineNotFound",
            f"Storage virtual machine '{storage_virtual_machine_id}' does not exist.",
        )


class BadRequest(JsonRESTError):
    def __init__(self, msg: str):
        super().__init__("BadRequest", msg)


class VolumeNotFound(JsonRESTError):
    def __init__(self, volume_id: str):
        super().__init__("VolumeNotFound", f"Volume '{volume_id}' does not exist.")


class MissingVolumeConfiguration(JsonRESTError):
    def __init__(self, volume_type: str):
        super().__init__(
            "MissingVolumeConfiguration",
            f"A volume configuration is required for volume type {volume_type}.",
        )

from typing import Any

from moto.core.responses import (
    ActionResult,
    BaseResponse,
    EmptyResult,
    PaginatedResult,
)
from moto.secretsmanager.exceptions import (
    InvalidParameterException,
    InvalidRequestException,
    ValidationException,
)

from .models import (
    LIST_SECRETS_SORT_KEYS,
    SecretsManagerBackend,
    filter_keys,
    secretsmanager_backends,
)


def _validate_filters(filters: list[dict[str, Any]]) -> None:
    for idx, f in enumerate(filters):
        filter_key = f.get("Key", None)
        filter_values = f.get("Values", None)
        if filter_key is None:
            raise InvalidParameterException("Invalid filter key")
        if filter_key not in filter_keys():
            raise ValidationException(
                f"1 validation error detected: Value '{filter_key}' at 'filters.{(idx + 1)}.member.key' failed to satisfy constraint: "
                "Member must satisfy enum value set: [all, name, tag-key, description, tag-value]"
            )
        if filter_values is None:
            raise InvalidParameterException(
                f"Invalid filter values for key: {filter_key}"
            )


def _validate_enum(value: str | None, field: str, allowed: list[str]) -> None:
    if value is not None and value not in allowed:
        raise ValidationException(
            f"1 validation error detected: Value '{value}' at '{field}' failed to satisfy constraint: "
            f"Member must satisfy enum value set: [{', '.join(allowed)}]"
        )


class SecretsManagerResponse(BaseResponse):
    def __init__(self) -> None:
        super().__init__(service_name="secretsmanager")
        self.automated_parameter_parsing = True

    @property
    def backend(self) -> SecretsManagerBackend:
        return secretsmanager_backends[self.current_account][self.region]

    def _determine_resource(self) -> str:
        secret_id = self._get_param("SecretId")
        if secret_id:
            secret = self.backend.secrets.get(secret_id)
            if secret:
                return secret.arn
        return "*"

    def cancel_rotate_secret(self) -> ActionResult:
        secret_id = self._get_param("SecretId")
        result = self.backend.cancel_rotate_secret(secret_id=secret_id)
        return ActionResult(result)

    def get_secret_value(self) -> ActionResult:
        secret_id = self._get_param("SecretId")
        version_id = self._get_param("VersionId")
        version_stage = self._get_param("VersionStage")
        value = self.backend.get_secret_value(
            secret_id=secret_id, version_id=version_id, version_stage=version_stage
        )
        return ActionResult(value)

    def batch_get_secret_value(self) -> ActionResult:
        secret_id_list = self._get_param("SecretIdList", if_none=[])
        filters = self._get_param("Filters", if_none=[])
        max_results = self._get_int_param("MaxResults")
        secret_values, errors = self.backend.batch_get_secret_value(
            secret_id_list=secret_id_list,
            filters=filters,
            max_results=max_results,
        )
        return PaginatedResult({"SecretValues": secret_values, "Errors": errors})

    def create_secret(self) -> ActionResult:
        name = self._get_param("Name")
        secret_string = self._get_param("SecretString")
        secret_binary = self._get_param("SecretBinary")
        description = self._get_param("Description", if_none="")
        tags = self._get_param("Tags", if_none=[])
        kms_key_id = self._get_param("KmsKeyId")
        client_request_token = self._get_param("ClientRequestToken")
        replica_regions = self._get_param("AddReplicaRegions", [])
        force_overwrite = self._get_bool_param("ForceOverwriteReplicaSecret", False)

        result = self.backend.create_secret(
            name=name,
            secret_string=secret_string,
            secret_binary=secret_binary,
            description=description,
            tags=tags,
            kms_key_id=kms_key_id,
            client_request_token=client_request_token,
            replica_regions=replica_regions,
            force_overwrite=force_overwrite,
        )
        return ActionResult(result)

    def update_secret(self) -> ActionResult:
        secret_id = self._get_param("SecretId")
        secret_string = self._get_param("SecretString")
        secret_binary = self._get_param("SecretBinary")
        description = self._get_param("Description")
        client_request_token = self._get_param("ClientRequestToken")
        kms_key_id = self._get_param("KmsKeyId", if_none=None)
        result = self.backend.update_secret(
            secret_id=secret_id,
            secret_string=secret_string,
            secret_binary=secret_binary,
            client_request_token=client_request_token,
            kms_key_id=kms_key_id,
            description=description,
        )
        return ActionResult(result)

    def get_random_password(self) -> ActionResult:
        password_length = self._get_param("PasswordLength", if_none=32)
        exclude_characters = self._get_param("ExcludeCharacters", if_none="")
        exclude_numbers = self._get_param("ExcludeNumbers", if_none=False)
        exclude_punctuation = self._get_param("ExcludePunctuation", if_none=False)
        exclude_uppercase = self._get_param("ExcludeUppercase", if_none=False)
        exclude_lowercase = self._get_param("ExcludeLowercase", if_none=False)
        include_space = self._get_param("IncludeSpace", if_none=False)
        require_each_included_type = self._get_param(
            "RequireEachIncludedType", if_none=True
        )
        result = self.backend.get_random_password(
            password_length=password_length,
            exclude_characters=exclude_characters,
            exclude_numbers=exclude_numbers,
            exclude_punctuation=exclude_punctuation,
            exclude_uppercase=exclude_uppercase,
            exclude_lowercase=exclude_lowercase,
            include_space=include_space,
            require_each_included_type=require_each_included_type,
        )
        return ActionResult(result)

    def describe_secret(self) -> ActionResult:
        secret_id = self._get_param("SecretId")
        secret = self.backend.describe_secret(secret_id=secret_id)
        return ActionResult(secret.to_dict())

    def rotate_secret(self) -> ActionResult:
        client_request_token = self._get_param("ClientRequestToken")
        rotation_lambda_arn = self._get_param("RotationLambdaARN")
        rotation_rules = self._get_param("RotationRules")
        secret_id = self._get_param("SecretId")
        rotate_immediately = self._get_bool_param("RotateImmediately", True)
        result = self.backend.rotate_secret(
            secret_id=secret_id,
            client_request_token=client_request_token,
            rotation_lambda_arn=rotation_lambda_arn,
            rotation_rules=rotation_rules,
            rotate_immediately=rotate_immediately,
        )
        return ActionResult(result)

    def put_secret_value(self) -> ActionResult:
        secret_id = self._get_param("SecretId", if_none="")
        secret_string = self._get_param("SecretString")
        secret_binary = self._get_param("SecretBinary")
        client_request_token = self._get_param("ClientRequestToken")
        if not secret_binary and not secret_string:
            raise InvalidRequestException(
                "You must provide either SecretString or SecretBinary."
            )
        version_stages = self._get_param("VersionStages", if_none=["AWSCURRENT"])
        if not isinstance(version_stages, list):
            version_stages = [version_stages]

        result = self.backend.put_secret_value(
            secret_id=secret_id,
            secret_binary=secret_binary,
            secret_string=secret_string,
            version_stages=version_stages,
            client_request_token=client_request_token,
        )
        return ActionResult(result)

    def list_secret_version_ids(self) -> ActionResult:
        secret_id = self._get_param("SecretId", if_none="")
        include_deprecated = self._get_bool_param("IncludeDeprecated", False)
        result = self.backend.list_secret_version_ids(secret_id, include_deprecated)
        return PaginatedResult(result)

    def list_secrets(self) -> ActionResult:
        filters = self._get_param("Filters", if_none=[])
        _validate_filters(filters)
        include_planned_deletion = self._get_param(
            "IncludePlannedDeletion", if_none=False
        )
        sort_by = self._get_param("SortBy")
        sort_order = self._get_param("SortOrder")
        _validate_enum(sort_by, "sortBy", list(LIST_SECRETS_SORT_KEYS))
        _validate_enum(sort_order, "sortOrder", ["asc", "desc"])
        secret_list = self.backend.list_secrets(
            filters=filters,
            include_planned_deletion=include_planned_deletion,
            sort_by=sort_by,
            sort_order=sort_order,
        )
        return PaginatedResult({"SecretList": secret_list})

    def delete_secret(self) -> ActionResult:
        secret_id = self._get_param("SecretId")
        recovery_window_in_days = self._get_param("RecoveryWindowInDays")
        force_delete_without_recovery = self._get_param("ForceDeleteWithoutRecovery")
        arn, name, deletion_date = self.backend.delete_secret(
            secret_id=secret_id,
            recovery_window_in_days=recovery_window_in_days,
            force_delete_without_recovery=force_delete_without_recovery,
        )
        return ActionResult({"ARN": arn, "Name": name, "DeletionDate": deletion_date})

    def restore_secret(self) -> ActionResult:
        secret_id = self._get_param("SecretId")
        arn, name = self.backend.restore_secret(secret_id=secret_id)
        return ActionResult({"ARN": arn, "Name": name})

    def get_resource_policy(self) -> ActionResult:
        secret_id = self._get_param("SecretId")
        result = self.backend.get_resource_policy(secret_id=secret_id)
        return ActionResult(result)

    def put_resource_policy(self) -> ActionResult:
        secret_id = self._get_param("SecretId")
        policy = self._get_param("ResourcePolicy")
        arn, name = self.backend.put_resource_policy(secret_id, policy)
        return ActionResult({"ARN": arn, "Name": name})

    def delete_resource_policy(self) -> ActionResult:
        secret_id = self._get_param("SecretId")
        arn, name = self.backend.delete_resource_policy(secret_id)
        return ActionResult({"ARN": arn, "Name": name})

    def tag_resource(self) -> ActionResult:
        secret_id = self._get_param("SecretId")
        tags = self._get_param("Tags", if_none=[]) or []
        tags = {tag["Key"]: tag.get("Value") for tag in tags}
        self.backend.tag_resource(secret_id, tags)
        return EmptyResult()

    def untag_resource(self) -> ActionResult:
        secret_id = self._get_param("SecretId")
        tag_keys = self._get_param("TagKeys", if_none=[]) or []
        self.backend.untag_resource(secret_id, tag_keys)
        return EmptyResult()

    def update_secret_version_stage(self) -> ActionResult:
        secret_id = self._get_param("SecretId")
        version_stage = self._get_param("VersionStage")
        remove_from_version_id = self._get_param("RemoveFromVersionId")
        move_to_version_id = self._get_param("MoveToVersionId")
        arn, name = self.backend.update_secret_version_stage(
            secret_id=secret_id,
            version_stage=version_stage,
            remove_from_version_id=remove_from_version_id,
            move_to_version_id=move_to_version_id,
        )
        return ActionResult({"ARN": arn, "Name": name})

    def replicate_secret_to_regions(self) -> ActionResult:
        secret_id = self._get_param("SecretId")
        replica_regions = self._get_param("AddReplicaRegions", [])
        force_overwrite = self._get_bool_param("ForceOverwriteReplicaSecret", False)

        arn, statuses = self.backend.replicate_secret_to_regions(
            secret_id, replica_regions, force_overwrite=force_overwrite
        )
        return ActionResult({"ARN": arn, "ReplicationStatus": statuses})

    def remove_regions_from_replication(self) -> ActionResult:
        secret_id = self._get_param("SecretId")
        replica_regions = self._get_param("RemoveReplicaRegions", [])

        arn, statuses = self.backend.remove_regions_from_replication(
            secret_id, replica_regions
        )
        return ActionResult({"ARN": arn, "ReplicationStatus": statuses})

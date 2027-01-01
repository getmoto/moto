"""SecurityLakeBackend class with methods for supported APIs."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import datetime
from typing import Any

from moto.core.base_backend import BackendDict, BaseBackend
from moto.core.common_models import BaseModel
from moto.core.resource_tagging import TaggableResourcesMixin, TaggedResource
from moto.core.utils import utcnow
from moto.moto_api._internal import mock_random
from moto.utilities.utils import get_partition

from .exceptions import (
    BadRequestException,
    ConflictException,
    ResourceNotFoundException,
)

S3_MANAGED_KEY = "S3_MANAGED_KEY"
DEFAULT_AWS_SOURCE_VERSION = "2.0"
DEFAULT_CUSTOM_SOURCE_VERSION = "1.0"
SERVICE_PRINCIPAL = "securitylake.amazonaws.com"
MAX_BUCKET_NAME_LENGTH = 63


class DataLake(BaseModel):
    def __init__(
        self,
        account_id: str,
        region_name: str,
        meta_store_manager_role_arn: str,
        encryption_configuration: dict[str, Any] | None,
        lifecycle_configuration: dict[str, Any] | None,
        replication_configuration: dict[str, Any] | None,
        tags: dict[str, str],
    ):
        self.account_id = account_id
        self.region = region_name
        self.partition = get_partition(region_name)
        self.arn = f"arn:{self.partition}:securitylake:{region_name}:{account_id}:data-lake/default"
        self.meta_store_manager_role_arn = meta_store_manager_role_arn
        self.encryption_configuration = encryption_configuration or {
            "kmsKeyId": S3_MANAGED_KEY
        }
        self.lifecycle_configuration = lifecycle_configuration
        self.replication_configuration = replication_configuration
        self.tags = tags
        self.create_status = "COMPLETED"
        self.update_status: dict[str, Any] | None = None
        prefix = f"aws-security-data-lake-{region_name}-"
        suffix_length = min(30, MAX_BUCKET_NAME_LENGTH - len(prefix))
        self.bucket_name = prefix + mock_random.get_random_string(
            suffix_length, lower_case=True
        )
        self.s3_bucket_arn = f"arn:{self.partition}:s3:::{self.bucket_name}"

    def default_bucket_policy(self) -> str:
        return json.dumps(
            {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Effect": "Deny",
                        "Principal": {"AWS": "*"},
                        "Action": "s3:*",
                        "Resource": [
                            f"{self.s3_bucket_arn}/*",
                            self.s3_bucket_arn,
                        ],
                        "Condition": {"Bool": {"aws:SecureTransport": "false"}},
                    },
                    {
                        "Sid": "PutSecurityLakeObject",
                        "Effect": "Allow",
                        "Principal": {"Service": SERVICE_PRINCIPAL},
                        "Action": "s3:PutObject",
                        "Resource": [
                            f"{self.s3_bucket_arn}/*",
                            self.s3_bucket_arn,
                        ],
                        "Condition": {
                            "StringEquals": {
                                "aws:SourceAccount": self.account_id,
                                "s3:x-amz-acl": "bucket-owner-full-control",
                            },
                            "ArnLike": {
                                "aws:SourceArn": f"arn:{self.partition}:securitylake:{self.region}:{self.account_id}:*"
                            },
                        },
                    },
                ],
            }
        )

    def bucket_encryption(self) -> dict[str, Any]:
        kms_key_id = self.encryption_configuration.get("kmsKeyId")
        if kms_key_id and kms_key_id != S3_MANAGED_KEY:
            default = {"SSEAlgorithm": "aws:kms", "KMSMasterKeyID": kms_key_id}
        else:
            default = {"SSEAlgorithm": "AES256"}
        return {"Rule": {"ApplyServerSideEncryptionByDefault": default}}

    def to_dict(self) -> dict[str, Any]:
        dct = {
            "createStatus": self.create_status,
            "dataLakeArn": self.arn,
            "encryptionConfiguration": self.encryption_configuration,
            "lifecycleConfiguration": self.lifecycle_configuration,
            "region": self.region,
            "replicationConfiguration": self.replication_configuration,
            "s3BucketArn": self.s3_bucket_arn,
            "updateStatus": self.update_status,
        }
        return {k: v for k, v in dct.items() if v is not None}


class Subscriber(BaseModel):
    def __init__(
        self,
        account_id: str,
        region_name: str,
        name: str,
        description: str | None,
        identity: dict[str, str],
        sources: list[dict[str, Any]],
        access_types: list[str] | None,
        data_lake: DataLake,
        tags: dict[str, str],
    ):
        partition = get_partition(region_name)
        self.id = str(mock_random.uuid4())
        self.arn = f"arn:{partition}:securitylake:{region_name}:{account_id}:subscriber/{self.id}"
        self.name = name
        self.description = description
        self.identity = identity
        self.sources = sources
        self.access_types = access_types or ["S3"]
        self.status = "ACTIVE"
        self.tags = tags
        self.created_at = utcnow()
        self.updated_at = self.created_at
        self.endpoint: str | None = None
        self.notification_configuration: dict[str, Any] | None = None
        self.role_arn: str | None = None
        self.s3_bucket_arn: str | None = None
        self.resource_share_arn: str | None = None
        self.resource_share_name: str | None = None
        if "S3" in self.access_types:
            self.role_arn = (
                f"arn:{partition}:iam::{account_id}:role/AmazonSecurityLake-{self.id}"
            )
            self.s3_bucket_arn = data_lake.s3_bucket_arn
        if "LAKEFORMATION" in self.access_types:
            share_id = str(mock_random.uuid4())
            self.resource_share_arn = f"arn:{partition}:ram:{region_name}:{account_id}:resource-share/{share_id}"
            self.resource_share_name = f"LakeFormation-V3-{share_id}"

    def to_dict(self) -> dict[str, Any]:
        dct = {
            "accessTypes": self.access_types,
            "createdAt": self.created_at,
            "resourceShareArn": self.resource_share_arn,
            "resourceShareName": self.resource_share_name,
            "roleArn": self.role_arn,
            "s3BucketArn": self.s3_bucket_arn,
            "sources": self.sources,
            "subscriberArn": self.arn,
            "subscriberDescription": self.description,
            "subscriberEndpoint": self.endpoint,
            "subscriberId": self.id,
            "subscriberIdentity": self.identity,
            "subscriberName": self.name,
            "subscriberStatus": self.status,
            "updatedAt": self.updated_at,
        }
        return {k: v for k, v in dct.items() if v is not None}


class SecurityLakeBackend(BaseBackend, TaggableResourcesMixin):
    """Implementation of SecurityLake APIs.

    A data lake is a regional resource, but most data lake operations accept a
    list of regions and can be called from any region. Every data lake is
    stored in the backend of its own region.

    Creating a data lake also creates the ``aws-security-data-lake-<region>-<id>``
    bucket in S3, with the default bucket policy, encryption and public access
    block that Security Lake applies. As in AWS, deleting the data lake does not
    delete the bucket.
    """

    SERVICE_NAMESPACE = "securitylake"

    def __init__(self, region_name: str, account_id: str):
        super().__init__(region_name, account_id)
        self.data_lake: DataLake | None = None
        # {account_id: {(source_name, source_version)}}
        self.aws_log_sources: dict[str, set[tuple[str, str]]] = {}
        # {(source_name, source_version): custom log source}
        self.custom_log_sources: dict[tuple[str, str], dict[str, Any]] = {}
        self.subscribers: dict[str, Subscriber] = {}
        self.exception_subscription: dict[str, Any] | None = None
        # Organization-wide settings, only used on the backend returned by _global
        self.auto_enable_new_account: dict[str, list[dict[str, str]]] = {}
        self.delegated_administrator: str | None = None

    @property
    def _regional_backends(self) -> Any:
        return securitylake_backends[self.account_id]

    def _backend(self, region_name: str) -> SecurityLakeBackend:
        if region_name not in self._regional_backends.regions:
            raise BadRequestException(
                f"The request failed because Security Lake is not available in region {region_name}."
            )
        return self._regional_backends[region_name]

    @property
    def _global(self) -> SecurityLakeBackend:
        # Organization-wide settings are the same regardless of the region used
        if self.partition == "aws":
            return self._regional_backends["us-east-1"]
        return self

    def _backends_with_data_lake(
        self, regions: list[str] | None = None
    ) -> list[SecurityLakeBackend]:
        if regions:
            backends = [self._backend(region) for region in regions]
        else:
            # Only look at regions that are in use, to avoid creating a backend
            # for every region
            backends = [
                self._regional_backends[region]
                for region in sorted(self._regional_backends.keys())
            ]
        return [backend for backend in backends if backend.data_lake]

    def _get_data_lake(self) -> DataLake:
        if not self.data_lake:
            raise ResourceNotFoundException(
                f"The request failed because Security Lake isn't enabled in region {self.region_name}.",
                resource_type="DataLake",
                resource_name=self.region_name,
            )
        return self.data_lake

    # Data lakes

    def create_data_lake(
        self,
        configurations: list[dict[str, Any]],
        meta_store_manager_role_arn: str,
        tags: dict[str, str],
    ) -> list[DataLake]:
        """
        A region where Security Lake is already enabled is updated with the
        configuration that is provided.
        """
        backends = [self._backend(config["region"]) for config in configurations]
        data_lakes = []
        for backend, config in zip(backends, configurations, strict=True):
            if backend.data_lake:
                backend._update_data_lake(config, meta_store_manager_role_arn)
            else:
                backend.data_lake = DataLake(
                    account_id=self.account_id,
                    region_name=backend.region_name,
                    meta_store_manager_role_arn=meta_store_manager_role_arn,
                    encryption_configuration=config.get("encryptionConfiguration"),
                    lifecycle_configuration=config.get("lifecycleConfiguration"),
                    replication_configuration=config.get("replicationConfiguration"),
                    tags=dict(tags),
                )
                backend._create_bucket(backend.data_lake)
            data_lakes.append(backend.data_lake)
        return data_lakes

    def _create_bucket(self, data_lake: DataLake) -> None:
        from moto.s3.models import s3_backends

        s3_backend = s3_backends[self.account_id][self.partition]
        name = data_lake.bucket_name
        s3_backend.create_bucket(name, self.region_name)
        s3_backend.put_bucket_policy(name, data_lake.default_bucket_policy().encode())
        s3_backend.put_bucket_encryption(name, data_lake.bucket_encryption())
        s3_backend.put_public_access_block(
            name,
            {
                "BlockPublicAcls": True,
                "IgnorePublicAcls": True,
                "BlockPublicPolicy": True,
                "RestrictPublicBuckets": True,
            },
        )

    def list_data_lakes(self, regions: list[str] | None) -> list[DataLake]:
        return [
            backend.data_lake  # type: ignore[misc]
            for backend in self._backends_with_data_lake(regions)
        ]

    def update_data_lake(
        self,
        configurations: list[dict[str, Any]],
        meta_store_manager_role_arn: str | None,
    ) -> list[DataLake]:
        backends = [self._backend(config["region"]) for config in configurations]
        for backend in backends:
            backend._get_data_lake()
        return [
            backend._update_data_lake(config, meta_store_manager_role_arn)
            for backend, config in zip(backends, configurations, strict=True)
        ]

    def _update_data_lake(
        self, config: dict[str, Any], meta_store_manager_role_arn: str | None
    ) -> DataLake:
        from moto.s3.models import s3_backends

        data_lake = self._get_data_lake()
        if meta_store_manager_role_arn:
            data_lake.meta_store_manager_role_arn = meta_store_manager_role_arn
        if config.get("encryptionConfiguration"):
            data_lake.encryption_configuration = config["encryptionConfiguration"]
            s3_backend = s3_backends[self.account_id][self.partition]
            if data_lake.bucket_name in s3_backend.buckets:
                s3_backend.put_bucket_encryption(
                    data_lake.bucket_name, data_lake.bucket_encryption()
                )
        if config.get("lifecycleConfiguration"):
            data_lake.lifecycle_configuration = config["lifecycleConfiguration"]
        if config.get("replicationConfiguration"):
            data_lake.replication_configuration = config["replicationConfiguration"]
        data_lake.update_status = {
            "requestId": str(mock_random.uuid4()),
            "status": "COMPLETED",
        }
        return data_lake

    def delete_data_lake(self, regions: list[str]) -> None:
        backends = [self._backend(region) for region in regions]
        for backend in backends:
            backend._get_data_lake()
        for backend in backends:
            backend.data_lake = None
            backend.aws_log_sources = {}
            backend.custom_log_sources = {}

    # Log sources

    def create_aws_log_source(self, sources: list[dict[str, Any]]) -> list[str]:
        backends = [
            self._backend(region) for source in sources for region in source["regions"]
        ]
        for backend in backends:
            backend._get_data_lake()
        for source in sources:
            key = (
                source["sourceName"],
                source.get("sourceVersion") or DEFAULT_AWS_SOURCE_VERSION,
            )
            for region in source["regions"]:
                backend = self._backend(region)
                for account in source.get("accounts") or [self.account_id]:
                    backend.aws_log_sources.setdefault(account, set()).add(key)
        return []

    def delete_aws_log_source(self, sources: list[dict[str, Any]]) -> list[str]:
        for source in sources:
            version = source.get("sourceVersion")
            for region in source["regions"]:
                backend = self._backend(region)
                for account in source.get("accounts") or [self.account_id]:
                    remaining = {
                        (name, ver)
                        for name, ver in backend.aws_log_sources.get(account, set())
                        if name != source["sourceName"] or (version and ver != version)
                    }
                    if remaining:
                        backend.aws_log_sources[account] = remaining
                    else:
                        backend.aws_log_sources.pop(account, None)
        return []

    def create_custom_log_source(
        self,
        source_name: str,
        source_version: str | None,
        event_classes: list[str] | None,
        configuration: dict[str, Any],
    ) -> dict[str, Any]:
        data_lake = self._get_data_lake()
        source_version = source_version or DEFAULT_CUSTOM_SOURCE_VERSION
        key = (source_name, source_version)
        if key in self.custom_log_sources:
            raise ConflictException(
                f"The request failed because custom log source {source_name} already exists.",
                resource_type="CustomLogSource",
                resource_name=source_name,
            )
        glue_arn = f"arn:{self.partition}:glue:{self.region_name}:{self.account_id}"
        database = f"amazon_security_lake_glue_db_{self.region_name.replace('-', '_')}"
        table = f"amazon_security_lake_table_{self.region_name.replace('-', '_')}_ext_{source_name.lower().replace('-', '_')}"
        source = {
            "sourceName": source_name,
            "sourceVersion": source_version,
            "attributes": {
                "crawlerArn": f"{glue_arn}:crawler/{source_name}",
                "databaseArn": f"{glue_arn}:database/{database}",
                "tableArn": f"{glue_arn}:table/{database}/{table}",
            },
            "provider": {
                "location": f"s3://{data_lake.bucket_name}/ext/{source_name}/",
                "roleArn": f"arn:{self.partition}:iam::{self.account_id}:role/AmazonSecurityLake-Provider-{source_name}-{self.region_name}",
            },
        }
        self.custom_log_sources[key] = {
            "source": source,
            "event_classes": event_classes or [],
            "configuration": configuration,
        }
        return source

    def delete_custom_log_source(
        self, source_name: str, source_version: str | None
    ) -> None:
        keys = [
            key
            for key in self.custom_log_sources
            if key[0] == source_name and source_version in (None, key[1])
        ]
        if not keys:
            raise ResourceNotFoundException(
                f"The request failed because custom log source {source_name} doesn't exist.",
                resource_type="CustomLogSource",
                resource_name=source_name,
            )
        for key in keys:
            del self.custom_log_sources[key]

    def _log_sources_by_account(self) -> dict[str, list[dict[str, Any]]]:
        by_account: dict[str, list[dict[str, Any]]] = {}
        for account, sources in sorted(self.aws_log_sources.items()):
            by_account[account] = [
                {"awsLogSource": {"sourceName": name, "sourceVersion": version}}
                for name, version in sorted(sources)
            ]
        for custom in self.custom_log_sources.values():
            by_account.setdefault(self.account_id, []).append(
                {"customLogSource": custom["source"]}
            )
        return by_account

    def list_log_sources(
        self,
        accounts: list[str] | None,
        regions: list[str] | None,
        sources: list[dict[str, Any]] | None,
    ) -> list[dict[str, Any]]:
        wanted = []
        for source in sources or []:
            details = source.get("awsLogSource") or source.get("customLogSource") or {}
            wanted.append((details.get("sourceName"), details.get("sourceVersion")))

        def matches(source: dict[str, Any]) -> bool:
            details = source.get("awsLogSource") or source["customLogSource"]
            return not wanted or any(
                name == details["sourceName"]
                and version in (None, details["sourceVersion"])
                for name, version in wanted
            )

        result = []
        for backend in self._backends_with_data_lake(regions):
            for account, log_sources in backend._log_sources_by_account().items():
                if accounts and account not in accounts:
                    continue
                log_sources = [source for source in log_sources if matches(source)]
                if log_sources:
                    result.append(
                        {
                            "account": account,
                            "region": backend.region_name,
                            "sources": log_sources,
                        }
                    )
        return result

    def get_data_lake_sources(
        self, accounts: list[str] | None
    ) -> tuple[str | None, list[dict[str, Any]]]:
        if not self.data_lake:
            return None, []
        event_classes = {
            custom["source"]["sourceName"]: custom["event_classes"]
            for custom in self.custom_log_sources.values()
        }
        result = []
        for account, log_sources in self._log_sources_by_account().items():
            if accounts and account not in accounts:
                continue
            names = []
            for source in log_sources:
                details = source.get("awsLogSource") or source["customLogSource"]
                if details["sourceName"] not in names:
                    names.append(details["sourceName"])
            for name in names:
                data_lake_source: dict[str, Any] = {
                    "account": account,
                    "sourceName": name,
                    "sourceStatuses": [
                        {"resource": self.data_lake.arn, "status": "COLLECTING"}
                    ],
                }
                if event_classes.get(name):
                    data_lake_source["eventClasses"] = event_classes[name]
                result.append(data_lake_source)
        return self.data_lake.arn, result

    # Organization settings

    def create_data_lake_organization_configuration(
        self, auto_enable_new_account: list[dict[str, Any]] | None
    ) -> None:
        config = self._global.auto_enable_new_account
        for entry in auto_enable_new_account or []:
            self._backend(entry["region"])
            sources = config.setdefault(entry["region"], [])
            for source in entry["sources"]:
                if source not in sources:
                    sources.append(source)

    def get_data_lake_organization_configuration(self) -> list[dict[str, Any]]:
        return [
            {"region": region, "sources": sources}
            for region, sources in sorted(self._global.auto_enable_new_account.items())
        ]

    def delete_data_lake_organization_configuration(
        self, auto_enable_new_account: list[dict[str, Any]] | None
    ) -> None:
        config = self._global.auto_enable_new_account
        for entry in auto_enable_new_account or []:
            remaining = [
                source
                for source in config.get(entry["region"], [])
                if source not in entry["sources"]
            ]
            if remaining:
                config[entry["region"]] = remaining
            else:
                config.pop(entry["region"], None)

    def _organization(self) -> Any:
        from moto.organizations.models import organizations_backends

        backend = organizations_backends[self.account_id][self.partition]
        return backend if backend.org else None

    def _is_organization_admin(self, organization: Any, account_id: str) -> bool:
        return any(
            admin.account.id == account_id and SERVICE_PRINCIPAL in admin.services
            for admin in organization.admins
        )

    def register_data_lake_delegated_administrator(self, account_id: str) -> None:
        """
        If the current account is the management account of an organization, the
        account has to be a member account, and it is also registered as a
        delegated administrator in Organizations.
        """
        if self._global.delegated_administrator:
            raise ConflictException(
                "The request failed because a delegated administrator is already registered.",
                resource_type="DelegatedAdministrator",
                resource_name=self._global.delegated_administrator,
            )
        organization = self._organization()
        if organization:
            if account_id == self.account_id or not any(
                account.id == account_id for account in organization.accounts
            ):
                raise BadRequestException(
                    f"The request failed because account {account_id} is not a member account of the organization."
                )
            organization.enable_aws_service_access(ServicePrincipal=SERVICE_PRINCIPAL)
            if not self._is_organization_admin(organization, account_id):
                organization.register_delegated_administrator(
                    AccountId=account_id, ServicePrincipal=SERVICE_PRINCIPAL
                )
        self._global.delegated_administrator = account_id

    def deregister_data_lake_delegated_administrator(self) -> None:
        account_id = self._global.delegated_administrator
        if not account_id:
            return
        organization = self._organization()
        if organization and self._is_organization_admin(organization, account_id):
            organization.deregister_delegated_administrator(
                AccountId=account_id, ServicePrincipal=SERVICE_PRINCIPAL
            )
        self._global.delegated_administrator = None

    # Exceptions

    def create_data_lake_exception_subscription(
        self,
        subscription_protocol: str,
        notification_endpoint: str,
        exception_time_to_live: int | None,
    ) -> None:
        if self.exception_subscription:
            raise ConflictException(
                "The request failed because an exception subscription already exists.",
                resource_type="ExceptionSubscription",
                resource_name=self.region_name,
            )
        self.exception_subscription = {
            "subscriptionProtocol": subscription_protocol,
            "notificationEndpoint": notification_endpoint,
            "exceptionTimeToLive": exception_time_to_live,
        }

    def get_data_lake_exception_subscription(self) -> dict[str, Any]:
        if not self.exception_subscription:
            raise ResourceNotFoundException(
                "The request failed because the exception subscription doesn't exist.",
                resource_type="ExceptionSubscription",
                resource_name=self.region_name,
            )
        return self.exception_subscription

    def update_data_lake_exception_subscription(
        self,
        subscription_protocol: str,
        notification_endpoint: str,
        exception_time_to_live: int | None,
    ) -> None:
        subscription = self.get_data_lake_exception_subscription()
        subscription["subscriptionProtocol"] = subscription_protocol
        subscription["notificationEndpoint"] = notification_endpoint
        if exception_time_to_live is not None:
            subscription["exceptionTimeToLive"] = exception_time_to_live

    def delete_data_lake_exception_subscription(self) -> None:
        self.get_data_lake_exception_subscription()
        self.exception_subscription = None

    def list_data_lake_exceptions(
        self, regions: list[str] | None
    ) -> list[dict[str, Any]]:
        """
        Data lakes in Moto never run into problems, so this is always empty.
        """
        return []

    # Subscribers

    def create_subscriber(
        self,
        name: str,
        description: str | None,
        identity: dict[str, str],
        sources: list[dict[str, Any]],
        access_types: list[str] | None,
        tags: dict[str, str],
    ) -> Subscriber:
        data_lake = self._get_data_lake()
        if any(subscriber.name == name for subscriber in self.subscribers.values()):
            raise ConflictException(
                f"The request failed because subscriber {name} already exists.",
                resource_type="Subscriber",
                resource_name=name,
            )
        subscriber = Subscriber(
            account_id=self.account_id,
            region_name=self.region_name,
            name=name,
            description=description,
            identity=identity,
            sources=sources,
            access_types=access_types,
            data_lake=data_lake,
            tags=tags,
        )
        self.subscribers[subscriber.id] = subscriber
        return subscriber

    def get_subscriber(self, subscriber_id: str) -> Subscriber:
        if subscriber_id not in self.subscribers:
            raise ResourceNotFoundException(
                f"The request failed because subscriber {subscriber_id} doesn't exist.",
                resource_type="Subscriber",
                resource_name=subscriber_id,
            )
        return self.subscribers[subscriber_id]

    def list_subscribers(self) -> list[Subscriber]:
        return list(self.subscribers.values())

    def update_subscriber(
        self,
        subscriber_id: str,
        name: str | None,
        description: str | None,
        identity: dict[str, str] | None,
        sources: list[dict[str, Any]] | None,
    ) -> Subscriber:
        subscriber = self.get_subscriber(subscriber_id)
        if name is not None:
            subscriber.name = name
        if description is not None:
            subscriber.description = description
        if identity is not None:
            subscriber.identity = identity
        if sources is not None:
            subscriber.sources = sources
        subscriber.updated_at = utcnow()
        return subscriber

    def delete_subscriber(self, subscriber_id: str) -> None:
        self.get_subscriber(subscriber_id)
        del self.subscribers[subscriber_id]

    def _notification_endpoint(
        self, subscriber: Subscriber, configuration: dict[str, Any]
    ) -> str:
        https = configuration.get("httpsNotificationConfiguration")
        if https:
            return https["endpoint"]
        return f"arn:{self.partition}:sqs:{self.region_name}:{self.account_id}:AmazonSecurityLake-{subscriber.id}-Main-Queue"

    def create_subscriber_notification(
        self, subscriber_id: str, configuration: dict[str, Any]
    ) -> str:
        """
        The SQS queue for an sqsNotificationConfiguration is not created.
        """
        subscriber = self.get_subscriber(subscriber_id)
        if subscriber.endpoint:
            raise ConflictException(
                f"The request failed because subscriber {subscriber_id} already has a notification.",
                resource_type="SubscriberNotification",
                resource_name=subscriber_id,
            )
        return self._set_notification(subscriber, configuration, utcnow())

    def update_subscriber_notification(
        self, subscriber_id: str, configuration: dict[str, Any]
    ) -> str:
        subscriber = self.get_subscriber(subscriber_id)
        return self._set_notification(subscriber, configuration, utcnow())

    def _set_notification(
        self, subscriber: Subscriber, configuration: dict[str, Any], now: datetime
    ) -> str:
        subscriber.notification_configuration = configuration
        subscriber.endpoint = self._notification_endpoint(subscriber, configuration)
        subscriber.updated_at = now
        return subscriber.endpoint

    def delete_subscriber_notification(self, subscriber_id: str) -> None:
        subscriber = self.get_subscriber(subscriber_id)
        if not subscriber.endpoint:
            raise ResourceNotFoundException(
                f"The request failed because subscriber {subscriber_id} doesn't have a notification.",
                resource_type="SubscriberNotification",
                resource_name=subscriber_id,
            )
        subscriber.endpoint = None
        subscriber.notification_configuration = None
        subscriber.updated_at = utcnow()

    # Tags

    def _get_tagged_resource(self, arn: str) -> DataLake | Subscriber:
        parts = arn.split(":", 5)
        if len(parts) == 6 and parts[2] == "securitylake":
            region, resource = parts[3], parts[5]
            if region in self._regional_backends.regions:
                backend = self._regional_backends[region]
                if resource == "data-lake/default" and backend.data_lake:
                    return backend.data_lake
                if resource.startswith("subscriber/"):
                    subscriber = backend.subscribers.get(resource.split("/", 1)[1])
                    if subscriber:
                        return subscriber
        raise ResourceNotFoundException(
            f"The request failed because resource {arn} doesn't exist.",
            resource_type="Resource",
            resource_name=arn,
        )

    def list_tags_for_resource(self, resource_arn: str) -> dict[str, str]:
        return self._get_tagged_resource(resource_arn).tags

    def tag_resource(self, arn: str, tags: dict[str, str]) -> None:
        self._get_tagged_resource(arn).tags.update(tags)

    def untag_resource(self, arn: str, tag_keys: list[str]) -> None:
        resource = self._get_tagged_resource(arn)
        for key in tag_keys:
            resource.tags.pop(key, None)

    def iter_tagged_resources(self) -> Iterator[TaggedResource]:
        if self.data_lake:
            yield TaggedResource(
                arn=self.data_lake.arn,
                tags=self.data_lake.tags,
                resource_type="securitylake:data-lake",
            )
        for subscriber in self.subscribers.values():
            yield TaggedResource(
                arn=subscriber.arn,
                tags=subscriber.tags,
                resource_type="securitylake:subscriber",
            )


securitylake_backends = BackendDict(SecurityLakeBackend, "securitylake")

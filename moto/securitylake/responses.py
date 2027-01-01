"""Handles incoming securitylake requests, invokes methods, returns responses."""

from moto.core.responses import (
    ActionResult,
    BaseResponse,
    EmptyResult,
    PaginatedResult,
)

from .models import SecurityLakeBackend, securitylake_backends


def _tags_to_dict(tags: list[dict[str, str]] | None) -> dict[str, str]:
    return {tag["key"]: tag["value"] for tag in tags or []}


class SecurityLakeResponse(BaseResponse):
    """Handler for SecurityLake requests and responses."""

    def __init__(self) -> None:
        super().__init__(service_name="securitylake")
        self.automated_parameter_parsing = True

    @property
    def securitylake_backend(self) -> SecurityLakeBackend:
        return securitylake_backends[self.current_account][self.region]

    def create_data_lake(self) -> ActionResult:
        data_lakes = self.securitylake_backend.create_data_lake(
            configurations=self._get_param("configurations"),
            meta_store_manager_role_arn=self._get_param("metaStoreManagerRoleArn"),
            tags=_tags_to_dict(self._get_param("tags")),
        )
        return ActionResult({"dataLakes": [dl.to_dict() for dl in data_lakes]})

    def list_data_lakes(self) -> ActionResult:
        data_lakes = self.securitylake_backend.list_data_lakes(
            regions=self._get_param("regions")
        )
        return ActionResult({"dataLakes": [dl.to_dict() for dl in data_lakes]})

    def update_data_lake(self) -> ActionResult:
        data_lakes = self.securitylake_backend.update_data_lake(
            configurations=self._get_param("configurations"),
            meta_store_manager_role_arn=self._get_param("metaStoreManagerRoleArn"),
        )
        return ActionResult({"dataLakes": [dl.to_dict() for dl in data_lakes]})

    def delete_data_lake(self) -> ActionResult:
        self.securitylake_backend.delete_data_lake(regions=self._get_param("regions"))
        return EmptyResult()

    def create_aws_log_source(self) -> ActionResult:
        failed = self.securitylake_backend.create_aws_log_source(
            sources=self._get_param("sources")
        )
        return ActionResult({"failed": failed})

    def delete_aws_log_source(self) -> ActionResult:
        failed = self.securitylake_backend.delete_aws_log_source(
            sources=self._get_param("sources")
        )
        return ActionResult({"failed": failed})

    def create_custom_log_source(self) -> ActionResult:
        source = self.securitylake_backend.create_custom_log_source(
            source_name=self._get_param("sourceName"),
            source_version=self._get_param("sourceVersion"),
            event_classes=self._get_param("eventClasses"),
            configuration=self._get_param("configuration"),
        )
        return ActionResult({"source": source})

    def delete_custom_log_source(self) -> ActionResult:
        self.securitylake_backend.delete_custom_log_source(
            source_name=self._get_param("sourceName"),
            source_version=self._get_param("sourceVersion"),
        )
        return EmptyResult()

    def list_log_sources(self) -> ActionResult:
        sources = self.securitylake_backend.list_log_sources(
            accounts=self._get_param("accounts"),
            regions=self._get_param("regions"),
            sources=self._get_param("sources"),
        )
        return PaginatedResult({"sources": sources})

    def get_data_lake_sources(self) -> ActionResult:
        arn, sources = self.securitylake_backend.get_data_lake_sources(
            accounts=self._get_param("accounts")
        )
        return PaginatedResult({"dataLakeArn": arn, "dataLakeSources": sources})

    def create_data_lake_organization_configuration(self) -> ActionResult:
        self.securitylake_backend.create_data_lake_organization_configuration(
            auto_enable_new_account=self._get_param("autoEnableNewAccount")
        )
        return EmptyResult()

    def get_data_lake_organization_configuration(self) -> ActionResult:
        config = self.securitylake_backend.get_data_lake_organization_configuration()
        return ActionResult({"autoEnableNewAccount": config})

    def delete_data_lake_organization_configuration(self) -> ActionResult:
        self.securitylake_backend.delete_data_lake_organization_configuration(
            auto_enable_new_account=self._get_param("autoEnableNewAccount")
        )
        return EmptyResult()

    def register_data_lake_delegated_administrator(self) -> ActionResult:
        self.securitylake_backend.register_data_lake_delegated_administrator(
            account_id=self._get_param("accountId")
        )
        return EmptyResult()

    def deregister_data_lake_delegated_administrator(self) -> ActionResult:
        self.securitylake_backend.deregister_data_lake_delegated_administrator()
        return EmptyResult()

    def create_data_lake_exception_subscription(self) -> ActionResult:
        self.securitylake_backend.create_data_lake_exception_subscription(
            subscription_protocol=self._get_param("subscriptionProtocol"),
            notification_endpoint=self._get_param("notificationEndpoint"),
            exception_time_to_live=self._get_param("exceptionTimeToLive"),
        )
        return EmptyResult()

    def get_data_lake_exception_subscription(self) -> ActionResult:
        subscription = self.securitylake_backend.get_data_lake_exception_subscription()
        return ActionResult(subscription)

    def update_data_lake_exception_subscription(self) -> ActionResult:
        self.securitylake_backend.update_data_lake_exception_subscription(
            subscription_protocol=self._get_param("subscriptionProtocol"),
            notification_endpoint=self._get_param("notificationEndpoint"),
            exception_time_to_live=self._get_param("exceptionTimeToLive"),
        )
        return EmptyResult()

    def delete_data_lake_exception_subscription(self) -> ActionResult:
        self.securitylake_backend.delete_data_lake_exception_subscription()
        return EmptyResult()

    def list_data_lake_exceptions(self) -> ActionResult:
        exceptions = self.securitylake_backend.list_data_lake_exceptions(
            regions=self._get_param("regions")
        )
        return PaginatedResult({"exceptions": exceptions})

    def create_subscriber(self) -> ActionResult:
        subscriber = self.securitylake_backend.create_subscriber(
            name=self._get_param("subscriberName"),
            description=self._get_param("subscriberDescription"),
            identity=self._get_param("subscriberIdentity"),
            sources=self._get_param("sources"),
            access_types=self._get_param("accessTypes"),
            tags=_tags_to_dict(self._get_param("tags")),
        )
        return ActionResult({"subscriber": subscriber.to_dict()})

    def get_subscriber(self) -> ActionResult:
        subscriber = self.securitylake_backend.get_subscriber(
            subscriber_id=self._get_param("subscriberId")
        )
        return ActionResult({"subscriber": subscriber.to_dict()})

    def list_subscribers(self) -> ActionResult:
        subscribers = self.securitylake_backend.list_subscribers()
        return PaginatedResult({"subscribers": [s.to_dict() for s in subscribers]})

    def update_subscriber(self) -> ActionResult:
        subscriber = self.securitylake_backend.update_subscriber(
            subscriber_id=self._get_param("subscriberId"),
            name=self._get_param("subscriberName"),
            description=self._get_param("subscriberDescription"),
            identity=self._get_param("subscriberIdentity"),
            sources=self._get_param("sources"),
        )
        return ActionResult({"subscriber": subscriber.to_dict()})

    def delete_subscriber(self) -> ActionResult:
        self.securitylake_backend.delete_subscriber(
            subscriber_id=self._get_param("subscriberId")
        )
        return EmptyResult()

    def create_subscriber_notification(self) -> ActionResult:
        endpoint = self.securitylake_backend.create_subscriber_notification(
            subscriber_id=self._get_param("subscriberId"),
            configuration=self._get_param("configuration"),
        )
        return ActionResult({"subscriberEndpoint": endpoint})

    def update_subscriber_notification(self) -> ActionResult:
        endpoint = self.securitylake_backend.update_subscriber_notification(
            subscriber_id=self._get_param("subscriberId"),
            configuration=self._get_param("configuration"),
        )
        return ActionResult({"subscriberEndpoint": endpoint})

    def delete_subscriber_notification(self) -> ActionResult:
        self.securitylake_backend.delete_subscriber_notification(
            subscriber_id=self._get_param("subscriberId")
        )
        return EmptyResult()

    def list_tags_for_resource(self) -> ActionResult:
        tags = self.securitylake_backend.list_tags_for_resource(
            resource_arn=self._get_param("resourceArn")
        )
        return ActionResult(
            {"tags": [{"key": key, "value": value} for key, value in tags.items()]}
        )

    def tag_resource(self) -> ActionResult:
        self.securitylake_backend.tag_resource(
            self._get_param("resourceArn"), _tags_to_dict(self._get_param("tags"))
        )
        return EmptyResult()

    def untag_resource(self) -> ActionResult:
        self.securitylake_backend.untag_resource(
            self._get_param("resourceArn"), self._get_param("tagKeys", [])
        )
        return EmptyResult()

from moto.core.responses import ActionResult, BaseResponse, EmptyResult
from moto.events.exceptions import ValidationException
from moto.events.models import EventsBackend, events_backends


class EventsHandler(BaseResponse):
    def __init__(self) -> None:
        super().__init__(service_name="events")
        self.automated_parameter_parsing = True

    @property
    def events_backend(self) -> EventsBackend:
        return events_backends[self.current_account][self.region]

    def put_rule(self) -> ActionResult:
        name = self._get_param("Name")
        event_pattern = self._get_param("EventPattern")
        scheduled_expression = self._get_param("ScheduleExpression")
        state = self._get_param("State")
        desc = self._get_param("Description")
        role_arn = self._get_param("RoleArn")
        event_bus_arn = self._get_param("EventBusName")
        tags = self._get_param("Tags")

        rule = self.events_backend.put_rule(
            name,
            scheduled_expression=scheduled_expression,
            event_pattern=event_pattern,
            state=state,
            description=desc,
            role_arn=role_arn,
            event_bus_arn=event_bus_arn,
            tags=tags,
        )
        result = {"RuleArn": rule.arn}
        return ActionResult(result)

    def delete_rule(self) -> ActionResult:
        name = self._get_param("Name")
        event_bus_arn = self._get_param("EventBusName")

        if not name:
            raise ValidationException("Parameter Name is required.")
        self.events_backend.delete_rule(name, event_bus_arn)

        return EmptyResult()

    def describe_rule(self) -> ActionResult:
        name = self._get_param("Name")
        event_bus_arn = self._get_param("EventBusName")

        if not name:
            raise ValidationException("Parameter Name is required.")

        rule = self.events_backend.describe_rule(name, event_bus_arn)

        result = rule.describe()
        return ActionResult(result)

    def disable_rule(self) -> ActionResult:
        name = self._get_param("Name")
        event_bus_arn = self._get_param("EventBusName")

        if not name:
            raise ValidationException("Parameter Name is required.")

        self.events_backend.disable_rule(name, event_bus_arn)

        return EmptyResult()

    def enable_rule(self) -> ActionResult:
        name = self._get_param("Name")
        event_bus_arn = self._get_param("EventBusName")

        if not name:
            raise ValidationException("Parameter Name is required.")

        self.events_backend.enable_rule(name, event_bus_arn)

        return EmptyResult()

    def generate_presigned_url(self) -> None:
        pass

    def list_rule_names_by_target(self) -> ActionResult:
        target_arn = self._get_param("TargetArn")
        event_bus_arn = self._get_param("EventBusName")
        next_token = self._get_param("NextToken")
        limit = self._get_param("Limit")

        if not target_arn:
            raise ValidationException("Parameter TargetArn is required.")

        rules, token = self.events_backend.list_rule_names_by_target(
            target_arn=target_arn,
            event_bus_arn=event_bus_arn,
            next_token=next_token,
            limit=limit,
        )

        res = {"RuleNames": [rule.name for rule in rules], "NextToken": token}

        return ActionResult(res)

    def list_rules(self) -> ActionResult:
        prefix = self._get_param("NamePrefix")
        event_bus_arn = self._get_param("EventBusName")
        next_token = self._get_param("NextToken")
        limit = self._get_param("Limit")

        rules, token = self.events_backend.list_rules(
            prefix=prefix,
            event_bus_arn=event_bus_arn,
            next_token=next_token,
            limit=limit,
        )
        rules_obj = {
            "Rules": [rule.describe() for rule in rules],
            "NextToken": token,
        }

        return ActionResult(rules_obj)

    def list_targets_by_rule(self) -> ActionResult:
        rule_name = self._get_param("Rule")
        event_bus_arn = self._get_param("EventBusName")
        next_token = self._get_param("NextToken")
        limit = self._get_param("Limit")

        if not rule_name:
            raise ValidationException("Parameter Rule is required.")

        target_page, token = self.events_backend.list_targets_by_rule(
            rule_name, event_bus_arn, next_token=next_token, limit=limit
        )
        return ActionResult({"Targets": target_page, "NextToken": token})

    def put_events(self) -> ActionResult:
        events = self._get_param("Entries")

        entries = self.events_backend.put_events(events)

        failed_count = len([e for e in entries if "ErrorCode" in e])
        response = {
            "FailedEntryCount": failed_count,
            "Entries": entries,
        }

        return ActionResult(response)

    def put_targets(self) -> ActionResult:
        rule_name = self._get_param("Rule")
        event_bus_name = self._get_param("EventBusName")
        targets = self._get_param("Targets")

        self.events_backend.put_targets(rule_name, event_bus_name, targets)

        return ActionResult({"FailedEntryCount": 0, "FailedEntries": []})

    def remove_targets(self) -> ActionResult:
        rule_name = self._get_param("Rule")
        event_bus_name = self._get_param("EventBusName")
        ids = self._get_param("Ids")

        self.events_backend.remove_targets(rule_name, event_bus_name, ids)

        return ActionResult({"FailedEntryCount": 0, "FailedEntries": []})

    def test_event_pattern(self) -> None:
        pass

    def put_permission(self) -> ActionResult:
        event_bus_name = self._get_param("EventBusName")
        action = self._get_param("Action")
        principal = self._get_param("Principal")
        statement_id = self._get_param("StatementId")
        policy = self._get_param("Policy")
        condition = self._get_param("Condition")

        self.events_backend.put_permission(
            event_bus_name, action, principal, statement_id, condition, policy
        )

        return EmptyResult()

    def remove_permission(self) -> ActionResult:
        event_bus_name = self._get_param("EventBusName")
        statement_id = self._get_param("StatementId")
        remove_all_permissions = self._get_param("RemoveAllPermissions")

        self.events_backend.remove_permission(
            event_bus_name, statement_id, remove_all_permissions
        )

        return EmptyResult()

    def describe_event_bus(self) -> ActionResult:
        name = self._get_param("Name")

        event_bus = self.events_backend.describe_event_bus(name)
        response = {
            "Arn": event_bus.arn,
            "CreationTime": event_bus.creation_time,
            "Name": event_bus.name,
            "LastModifiedTime": event_bus.last_modified_time,
        }

        if event_bus.dead_letter_config:
            response["DeadLetterConfig"] = event_bus.dead_letter_config

        if event_bus.description:
            response["Description"] = event_bus.description

        if event_bus.kms_key_identifier:
            response["KmsKeyIdentifier"] = event_bus.kms_key_identifier

        if event_bus.policy:
            response["Policy"] = event_bus.policy

        return ActionResult(response)

    def create_event_bus(self) -> ActionResult:
        name = self._get_param("Name")
        event_source_name = self._get_param("EventSourceName")
        description = self._get_param("Description")
        kms_key_identifier = self._get_param("KmsKeyIdentifier")
        dead_letter_config = self._get_param("DeadLetterConfig")
        tags = self._get_param("Tags")

        event_bus = self.events_backend.create_event_bus(
            name=name,
            event_source_name=event_source_name,
            description=description,
            kms_key_identifier=kms_key_identifier,
            dead_letter_config=dead_letter_config,
            tags=tags,
        )
        return ActionResult({"EventBusArn": event_bus.arn})

    def list_event_buses(self) -> ActionResult:
        name_prefix = self._get_param("NamePrefix")
        next_token = self._get_param("NextToken")
        limit = self._get_param("Limit")

        event_buses, token = self.events_backend.list_event_buses(
            name_prefix, next_token=next_token, limit=limit
        )

        response = []
        for event_bus in event_buses:
            event_bus_response = {"Name": event_bus.name, "Arn": event_bus.arn}

            if event_bus.policy:
                event_bus_response["Policy"] = event_bus.policy

            response.append(event_bus_response)

        return ActionResult({"EventBuses": response, "NextToken": token})

    def delete_event_bus(self) -> ActionResult:
        name = self._get_param("Name")

        self.events_backend.delete_event_bus(name)

        return EmptyResult()

    def list_tags_for_resource(self) -> ActionResult:
        arn = self._get_param("ResourceARN")

        result = self.events_backend.list_tags_for_resource(arn)

        return ActionResult(result)

    def tag_resource(self) -> ActionResult:
        arn = self._get_param("ResourceARN")
        tags = self._get_param("Tags") or []
        tags = {tag["Key"]: tag.get("Value") for tag in tags}

        self.events_backend.tag_resource(arn, tags)

        return EmptyResult()

    def untag_resource(self) -> ActionResult:
        arn = self._get_param("ResourceARN")
        tag_keys = self._get_param("TagKeys") or []

        self.events_backend.untag_resource(arn, tag_keys)

        return EmptyResult()

    def create_archive(self) -> ActionResult:
        name = self._get_param("ArchiveName")
        source_arn = self._get_param("EventSourceArn")
        description = self._get_param("Description")
        event_pattern = self._get_param("EventPattern")
        retention = self._get_param("RetentionDays")

        archive = self.events_backend.create_archive(
            name, source_arn, description, event_pattern, retention
        )

        return ActionResult(
            {
                "ArchiveArn": archive.arn,
                "CreationTime": archive.creation_time,
                "State": archive.state,
            }
        )

    def describe_archive(self) -> ActionResult:
        name = self._get_param("ArchiveName")

        result = self.events_backend.describe_archive(name)

        return ActionResult(result)

    def list_archives(self) -> ActionResult:
        name_prefix = self._get_param("NamePrefix")
        source_arn = self._get_param("EventSourceArn")
        state = self._get_param("State")

        result = self.events_backend.list_archives(name_prefix, source_arn, state)

        return ActionResult({"Archives": result})

    def update_archive(self) -> ActionResult:
        name = self._get_param("ArchiveName")
        description = self._get_param("Description")
        event_pattern = self._get_param("EventPattern")
        retention = self._get_param("RetentionDays")

        result = self.events_backend.update_archive(
            name, description, event_pattern, retention
        )

        return ActionResult(result)

    def delete_archive(self) -> ActionResult:
        name = self._get_param("ArchiveName")

        self.events_backend.delete_archive(name)

        return EmptyResult()

    def start_replay(self) -> ActionResult:
        name = self._get_param("ReplayName")
        description = self._get_param("Description")
        source_arn = self._get_param("EventSourceArn")
        start_time = self._get_param("EventStartTime")
        end_time = self._get_param("EventEndTime")
        destination = self._get_param("Destination")

        result = self.events_backend.start_replay(
            name, description, source_arn, start_time, end_time, destination
        )

        return ActionResult(result)

    def describe_replay(self) -> ActionResult:
        name = self._get_param("ReplayName")

        result = self.events_backend.describe_replay(name)

        return ActionResult(result)

    def list_replays(self) -> ActionResult:
        name_prefix = self._get_param("NamePrefix")
        source_arn = self._get_param("EventSourceArn")
        state = self._get_param("State")

        result = self.events_backend.list_replays(name_prefix, source_arn, state)

        return ActionResult({"Replays": result})

    def cancel_replay(self) -> ActionResult:
        name = self._get_param("ReplayName")

        result = self.events_backend.cancel_replay(name)

        return ActionResult(result)

    def create_connection(self) -> ActionResult:
        name = self._get_param("Name")
        description = self._get_param("Description")
        authorization_type = self._get_param("AuthorizationType")
        auth_parameters = self._get_param("AuthParameters")

        result = self.events_backend.create_connection(
            name, description, authorization_type, auth_parameters
        )

        return ActionResult(
            {
                "ConnectionArn": result.arn,
                "ConnectionState": "AUTHORIZED",
                "CreationTime": result.creation_time,
                "LastModifiedTime": result.creation_time,
            }
        )

    def list_connections(self) -> ActionResult:
        connections = self.events_backend.list_connections()
        result = []
        for connection in connections:
            result.append(
                {
                    "ConnectionArn": connection.arn,
                    "ConnectionState": "AUTHORIZED",
                    "CreationTime": connection.creation_time,
                    "Name": connection.name,
                    "LastModifiedTime": connection.creation_time,
                    "AuthorizationType": connection.authorization_type,
                }
            )

        return ActionResult({"Connections": result})

    def describe_connection(self) -> ActionResult:
        name = self._get_param("Name")
        result = self.events_backend.describe_connection(name)
        return ActionResult(result)

    def update_connection(self) -> ActionResult:
        updates = {
            "name": self._get_param("Name"),
            "description": self._get_param("Description"),
            "authorization_type": self._get_param("AuthorizationType"),
            "auth_parameters": self._get_param("AuthParameters"),
        }
        result = self.events_backend.update_connection(**updates)
        return ActionResult(result)

    def delete_connection(self) -> ActionResult:
        name = self._get_param("Name")
        result = self.events_backend.delete_connection(name)
        return ActionResult(result)

    def create_api_destination(self) -> ActionResult:
        name = self._get_param("Name")
        description = self._get_param("Description")
        connection_arn = self._get_param("ConnectionArn")
        invocation_endpoint = self._get_param("InvocationEndpoint")
        invocation_rate_limit_per_second = self._get_param(
            "InvocationRateLimitPerSecond"
        )
        http_method = self._get_param("HttpMethod")

        result = self.events_backend.create_api_destination(
            name,
            description,
            connection_arn,
            invocation_endpoint,
            invocation_rate_limit_per_second,
            http_method,
        )
        return ActionResult(result)

    def list_api_destinations(self) -> ActionResult:
        destinations = self.events_backend.list_api_destinations()
        result = []
        for destination in destinations:
            result.append(
                {
                    "ApiDestinationArn": destination.arn,
                    "Name": destination.name,
                    "ApiDestinationState": destination.state,
                    "ConnectionArn": destination.connection_arn,
                    "InvocationEndpoint": destination.invocation_endpoint,
                    "HttpMethod": destination.http_method,
                    "CreationTime": destination.creation_time,
                    "LastModifiedTime": destination.creation_time,
                }
            )

        return ActionResult({"ApiDestinations": result})

    def describe_api_destination(self) -> ActionResult:
        name = self._get_param("Name")
        result = self.events_backend.describe_api_destination(name)
        return ActionResult(result)

    def update_api_destination(self) -> ActionResult:
        updates = {
            "connection_arn": self._get_param("ConnectionArn"),
            "description": self._get_param("Description"),
            "http_method": self._get_param("HttpMethod"),
            "invocation_endpoint": self._get_param("InvocationEndpoint"),
            "invocation_rate_limit_per_second": self._get_param(
                "InvocationRateLimitPerSecond"
            ),
            "name": self._get_param("Name"),
        }

        result = self.events_backend.update_api_destination(**updates)
        return ActionResult(result)

    def delete_api_destination(self) -> ActionResult:
        name = self._get_param("Name")
        self.events_backend.delete_api_destination(name)
        return EmptyResult()

    def create_partner_event_source(self) -> ActionResult:
        name = self._get_param("Name")
        account_id = self._get_param("Account")
        partner_event_source = self.events_backend.create_partner_event_source(
            name=name,
            account_id=account_id,
        )
        return ActionResult({"EventSourceArn": partner_event_source.arn})

    def describe_event_source(self) -> ActionResult:
        name = self._get_param("Name")
        event_source = self.events_backend.describe_event_source(name)
        return ActionResult(event_source.to_dict())

    def describe_partner_event_source(self) -> ActionResult:
        name = self._get_param("Name")
        event_source = self.events_backend.describe_partner_event_source(name)
        return ActionResult({"Arn": event_source.arn, "Name": event_source.name})

    def delete_partner_event_source(self) -> ActionResult:
        name = self._get_param("Name")
        account_id = self._get_param("Account")
        self.events_backend.delete_partner_event_source(name, account_id)
        return EmptyResult()

    def put_partner_events(self) -> ActionResult:
        entries = self._get_param("Entries")
        self.events_backend.put_partner_events(entries)
        return ActionResult({"Entries": [], "FailedEntryCount": 0})

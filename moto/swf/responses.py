from datetime import datetime
from typing import Any

from moto.core.responses import ActionResult, BaseResponse, EmptyResult

from .exceptions import SWFSerializationException, SWFValidationException
from .models import GenericType, SWFBackend, swf_backends


class SWFResponse(BaseResponse):
    def __init__(self) -> None:
        super().__init__(service_name="swf")
        self.automated_parameter_parsing = True

    @property
    def swf_backend(self) -> SWFBackend:
        return swf_backends[self.current_account][self.region]

    def _check_int(self, parameter: Any) -> None:
        if not isinstance(parameter, int):
            raise SWFSerializationException(parameter)

    def _check_timestamp(self, parameter: Any) -> None:
        if not isinstance(parameter, (datetime, float, int)):
            raise SWFSerializationException(parameter)

    def _check_none_or_string(self, parameter: Any) -> None:
        if parameter is not None:
            self._check_string(parameter)

    def _check_string(self, parameter: Any) -> None:
        if not isinstance(parameter, str):
            raise SWFSerializationException(parameter)

    def _get_workflow_execution_params(self) -> tuple[str, str, str]:
        execution = self._get_param("execution")
        if execution is None:
            required = {"execution": None}
        else:
            assert isinstance(execution, dict)
            required = {
                "execution.runId": execution.get("runId"),
                "execution.workflowId": execution.get("workflowId"),
            }
        required["domain"] = self._get_param("domain")

        errors = []
        for name, value in required.items():
            if value is None:
                errors.append(
                    f"Value null at '{name}' failed to satisfy constraint: Member must not be null"
                )
            else:
                self._check_string(value)
        if errors:
            label = "error" if len(errors) == 1 else "errors"
            raise SWFValidationException(
                f"{len(errors)} validation {label} detected: " + "; ".join(errors)
            )
        return (
            self._get_param("domain"),
            execution["runId"],  # type: ignore[index]
            execution["workflowId"],  # type: ignore[index]
        )

    def _check_none_or_list_of_strings(self, parameter: Any) -> None:
        if parameter is not None:
            self._check_list_of_strings(parameter)

    def _check_list_of_strings(self, parameter: Any) -> None:
        if not isinstance(parameter, list):
            raise SWFSerializationException(parameter)
        for i in parameter:
            if not isinstance(i, str):
                raise SWFSerializationException(parameter)

    def _check_exclusivity(self, **kwargs: Any) -> None:
        if list(kwargs.values()).count(None) >= len(kwargs) - 1:
            return
        keys = kwargs.keys()
        if len(keys) == 2:
            message = f"Cannot specify both a {keys[0]} and a {keys[1]}"  # type: ignore
        else:
            message = f"Cannot specify more than one exclusive filters in the same query: {keys}"
        raise SWFValidationException(message)

    def _list_types(self, kind: str) -> ActionResult:
        domain_name = self._get_param("domain")
        status = self._get_param("registrationStatus")
        reverse_order = self._get_param("reverseOrder", None)
        self._check_string(domain_name)
        self._check_string(status)
        types: list[GenericType] = self.swf_backend.list_types(
            kind, domain_name, status, reverse_order=reverse_order
        )
        return ActionResult({"typeInfos": [_type.to_medium_dict() for _type in types]})

    def _describe_type(self, kind: str) -> ActionResult:
        domain = self._get_param("domain")
        _type_args = self._get_param(f"{kind}Type")
        name = _type_args["name"]
        version = _type_args["version"]
        self._check_string(domain)
        self._check_string(name)
        self._check_string(version)
        _type = self.swf_backend.describe_type(kind, domain, name, version)

        return ActionResult(_type.to_full_dict())

    def _deprecate_type(self, kind: str) -> ActionResult:
        domain = self._get_param("domain")
        _type_args = self._get_param(f"{kind}Type")
        name = _type_args["name"]
        version = _type_args["version"]
        self._check_string(domain)
        self._check_string(name)
        self._check_string(version)
        self.swf_backend.deprecate_type(kind, domain, name, version)
        return EmptyResult()

    def _undeprecate_type(self, kind: str) -> ActionResult:
        domain = self._get_param("domain")
        _type_args = self._get_param(f"{kind}Type")
        name = _type_args["name"]
        version = _type_args["version"]
        self._check_string(domain)
        self._check_string(name)
        self._check_string(version)
        self.swf_backend.undeprecate_type(kind, domain, name, version)
        return EmptyResult()

    # TODO: implement pagination
    def list_domains(self) -> ActionResult:
        status = self._get_param("registrationStatus")
        self._check_string(status)
        reverse_order = self._get_param("reverseOrder", None)
        domains = self.swf_backend.list_domains(status, reverse_order=reverse_order)
        return ActionResult(
            {"domainInfos": [domain.to_short_dict() for domain in domains]}
        )

    def list_closed_workflow_executions(self) -> ActionResult:
        domain = self._get_param("domain")
        start_time_filter = self._get_param("startTimeFilter", None)
        close_time_filter = self._get_param("closeTimeFilter", None)
        execution_filter = self._get_param("executionFilter", None)
        workflow_id = execution_filter["workflowId"] if execution_filter else None
        maximum_page_size = self._get_param("maximumPageSize", 1000)
        reverse_order = self._get_param("reverseOrder", None)
        tag_filter = self._get_param("tagFilter", None)
        type_filter = self._get_param("typeFilter", None)
        close_status_filter = self._get_param("closeStatusFilter", None)

        self._check_string(domain)
        self._check_none_or_string(workflow_id)
        self._check_exclusivity(
            executionFilter=execution_filter,
            typeFilter=type_filter,
            tagFilter=tag_filter,
            closeStatusFilter=close_status_filter,
        )
        self._check_exclusivity(
            startTimeFilter=start_time_filter, closeTimeFilter=close_time_filter
        )
        if start_time_filter is None and close_time_filter is None:
            raise SWFValidationException("Must specify time filter")
        if start_time_filter:
            self._check_timestamp(start_time_filter["oldestDate"])
            if "latestDate" in start_time_filter:
                self._check_timestamp(start_time_filter["latestDate"])
        if close_time_filter:
            self._check_timestamp(close_time_filter["oldestDate"])
            if "latestDate" in close_time_filter:
                self._check_timestamp(close_time_filter["latestDate"])
        if tag_filter:
            self._check_string(tag_filter["tag"])
        if type_filter:
            self._check_string(type_filter["name"])
            self._check_string(type_filter["version"])
        if close_status_filter:
            self._check_string(close_status_filter["status"])
        self._check_int(maximum_page_size)

        workflow_executions = self.swf_backend.list_closed_workflow_executions(
            domain_name=domain,
            tag_filter=tag_filter,
            close_status_filter=close_status_filter,
            maximum_page_size=maximum_page_size,
            reverse_order=reverse_order,
        )

        return ActionResult(
            {"executionInfos": [wfe.to_list_dict() for wfe in workflow_executions]}
        )

    def list_open_workflow_executions(self) -> ActionResult:
        domain = self._get_param("domain")
        start_time_filter = self._get_param("startTimeFilter")
        execution_filter = self._get_param("executionFilter", None)
        workflow_id = execution_filter["workflowId"] if execution_filter else None
        maximum_page_size = self._get_param("maximumPageSize", 1000)
        reverse_order = self._get_param("reverseOrder", None)
        tag_filter = self._get_param("tagFilter", None)
        type_filter = self._get_param("typeFilter", None)

        self._check_string(domain)
        self._check_none_or_string(workflow_id)
        self._check_exclusivity(
            executionFilter=execution_filter,
            typeFilter=type_filter,
            tagFilter=tag_filter,
        )
        self._check_timestamp(start_time_filter["oldestDate"])
        if "latestDate" in start_time_filter:
            self._check_timestamp(start_time_filter["latestDate"])
        if tag_filter:
            self._check_string(tag_filter["tag"])
        if type_filter:
            self._check_string(type_filter["name"])
            self._check_string(type_filter["version"])
        self._check_int(maximum_page_size)

        workflow_executions = self.swf_backend.list_open_workflow_executions(
            domain_name=domain,
            maximum_page_size=maximum_page_size,
            tag_filter=tag_filter,
            reverse_order=reverse_order,
        )

        return ActionResult(
            {"executionInfos": [wfe.to_list_dict() for wfe in workflow_executions]}
        )

    def register_domain(self) -> ActionResult:
        name = self._get_param("name")
        retention = self._get_param("workflowExecutionRetentionPeriodInDays")
        description = self._get_param("description")
        raw_tags = self._get_param("tags", [])
        self._check_string(retention)
        self._check_string(name)
        self._check_none_or_string(description)
        tags = [{"Key": t["key"], "Value": t["value"]} for t in raw_tags]
        self.swf_backend.register_domain(
            name, retention, description=description, tags=tags
        )
        return EmptyResult()

    def list_tags_for_resource(self) -> ActionResult:
        resource_arn = self._get_param("resourceArn")
        tags = self.swf_backend.tagger.list_tags_for_resource(resource_arn).get(
            "Tags", []
        )
        return ActionResult(
            {"tags": [{"key": t["Key"], "value": t["Value"]} for t in tags]}
        )

    def tag_resource(self) -> ActionResult:
        resource_arn = self._get_param("resourceArn")
        raw_tags = self._get_param("tags", [])
        self.swf_backend.tagger.tag_resource(
            resource_arn,
            [{"Key": t["key"], "Value": t["value"]} for t in raw_tags],
        )
        return EmptyResult()

    def untag_resource(self) -> ActionResult:
        resource_arn = self._get_param("resourceArn")
        tag_keys = self._get_param("tagKeys", [])
        self.swf_backend.tagger.untag_resource_using_names(resource_arn, tag_keys)
        return EmptyResult()

    def deprecate_domain(self) -> ActionResult:
        name = self._get_param("name")
        self._check_string(name)
        self.swf_backend.deprecate_domain(name)
        return EmptyResult()

    def undeprecate_domain(self) -> ActionResult:
        name = self._get_param("name")
        self._check_string(name)
        self.swf_backend.undeprecate_domain(name)
        return EmptyResult()

    def describe_domain(self) -> ActionResult:
        name = self._get_param("name")
        self._check_string(name)
        domain = self.swf_backend.describe_domain(name)
        return ActionResult(domain.to_full_dict())  # type: ignore[union-attr]

    # TODO: implement pagination
    def list_activity_types(self) -> ActionResult:
        return self._list_types("activity")

    def register_activity_type(self) -> ActionResult:
        domain = self._get_param("domain")
        name = self._get_param("name")
        version = self._get_param("version")
        default_task_list = self._get_param("defaultTaskList")
        if default_task_list:
            task_list = default_task_list.get("name")
        else:
            task_list = None
        default_task_heartbeat_timeout = self._get_param("defaultTaskHeartbeatTimeout")
        default_task_schedule_to_close_timeout = self._get_param(
            "defaultTaskScheduleToCloseTimeout"
        )
        default_task_schedule_to_start_timeout = self._get_param(
            "defaultTaskScheduleToStartTimeout"
        )
        default_task_start_to_close_timeout = self._get_param(
            "defaultTaskStartToCloseTimeout"
        )
        description = self._get_param("description")

        self._check_string(domain)
        self._check_string(name)
        self._check_string(version)
        self._check_none_or_string(task_list)
        self._check_none_or_string(default_task_heartbeat_timeout)
        self._check_none_or_string(default_task_schedule_to_close_timeout)
        self._check_none_or_string(default_task_schedule_to_start_timeout)
        self._check_none_or_string(default_task_start_to_close_timeout)
        self._check_none_or_string(description)

        # TODO: add defaultTaskPriority when boto gets to support it
        self.swf_backend.register_type(
            "activity",
            domain,
            name,
            version,
            task_list=task_list,
            default_task_heartbeat_timeout=default_task_heartbeat_timeout,
            default_task_schedule_to_close_timeout=default_task_schedule_to_close_timeout,
            default_task_schedule_to_start_timeout=default_task_schedule_to_start_timeout,
            default_task_start_to_close_timeout=default_task_start_to_close_timeout,
            description=description,
        )
        return EmptyResult()

    def deprecate_activity_type(self) -> ActionResult:
        return self._deprecate_type("activity")

    def undeprecate_activity_type(self) -> ActionResult:
        return self._undeprecate_type("activity")

    def describe_activity_type(self) -> ActionResult:
        return self._describe_type("activity")

    def list_workflow_types(self) -> ActionResult:
        return self._list_types("workflow")

    def register_workflow_type(self) -> ActionResult:
        domain = self._get_param("domain")
        name = self._get_param("name")
        version = self._get_param("version")
        default_task_list = self._get_param("defaultTaskList")
        if default_task_list:
            task_list = default_task_list.get("name")
        else:
            task_list = None
        default_child_policy = self._get_param("defaultChildPolicy")
        default_task_start_to_close_timeout = self._get_param(
            "defaultTaskStartToCloseTimeout"
        )
        default_execution_start_to_close_timeout = self._get_param(
            "defaultExecutionStartToCloseTimeout"
        )
        default_task_priority = self._get_param("defaultTaskPriority")
        default_lambda_role = self._get_param("defaultLambdaRole")
        description = self._get_param("description")

        self._check_string(domain)
        self._check_string(name)
        self._check_string(version)
        self._check_none_or_string(task_list)
        self._check_none_or_string(default_child_policy)
        self._check_none_or_string(default_task_start_to_close_timeout)
        self._check_none_or_string(default_execution_start_to_close_timeout)
        self._check_none_or_string(default_task_priority)
        self._check_none_or_string(default_lambda_role)
        self._check_none_or_string(description)

        self.swf_backend.register_type(
            "workflow",
            domain,
            name,
            version,
            task_list=task_list,
            default_child_policy=default_child_policy,
            default_task_start_to_close_timeout=default_task_start_to_close_timeout,
            default_execution_start_to_close_timeout=default_execution_start_to_close_timeout,
            default_task_priority=default_task_priority,
            default_lambda_role=default_lambda_role,
            description=description,
        )
        return EmptyResult()

    def deprecate_workflow_type(self) -> ActionResult:
        return self._deprecate_type("workflow")

    def undeprecate_workflow_type(self) -> ActionResult:
        return self._undeprecate_type("workflow")

    def describe_workflow_type(self) -> ActionResult:
        return self._describe_type("workflow")

    def start_workflow_execution(self) -> ActionResult:
        domain = self._get_param("domain")
        workflow_id = self._get_param("workflowId")
        _workflow_type = self._get_param("workflowType")
        workflow_name = _workflow_type["name"]
        workflow_version = _workflow_type["version"]
        _task_list = self._get_param("taskList")
        if _task_list:
            task_list = _task_list.get("name")
        else:
            task_list = None
        child_policy = self._get_param("childPolicy")
        execution_start_to_close_timeout = self._get_param(
            "executionStartToCloseTimeout"
        )
        input_ = self._get_param("input")
        tag_list = self._get_param("tagList")
        task_start_to_close_timeout = self._get_param("taskStartToCloseTimeout")

        self._check_string(domain)
        self._check_string(workflow_id)
        self._check_string(workflow_name)
        self._check_string(workflow_version)
        self._check_none_or_string(task_list)
        self._check_none_or_string(child_policy)
        self._check_none_or_string(execution_start_to_close_timeout)
        self._check_none_or_string(input_)
        self._check_none_or_list_of_strings(tag_list)
        self._check_none_or_string(task_start_to_close_timeout)

        wfe = self.swf_backend.start_workflow_execution(
            domain,
            workflow_id,
            workflow_name,
            workflow_version,
            task_list=task_list,
            child_policy=child_policy,
            execution_start_to_close_timeout=execution_start_to_close_timeout,
            workflow_input=input_,
            tag_list=tag_list,
            task_start_to_close_timeout=task_start_to_close_timeout,
        )

        return ActionResult({"runId": wfe.run_id})

    def describe_workflow_execution(self) -> ActionResult:
        domain_name, run_id, workflow_id = self._get_workflow_execution_params()

        wfe = self.swf_backend.describe_workflow_execution(
            domain_name, run_id, workflow_id
        )
        return ActionResult(wfe.to_full_dict())  # type: ignore[union-attr]

    def get_workflow_execution_history(self) -> ActionResult:
        domain_name, run_id, workflow_id = self._get_workflow_execution_params()
        reverse_order = self._get_param("reverseOrder", None)
        wfe = self.swf_backend.describe_workflow_execution(
            domain_name, run_id, workflow_id
        )
        events = wfe.events(reverse_order=reverse_order)  # type: ignore[union-attr]
        return ActionResult({"events": [evt.to_dict() for evt in events]})

    def poll_for_decision_task(self) -> ActionResult:
        domain_name = self._get_param("domain")
        task_list = self._get_param("taskList")["name"]
        identity = self._get_param("identity")
        reverse_order = self._get_param("reverseOrder", None)

        self._check_string(domain_name)
        self._check_string(task_list)

        decision = self.swf_backend.poll_for_decision_task(
            domain_name, task_list, identity=identity
        )
        if decision:
            return ActionResult(decision.to_full_dict(reverse_order=reverse_order))
        else:
            return ActionResult({"previousStartedEventId": 0, "startedEventId": 0})

    def count_pending_decision_tasks(self) -> ActionResult:
        domain_name = self._get_param("domain")
        task_list = self._get_param("taskList")["name"]
        self._check_string(domain_name)
        self._check_string(task_list)
        count = self.swf_backend.count_pending_decision_tasks(domain_name, task_list)
        return ActionResult({"count": count, "truncated": False})

    def respond_decision_task_completed(self) -> ActionResult:
        task_token = self._get_param("taskToken")
        execution_context = self._get_param("executionContext")
        decisions = self._get_param("decisions")
        self._check_string(task_token)
        self._check_none_or_string(execution_context)
        self.swf_backend.respond_decision_task_completed(
            task_token, decisions=decisions, execution_context=execution_context
        )
        return EmptyResult()

    def poll_for_activity_task(self) -> ActionResult:
        domain_name = self._get_param("domain")
        task_list = self._get_param("taskList")["name"]
        identity = self._get_param("identity")
        self._check_string(domain_name)
        self._check_string(task_list)
        self._check_none_or_string(identity)
        activity_task = self.swf_backend.poll_for_activity_task(
            domain_name, task_list, identity=identity
        )
        if activity_task:
            return ActionResult(activity_task.to_full_dict())
        else:
            return ActionResult({"startedEventId": 0})

    def count_pending_activity_tasks(self) -> ActionResult:
        domain_name = self._get_param("domain")
        task_list = self._get_param("taskList")["name"]
        self._check_string(domain_name)
        self._check_string(task_list)
        count = self.swf_backend.count_pending_activity_tasks(domain_name, task_list)
        return ActionResult({"count": count, "truncated": False})

    def respond_activity_task_completed(self) -> ActionResult:
        task_token = self._get_param("taskToken")
        result = self._get_param("result")
        self._check_string(task_token)
        self._check_none_or_string(result)
        self.swf_backend.respond_activity_task_completed(task_token, result=result)
        return EmptyResult()

    def respond_activity_task_failed(self) -> ActionResult:
        task_token = self._get_param("taskToken")
        reason = self._get_param("reason")
        details = self._get_param("details")
        self._check_string(task_token)
        # TODO: implement length limits on reason and details (common pb with
        # client libs)
        self._check_none_or_string(reason)
        self._check_none_or_string(details)
        self.swf_backend.respond_activity_task_failed(
            task_token, reason=reason, details=details
        )
        return EmptyResult()

    def terminate_workflow_execution(self) -> ActionResult:
        domain_name = self._get_param("domain")
        workflow_id = self._get_param("workflowId")
        child_policy = self._get_param("childPolicy")
        details = self._get_param("details")
        reason = self._get_param("reason")
        run_id = self._get_param("runId")
        self._check_string(domain_name)
        self._check_string(workflow_id)
        self._check_none_or_string(child_policy)
        self._check_none_or_string(details)
        self._check_none_or_string(reason)
        self._check_none_or_string(run_id)
        self.swf_backend.terminate_workflow_execution(
            domain_name,
            workflow_id,
            child_policy=child_policy,
            details=details,
            reason=reason,
            run_id=run_id,
        )
        return EmptyResult()

    def record_activity_task_heartbeat(self) -> ActionResult:
        task_token = self._get_param("taskToken")
        details = self._get_param("details")
        self._check_string(task_token)
        self._check_none_or_string(details)
        self.swf_backend.record_activity_task_heartbeat(task_token, details=details)
        # TODO: make it dynamic when we implement activity tasks cancellation
        return ActionResult({"cancelRequested": False})

    def signal_workflow_execution(self) -> ActionResult:
        domain_name = self._get_param("domain")
        signal_name = self._get_param("signalName")
        workflow_id = self._get_param("workflowId")
        _input = self._get_param("input")
        run_id = self._get_param("runId")

        self._check_string(domain_name)
        self._check_string(signal_name)
        self._check_string(workflow_id)
        self._check_none_or_string(_input)
        self._check_none_or_string(run_id)

        self.swf_backend.signal_workflow_execution(
            domain_name, signal_name, workflow_id, _input, run_id
        )
        return EmptyResult()

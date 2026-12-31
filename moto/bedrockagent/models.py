"""AgentsforBedrockBackend class with methods for supported APIs."""

import re
from datetime import datetime
from typing import Any

from moto.bedrockagent.exceptions import (
    ConflictException,
    ResourceNotFoundException,
    ValidationException,
)
from moto.core.base_backend import BackendDict, BaseBackend
from moto.core.common_models import BaseModel
from moto.core.utils import utcnow
from moto.moto_api._internal import mock_random
from moto.utilities.paginator import paginate
from moto.utilities.tagging_service import TaggingService
from moto.utilities.utils import get_partition


class Agent(BaseModel):
    def __init__(
        self,
        agent_name: str,
        agent_resource_role_arn: str,
        region_name: str,
        account_id: str,
        client_token: str | None,
        instruction: str | None,
        foundation_model: str | None,
        description: str | None,
        idle_session_ttl_in_seconds: int | None,
        customer_encryption_key_arn: str | None,
        prompt_override_configuration: dict[str, Any] | None,
    ):
        self.action_groups: dict[str, AgentActionGroup] = {}
        self.agent_name = agent_name
        self.client_token = client_token
        self.instruction = instruction
        self.foundation_model = foundation_model
        self.description = description
        self.idle_session_ttl_in_seconds = idle_session_ttl_in_seconds
        self.agent_resource_role_arn = agent_resource_role_arn
        self.customer_encryption_key_arn = customer_encryption_key_arn
        self.prompt_override_configuration = prompt_override_configuration
        self.region_name = region_name
        self.account_id = account_id
        self.created_at = utcnow()
        self.updated_at = utcnow()
        self.prepared_at = utcnow()
        self.agent_status = "PREPARED"
        self.agent_id = self.agent_name + str(mock_random.uuid4())[:8]
        self.agent_arn = f"arn:{get_partition(self.region_name)}:bedrock:{self.region_name}:{self.account_id}:agent/{self.agent_id}"
        self.agent_version = "1.0"
        self.failure_reasons: list[str] = []
        self.recommended_actions = ["action"]

    @property
    def latest_agent_version(self) -> str:
        return self.agent_version


class AgentActionGroup(BaseModel):
    """Configuration attached to one draft. Executors and schemas are stored as data."""

    def __init__(
        self,
        agent_id: str,
        action_group_name: str,
        client_token: str | None,
        action_group_state: str | None,
        action_group_executor: dict[str, str] | None,
        api_schema: dict[str, Any] | None,
        function_schema: dict[str, Any] | None,
        parent_action_group_signature: str | None,
        parent_action_group_signature_params: dict[str, str] | None,
        description: str | None,
        previous: "AgentActionGroup | None" = None,
    ):
        self.agent_id = agent_id
        self.agent_version = "DRAFT"
        self.action_group_name = action_group_name
        self.client_token = client_token
        self.action_group_state = (
            "ENABLED" if action_group_state is None else action_group_state
        )
        self.action_group_executor = action_group_executor
        self.api_schema = api_schema
        self.function_schema = function_schema
        # The request and response use different names for the signature.
        self.parent_action_signature = parent_action_group_signature
        self.parent_action_group_signature_params = parent_action_group_signature_params
        self.description = description
        self._validate()
        self.action_group_id: str = (
            previous.action_group_id if previous else mock_random.get_random_string(10)
        )
        self.updated_at = utcnow()
        self.created_at: datetime = previous.created_at if previous else self.updated_at

    def _validate(self) -> None:
        if not re.fullmatch(r"([0-9a-zA-Z][_-]?){1,100}", self.action_group_name):
            raise ValidationException("Invalid actionGroupName")
        if self.action_group_state not in ("ENABLED", "DISABLED"):
            raise ValidationException("Invalid actionGroupState")

        if self.parent_action_signature is not None:
            if self.parent_action_signature not in (
                "AMAZON.UserInput",
                "AMAZON.CodeInterpreter",
                "ANTHROPIC.Computer",
                "ANTHROPIC.Bash",
                "ANTHROPIC.TextEditor",
            ):
                raise ValidationException("Invalid parentActionGroupSignature")
            if any(
                field is not None
                for field in (
                    self.description,
                    self.action_group_executor,
                    self.api_schema,
                    self.function_schema,
                )
            ):
                raise ValidationException(
                    "A built-in action cannot include a description, executor or schema"
                )
            return

        if self.parent_action_group_signature_params is not None:
            raise ValidationException(
                "parentActionGroupSignatureParams requires a parentActionGroupSignature"
            )
        if (self.api_schema is None) == (self.function_schema is None):
            raise ValidationException(
                "Specify exactly one of apiSchema and functionSchema"
            )
        executor = self.action_group_executor
        if (
            not executor
            or len(executor) != 1
            or not (
                executor.get("lambda")
                or executor.get("customControl") == "RETURN_CONTROL"
            )
        ):
            raise ValidationException("Specify a Lambda function or RETURN_CONTROL")
        if self.api_schema is not None:
            if len(self.api_schema) != 1 or not (
                self.api_schema.get("payload") or self.api_schema.get("s3")
            ):
                raise ValidationException("Specify an inline or S3 schema")
        if self.function_schema is not None:
            functions = self.function_schema.get("functions", [])
            if not functions:
                raise ValidationException("Specify at least one function")
            names = {function["name"] for function in functions}
            if len(names) != len(functions):
                raise ValidationException("Function names must be unique")


class KnowledgeBase(BaseModel):
    def __init__(
        self,
        name: str,
        role_arn: str,
        region_name: str,
        account_id: str,
        knowledge_base_configuration: dict[str, Any],
        storage_configuration: dict[str, Any],
        client_token: str | None,
        description: str | None,
    ):
        self.client_token = client_token
        self.name = name
        self.description = description
        self.role_arn = role_arn
        if knowledge_base_configuration["type"] != "VECTOR":
            raise ValidationException(
                "Validation error detected: "
                f"Value '{knowledge_base_configuration['type']}' at 'knowledgeBaseConfiguration' failed to satisfy constraint: "
                "Member must contain 'type' as 'VECTOR'"
            )
        self.knowledge_base_configuration = knowledge_base_configuration
        if storage_configuration["type"] not in [
            "OPENSEARCH_SERVERLESS",
            "PINECONE",
            "REDIS_ENTERPRISE_CLOUD",
            "RDS",
        ]:
            raise ValidationException(
                "Validation error detected: "
                f"Value '{storage_configuration['type']}' at 'storageConfiguration' failed to satisfy constraint: "
                "Member 'type' must be one of: OPENSEARCH_SERVERLESS | PINECONE | REDIS_ENTERPRISE_CLOUD | RDS"
            )
        self.storage_configuration = storage_configuration
        self.region_name = region_name
        self.account_id = account_id
        self.knowledge_base_id = self.name + str(mock_random.uuid4())[:8]
        self.knowledge_base_arn = f"arn:{get_partition(self.region_name)}:bedrock:{self.region_name}:{self.account_id}:knowledge-base/{self.knowledge_base_id}"
        self.created_at = utcnow()
        self.updated_at = utcnow()
        self.status = "Active"
        self.failure_reasons: list[str] = []


class AgentsforBedrockBackend(BaseBackend):
    """Implementation of AgentsforBedrock APIs."""

    PAGINATION_MODEL = {
        "list_agents": {
            "input_token": "next_token",
            "limit_key": "max_results",
            "limit_default": 100,
            "unique_attribute": "agent_id",
        },
        "list_agent_action_groups": {
            "input_token": "next_token",
            "limit_key": "max_results",
            "limit_default": 100,
            "unique_attribute": "action_group_id",
        },
        "list_knowledge_bases": {
            "input_token": "next_token",
            "limit_key": "max_results",
            "limit_default": 100,
            "unique_attribute": "knowledge_base_id",
        },
    }

    def __init__(self, region_name: str, account_id: str):
        super().__init__(region_name, account_id)
        self.agents: dict[str, Agent] = {}
        self.knowledge_bases: dict[str, KnowledgeBase] = {}
        self.tagger = TaggingService()

    def _list_arns(self) -> list[str]:
        return [agent.agent_arn for agent in self.agents.values()] + [
            knowledge_base.knowledge_base_arn
            for knowledge_base in self.knowledge_bases.values()
        ]

    def create_agent(
        self,
        agent_name: str,
        agent_resource_role_arn: str,
        client_token: str | None,
        instruction: str | None,
        foundation_model: str | None,
        description: str | None,
        idle_session_ttl_in_seconds: int | None,
        customer_encryption_key_arn: str | None,
        tags: dict[str, str] | None,
        prompt_override_configuration: dict[str, Any] | None,
    ) -> Agent:
        agent = Agent(
            agent_name,
            agent_resource_role_arn,
            self.region_name,
            self.account_id,
            client_token,
            instruction,
            foundation_model,
            description,
            idle_session_ttl_in_seconds,
            customer_encryption_key_arn,
            prompt_override_configuration,
        )
        self.agents[agent.agent_id] = agent
        if tags:
            self.tag_resource(agent.agent_arn, tags)
        return agent

    def get_agent(self, agent_id: str) -> Agent:
        if agent_id not in self.agents:
            raise ResourceNotFoundException(f"Agent {agent_id} not found")
        return self.agents[agent_id]

    @paginate(pagination_model=PAGINATION_MODEL)
    def list_agents(self) -> list[Agent]:
        return list(self.agents.values())

    def delete_agent(
        self, agent_id: str, skip_resource_in_use_check: bool | None
    ) -> tuple[str, str]:
        if agent_id in self.agents:
            if (
                skip_resource_in_use_check
                or self.agents[agent_id].agent_status == "PREPARED"
            ):
                self.agents[agent_id].agent_status = "DELETING"
                agent_status = self.agents[agent_id].agent_status
                del self.agents[agent_id]
            else:
                raise ConflictException(f"Agent {agent_id} is in use")
        else:
            raise ResourceNotFoundException(f"Agent {agent_id} not found")
        return agent_id, agent_status

    def _action_groups(
        self, agent_id: str, agent_version: str, *, writable: bool = False
    ) -> dict[str, AgentActionGroup]:
        agent = self.get_agent(agent_id)
        if agent_version != "DRAFT":
            if writable or not re.fullmatch(
                r"[0-9]{0,4}[1-9][0-9]{0,4}", agent_version
            ):
                raise ValidationException("Expected agentVersion DRAFT")
            # There is no published snapshot to read in this backend. Never
            # expose mutable draft resources through a numbered version.
            raise ResourceNotFoundException(
                f"Agent version {agent_version} for agent {agent_id} not found"
            )
        return agent.action_groups

    @staticmethod
    def _find_action_group(
        groups: dict[str, AgentActionGroup], action_group_id: str
    ) -> AgentActionGroup:
        if action_group_id not in groups:
            raise ResourceNotFoundException(f"Action group {action_group_id} not found")
        return groups[action_group_id]

    @staticmethod
    def _check_action_group_name(
        groups: dict[str, AgentActionGroup], name: str, current_id: str | None = None
    ) -> None:
        if any(
            group.action_group_name == name and group.action_group_id != current_id
            for group in groups.values()
        ):
            raise ConflictException(f"Action group {name} already exists")

    def create_agent_action_group(
        self,
        agent_id: str,
        agent_version: str,
        action_group_name: str,
        client_token: str | None,
        **configuration: Any,
    ) -> AgentActionGroup:
        """
        DRAFT action groups are stored on their agent. Moto does not load
        OpenAPI schemas from S3, invoke Lambda or execute functions.
        """
        groups = self._action_groups(agent_id, agent_version, writable=True)
        if client_token:
            for existing in groups.values():
                if existing.client_token == client_token:
                    return existing
        self._check_action_group_name(groups, action_group_name)
        group = AgentActionGroup(
            agent_id=agent_id,
            action_group_name=action_group_name,
            client_token=client_token,
            **configuration,
        )
        groups[group.action_group_id] = group
        return group

    def get_agent_action_group(
        self, agent_id: str, agent_version: str, action_group_id: str
    ) -> AgentActionGroup:
        groups = self._action_groups(agent_id, agent_version)
        return self._find_action_group(groups, action_group_id)

    @paginate(pagination_model=PAGINATION_MODEL)
    def list_agent_action_groups(
        self, agent_id: str, agent_version: str
    ) -> list[AgentActionGroup]:
        return list(self._action_groups(agent_id, agent_version).values())

    def update_agent_action_group(
        self,
        agent_id: str,
        agent_version: str,
        action_group_id: str,
        action_group_name: str,
        **configuration: Any,
    ) -> AgentActionGroup:
        groups = self._action_groups(agent_id, agent_version, writable=True)
        previous = self._find_action_group(groups, action_group_id)
        self._check_action_group_name(groups, action_group_name, action_group_id)
        # PUT replaces optional fields. Validate before replacing the stored
        # group so that a failed change leaves the original intact.
        group = AgentActionGroup(
            agent_id=agent_id,
            action_group_name=action_group_name,
            client_token=previous.client_token,
            previous=previous,
            **configuration,
        )
        groups[action_group_id] = group
        return group

    def delete_agent_action_group(
        self, agent_id: str, agent_version: str, action_group_id: str
    ) -> None:
        """
        There are no in-use references in the mock. skipResourceInUseCheck
        has no effect.
        """
        groups = self._action_groups(agent_id, agent_version, writable=True)
        self._find_action_group(groups, action_group_id)
        del groups[action_group_id]

    def create_knowledge_base(
        self,
        name: str,
        role_arn: str,
        knowledge_base_configuration: dict[str, Any],
        storage_configuration: dict[str, Any],
        client_token: str | None,
        description: str | None,
        tags: dict[str, str] | None,
    ) -> KnowledgeBase:
        knowledge_base = KnowledgeBase(
            name,
            role_arn,
            self.region_name,
            self.account_id,
            knowledge_base_configuration,
            storage_configuration,
            client_token,
            description,
        )
        self.knowledge_bases[knowledge_base.knowledge_base_id] = knowledge_base
        if tags:
            self.tag_resource(knowledge_base.knowledge_base_arn, tags)
        return knowledge_base

    @paginate(pagination_model=PAGINATION_MODEL)
    def list_knowledge_bases(self) -> list[KnowledgeBase]:
        return list(self.knowledge_bases.values())

    def delete_knowledge_base(self, knowledge_base_id: str) -> tuple[str, str]:
        if knowledge_base_id in self.knowledge_bases:
            self.knowledge_bases[knowledge_base_id].status = "DELETING"
            knowledge_base_status = self.knowledge_bases[knowledge_base_id].status
            del self.knowledge_bases[knowledge_base_id]
        else:
            raise ResourceNotFoundException(
                f"Knowledge base {knowledge_base_id} not found"
            )
        return knowledge_base_id, knowledge_base_status

    def get_knowledge_base(self, knowledge_base_id: str) -> KnowledgeBase:
        if knowledge_base_id not in self.knowledge_bases:
            raise ResourceNotFoundException(
                f"Knowledge base {knowledge_base_id} not found"
            )
        return self.knowledge_bases[knowledge_base_id]

    def tag_resource(self, resource_arn: str, tags: dict[str, str]) -> None:
        if resource_arn not in self._list_arns():
            raise ResourceNotFoundException(f"Resource {resource_arn} not found")
        tags_input = TaggingService.convert_dict_to_tags_input(tags or {})
        self.tagger.tag_resource(resource_arn, tags_input)
        return

    def untag_resource(self, resource_arn: str, tag_keys: list[str]) -> None:
        if resource_arn not in self._list_arns():
            raise ResourceNotFoundException(f"Resource {resource_arn} not found")
        self.tagger.untag_resource_using_names(resource_arn, tag_keys)
        return

    def list_tags_for_resource(self, resource_arn: str) -> dict[str, str]:
        if resource_arn not in self._list_arns():
            raise ResourceNotFoundException(f"Resource {resource_arn} not found")
        return self.tagger.get_tag_dict_for_resource(resource_arn)


bedrockagent_backends = BackendDict(AgentsforBedrockBackend, "bedrock")

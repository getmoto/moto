"""AgentsforBedrockBackend class with methods for supported APIs."""

from typing import Any

from moto.bedrockagent.exceptions import (
    ConflictException,
    ResourceNotFoundException,
    ValidationException,
)
from moto.bedrockagent.ingestion import DataSource, IngestionJob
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
        self.data_sources: dict[str, DataSource] = {}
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
        "list_knowledge_bases": {
            "input_token": "next_token",
            "limit_key": "max_results",
            "limit_default": 100,
            "unique_attribute": "knowledge_base_id",
        },
        "list_data_sources": {
            "input_token": "next_token",
            "limit_key": "max_results",
            "limit_default": 100,
            "unique_attribute": "data_source_id",
        },
        "list_ingestion_jobs": {
            "input_token": "next_token",
            "limit_key": "max_results",
            "limit_default": 100,
            "unique_attribute": "ingestion_job_id",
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

    @staticmethod
    def _check_source_name(
        kb: KnowledgeBase, name: str, current_id: str | None = None
    ) -> None:
        if any(
            source.name == name and source.data_source_id != current_id
            for source in kb.data_sources.values()
        ):
            raise ConflictException(f"Data source {name} already exists")

    def create_data_source(
        self,
        knowledge_base_id: str,
        name: str,
        client_token: str | None,
        **configuration: Any,
    ) -> DataSource:
        """
        Stores connector configuration without accessing the external service.
        Data sources are available immediately.
        """
        kb = self.get_knowledge_base(knowledge_base_id)
        if client_token:
            for source in kb.data_sources.values():
                if source.client_token == client_token:
                    return source
        self._check_source_name(kb, name)
        source = DataSource(
            knowledge_base_id=knowledge_base_id,
            name=name,
            client_token=client_token,
            **configuration,
        )
        kb.data_sources[source.data_source_id] = source
        return source

    def get_data_source(
        self, knowledge_base_id: str, data_source_id: str
    ) -> DataSource:
        kb = self.get_knowledge_base(knowledge_base_id)
        if data_source_id not in kb.data_sources:
            raise ResourceNotFoundException(f"Data source {data_source_id} not found")
        return kb.data_sources[data_source_id]

    @paginate(pagination_model=PAGINATION_MODEL)
    def list_data_sources(self, knowledge_base_id: str) -> list[DataSource]:
        return list(self.get_knowledge_base(knowledge_base_id).data_sources.values())

    def update_data_source(
        self,
        knowledge_base_id: str,
        data_source_id: str,
        name: str,
        **configuration: Any,
    ) -> DataSource:
        previous = self.get_data_source(knowledge_base_id, data_source_id)
        kb = self.get_knowledge_base(knowledge_base_id)
        previous.ensure_idle()
        self._check_source_name(kb, name, data_source_id)
        # Validate a replacement before publishing it. An invalid request
        # must not partly rename the source or discard its ingestion history.
        source = DataSource(
            knowledge_base_id=knowledge_base_id,
            name=name,
            client_token=previous.client_token,
            previous=previous,
            **configuration,
        )
        kb.data_sources[data_source_id] = source
        return source

    def delete_data_source(
        self, knowledge_base_id: str, data_source_id: str
    ) -> DataSource:
        source = self.get_data_source(knowledge_base_id, data_source_id)
        source.ensure_idle()
        source.status = "DELETING"
        del self.get_knowledge_base(knowledge_base_id).data_sources[data_source_id]
        return source

    def start_ingestion_job(
        self,
        knowledge_base_id: str,
        data_source_id: str,
        client_token: str | None,
        description: str | None,
    ) -> IngestionJob:
        """
        Moto does not read documents or build an index. Statistics are zero.
        By default a job starts in STARTING. Two get_ingestion_job calls move it
        to IN_PROGRESS and COMPLETE. Configure bedrockagent::ingestion-job in
        Moto's state manager to change this behavior.
        """
        source = self.get_data_source(knowledge_base_id, data_source_id)
        return source.start_job(client_token, description)

    def get_ingestion_job(
        self, knowledge_base_id: str, data_source_id: str, ingestion_job_id: str
    ) -> IngestionJob:
        source = self.get_data_source(knowledge_base_id, data_source_id)
        job = source.get_job(ingestion_job_id)
        job.refresh(poll=True)
        return job

    def stop_ingestion_job(
        self, knowledge_base_id: str, data_source_id: str, ingestion_job_id: str
    ) -> IngestionJob:
        source = self.get_data_source(knowledge_base_id, data_source_id)
        job = source.get_job(ingestion_job_id)
        job.stop()
        return job

    @paginate(pagination_model=PAGINATION_MODEL)
    def list_ingestion_jobs(
        self,
        knowledge_base_id: str,
        data_source_id: str,
        filters: list[dict[str, Any]] | None,
        sort_by: dict[str, str] | None,
    ) -> list[IngestionJob]:
        source = self.get_data_source(knowledge_base_id, data_source_id)
        return source.list_jobs(filters, sort_by)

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

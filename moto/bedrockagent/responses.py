"""Handles incoming bedrockagent requests, invokes methods, returns responses."""

from typing import Any

from moto.core.exceptions import InvalidToken
from moto.core.responses import ActionResult, BaseResponse, EmptyResult

from .exceptions import ValidationException
from .models import AgentsforBedrockBackend, bedrockagent_backends


class AgentsforBedrockResponse(BaseResponse):
    """Handler for AgentsforBedrock requests and responses."""

    def __init__(self) -> None:
        super().__init__(service_name="bedrock-agent")
        self.automated_parameter_parsing = True

    @property
    def bedrockagent_backend(self) -> AgentsforBedrockBackend:
        """Return backend instance specific for this region."""
        return bedrockagent_backends[self.current_account][self.region]

    def create_agent(self) -> ActionResult:
        agent_name = self._get_param("agentName")
        client_token = self._get_param("clientToken")
        instruction = self._get_param("instruction")
        foundation_model = self._get_param("foundationModel")
        description = self._get_param("description")
        idle_session_ttl_in_seconds = self._get_param("idleSessionTTLInSeconds")
        agent_resource_role_arn = self._get_param("agentResourceRoleArn")
        customer_encryption_key_arn = self._get_param("customerEncryptionKeyArn")
        tags = self._get_param("tags")
        prompt_override_configuration = self._get_param("promptOverrideConfiguration")
        agent = self.bedrockagent_backend.create_agent(
            agent_name=agent_name,
            client_token=client_token,
            instruction=instruction,
            foundation_model=foundation_model,
            description=description,
            idle_session_ttl_in_seconds=idle_session_ttl_in_seconds,
            agent_resource_role_arn=agent_resource_role_arn,
            customer_encryption_key_arn=customer_encryption_key_arn,
            tags=tags,
            prompt_override_configuration=prompt_override_configuration,
        )
        return ActionResult({"agent": agent})

    def get_agent(self) -> ActionResult:
        agent_id = self._get_param("agentId")
        agent = self.bedrockagent_backend.get_agent(agent_id=agent_id)
        return ActionResult({"agent": agent})

    def list_agents(self) -> ActionResult:
        max_results = self._get_int_param("maxResults")
        next_token = self._get_param("nextToken")
        agents, next_token = self.bedrockagent_backend.list_agents(
            max_results=max_results,
            next_token=next_token,
        )
        return ActionResult({"agentSummaries": agents, "nextToken": next_token})

    def delete_agent(self) -> ActionResult:
        skip_resource_in_use_check = self._get_bool_param("skipResourceInUseCheck")
        agent_id = self._get_param("agentId")
        agent_id, agent_status = self.bedrockagent_backend.delete_agent(
            agent_id=agent_id, skip_resource_in_use_check=skip_resource_in_use_check
        )
        return ActionResult({"agentId": agent_id, "agentStatus": agent_status})

    def create_knowledge_base(self) -> ActionResult:
        client_token = self._get_param("clientToken")
        name = self._get_param("name")
        description = self._get_param("description")
        role_arn = self._get_param("roleArn")
        knowledge_base_configuration = self._get_param("knowledgeBaseConfiguration")
        storage_configuration = self._get_param("storageConfiguration")
        tags = self._get_param("tags")
        knowledge_base = self.bedrockagent_backend.create_knowledge_base(
            client_token=client_token,
            name=name,
            description=description,
            role_arn=role_arn,
            knowledge_base_configuration=knowledge_base_configuration,
            storage_configuration=storage_configuration,
            tags=tags,
        )
        return ActionResult({"knowledgeBase": knowledge_base})

    def list_knowledge_bases(self) -> ActionResult:
        max_results = self._get_int_param("maxResults")
        next_token = self._get_param("nextToken")
        knowledge_bases, next_token = self.bedrockagent_backend.list_knowledge_bases(
            max_results=max_results,
            next_token=next_token,
        )
        return ActionResult(
            {"knowledgeBaseSummaries": knowledge_bases, "nextToken": next_token}
        )

    def delete_knowledge_base(self) -> ActionResult:
        knowledge_base_id = self._get_param("knowledgeBaseId")
        (
            knowledge_base_id,
            knowledge_base_status,
        ) = self.bedrockagent_backend.delete_knowledge_base(
            knowledge_base_id=knowledge_base_id
        )
        return ActionResult(
            {"knowledgeBaseId": knowledge_base_id, "status": knowledge_base_status}
        )

    def get_knowledge_base(self) -> ActionResult:
        knowledge_base_id = self._get_param("knowledgeBaseId")
        knowledge_base = self.bedrockagent_backend.get_knowledge_base(
            knowledge_base_id=knowledge_base_id
        )
        return ActionResult({"knowledgeBase": knowledge_base})

    def _source_configuration(self) -> dict[str, Any]:
        return {
            "name": self._get_param("name"),
            "description": self._get_param("description"),
            "data_source_configuration": self._get_param("dataSourceConfiguration"),
            "data_deletion_policy": self._get_param("dataDeletionPolicy"),
            "server_side_encryption_configuration": self._get_param(
                "serverSideEncryptionConfiguration"
            ),
            "vector_ingestion_configuration": self._get_param(
                "vectorIngestionConfiguration"
            ),
        }

    def _source_key(self) -> dict[str, str]:
        return {
            "knowledge_base_id": self._get_param("knowledgeBaseId"),
            "data_source_id": self._get_param("dataSourceId"),
        }

    def _page_size(self) -> int | None:
        limit = self._get_int_param("maxResults")
        if limit is not None and not 1 <= limit <= 1000:
            raise ValidationException("maxResults must be between 1 and 1000")
        return limit

    def create_data_source(self) -> ActionResult:
        source = self.bedrockagent_backend.create_data_source(
            knowledge_base_id=self._get_param("knowledgeBaseId"),
            client_token=self._get_param("clientToken"),
            **self._source_configuration(),
        )
        return ActionResult({"dataSource": source})

    def get_data_source(self) -> ActionResult:
        source = self.bedrockagent_backend.get_data_source(**self._source_key())
        return ActionResult({"dataSource": source})

    def update_data_source(self) -> ActionResult:
        source = self.bedrockagent_backend.update_data_source(
            **self._source_key(), **self._source_configuration()
        )
        return ActionResult({"dataSource": source})

    def delete_data_source(self) -> ActionResult:
        source = self.bedrockagent_backend.delete_data_source(**self._source_key())
        return ActionResult(
            {
                "knowledgeBaseId": source.knowledge_base_id,
                "dataSourceId": source.data_source_id,
                "status": source.status,
            }
        )

    def list_data_sources(self) -> ActionResult:
        try:
            sources, token = self.bedrockagent_backend.list_data_sources(
                knowledge_base_id=self._get_param("knowledgeBaseId"),
                max_results=self._page_size(),
                next_token=self._get_param("nextToken"),
            )
        except InvalidToken:
            raise ValidationException("Invalid nextToken")
        return ActionResult({"dataSourceSummaries": sources, "nextToken": token})

    def start_ingestion_job(self) -> ActionResult:
        job = self.bedrockagent_backend.start_ingestion_job(
            **self._source_key(),
            client_token=self._get_param("clientToken"),
            description=self._get_param("description"),
        )
        return ActionResult({"ingestionJob": job})

    def get_ingestion_job(self) -> ActionResult:
        job = self.bedrockagent_backend.get_ingestion_job(
            **self._source_key(), ingestion_job_id=self._get_param("ingestionJobId")
        )
        return ActionResult({"ingestionJob": job})

    def stop_ingestion_job(self) -> ActionResult:
        job = self.bedrockagent_backend.stop_ingestion_job(
            **self._source_key(), ingestion_job_id=self._get_param("ingestionJobId")
        )
        return ActionResult({"ingestionJob": job})

    def list_ingestion_jobs(self) -> ActionResult:
        try:
            jobs, token = self.bedrockagent_backend.list_ingestion_jobs(
                **self._source_key(),
                filters=self._get_param("filters"),
                sort_by=self._get_param("sortBy"),
                max_results=self._page_size(),
                next_token=self._get_param("nextToken"),
            )
        except InvalidToken:
            raise ValidationException("Invalid nextToken")
        return ActionResult({"ingestionJobSummaries": jobs, "nextToken": token})

    def tag_resource(self) -> ActionResult:
        resource_arn = self._get_param("resourceArn")
        tags = self._get_param("tags")
        self.bedrockagent_backend.tag_resource(resource_arn=resource_arn, tags=tags)
        return EmptyResult()

    def untag_resource(self) -> ActionResult:
        resource_arn = self._get_param("resourceArn")
        tag_keys = self._get_param("tagKeys", [])
        self.bedrockagent_backend.untag_resource(
            resource_arn=resource_arn, tag_keys=tag_keys
        )
        return EmptyResult()

    def list_tags_for_resource(self) -> ActionResult:
        resource_arn = self._get_param("resourceArn")
        tags = self.bedrockagent_backend.list_tags_for_resource(
            resource_arn=resource_arn
        )
        return ActionResult({"tags": tags})

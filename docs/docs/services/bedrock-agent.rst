.. _implementedservice_bedrock-agent:

.. |start-h3| raw:: html

    <h3>

.. |end-h3| raw:: html

    </h3>

=============
bedrock-agent
=============

.. autoclass:: moto.bedrockagent.models.AgentsforBedrockBackend

|start-h3| Implemented features for this service |end-h3|

- [ ] associate_agent_collaborator
- [ ] associate_agent_knowledge_base
- [X] create_agent
- [X] create_agent_action_group

        DRAFT action groups are stored on their agent. Moto does not load
        OpenAPI schemas from S3, invoke Lambda or execute functions.


- [ ] create_agent_alias
- [ ] create_data_source
- [ ] create_flow
- [ ] create_flow_alias
- [ ] create_flow_version
- [X] create_knowledge_base
- [ ] create_prompt
- [ ] create_prompt_version
- [ ] create_retrieval_instruction
- [ ] create_retrieval_instruction_version
- [ ] create_vpc_configuration
- [X] delete_agent
- [X] delete_agent_action_group

        There are no in-use references in the mock. skipResourceInUseCheck
        has no effect.


- [ ] delete_agent_alias
- [ ] delete_agent_version
- [ ] delete_data_source
- [ ] delete_flow
- [ ] delete_flow_alias
- [ ] delete_flow_version
- [X] delete_knowledge_base
- [ ] delete_knowledge_base_documents
- [ ] delete_prompt
- [ ] delete_resource_policy
- [ ] delete_retrieval_instruction
- [ ] delete_vpc_configuration
- [ ] disassociate_agent_collaborator
- [ ] disassociate_agent_knowledge_base
- [X] get_agent
- [X] get_agent_action_group
- [ ] get_agent_alias
- [ ] get_agent_collaborator
- [ ] get_agent_knowledge_base
- [ ] get_agent_version
- [ ] get_data_source
- [ ] get_flow
- [ ] get_flow_alias
- [ ] get_flow_version
- [ ] get_ingestion_job
- [X] get_knowledge_base
- [ ] get_knowledge_base_documents
- [ ] get_prompt
- [ ] get_resource_policy
- [ ] get_retrieval_instruction
- [ ] get_vpc_configuration
- [ ] ingest_knowledge_base_documents
- [X] list_agent_action_groups
- [ ] list_agent_aliases
- [ ] list_agent_collaborators
- [ ] list_agent_knowledge_bases
- [ ] list_agent_versions
- [X] list_agents
- [ ] list_data_sources
- [ ] list_flow_aliases
- [ ] list_flow_versions
- [ ] list_flows
- [ ] list_ingestion_jobs
- [ ] list_knowledge_base_documents
- [X] list_knowledge_bases
- [ ] list_prompts
- [ ] list_retrieval_instruction_versions
- [ ] list_retrieval_instructions
- [X] list_tags_for_resource
- [ ] list_vpc_configurations
- [ ] prepare_agent
- [ ] prepare_flow
- [ ] put_resource_policy
- [ ] start_ingestion_job
- [ ] stop_ingestion_job
- [X] tag_resource
- [X] untag_resource
- [ ] update_agent
- [X] update_agent_action_group
- [ ] update_agent_alias
- [ ] update_agent_collaborator
- [ ] update_agent_knowledge_base
- [ ] update_data_source
- [ ] update_flow
- [ ] update_flow_alias
- [ ] update_knowledge_base
- [ ] update_prompt
- [ ] update_retrieval_instruction
- [ ] validate_flow_definition

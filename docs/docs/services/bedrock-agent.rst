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
- [ ] create_agent_action_group
- [ ] create_agent_alias
- [X] create_data_source

        Stores connector configuration without accessing the external service.
        Data sources are available immediately.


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
- [ ] delete_agent_action_group
- [ ] delete_agent_alias
- [ ] delete_agent_version
- [X] delete_data_source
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
- [ ] get_agent_action_group
- [ ] get_agent_alias
- [ ] get_agent_collaborator
- [ ] get_agent_knowledge_base
- [ ] get_agent_version
- [X] get_data_source
- [ ] get_flow
- [ ] get_flow_alias
- [ ] get_flow_version
- [X] get_ingestion_job
- [X] get_knowledge_base
- [ ] get_knowledge_base_documents
- [ ] get_prompt
- [ ] get_resource_policy
- [ ] get_retrieval_instruction
- [ ] get_vpc_configuration
- [ ] ingest_knowledge_base_documents
- [ ] list_agent_action_groups
- [ ] list_agent_aliases
- [ ] list_agent_collaborators
- [ ] list_agent_knowledge_bases
- [ ] list_agent_versions
- [X] list_agents
- [X] list_data_sources
- [ ] list_flow_aliases
- [ ] list_flow_versions
- [ ] list_flows
- [X] list_ingestion_jobs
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
- [X] start_ingestion_job

        Moto does not read documents or build an index. Statistics are zero.
        By default a job starts in STARTING. Two get_ingestion_job calls move it
        to IN_PROGRESS and COMPLETE. Configure bedrockagent::ingestion-job in
        Moto's state manager to change this behavior.


- [X] stop_ingestion_job
- [X] tag_resource
- [X] untag_resource
- [ ] update_agent
- [ ] update_agent_action_group
- [ ] update_agent_alias
- [ ] update_agent_collaborator
- [ ] update_agent_knowledge_base
- [X] update_data_source
- [ ] update_flow
- [ ] update_flow_alias
- [ ] update_knowledge_base
- [ ] update_prompt
- [ ] update_retrieval_instruction
- [ ] validate_flow_definition

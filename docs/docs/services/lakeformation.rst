.. _implementedservice_lakeformation:

.. |start-h3| raw:: html

    <h3>

.. |end-h3| raw:: html

    </h3>

=============
lakeformation
=============

|start-h3| Implemented features for this service |end-h3|

- [X] add_lf_tags_to_resource
- [ ] analyze_access
- [ ] assume_decorated_role_with_saml
- [ ] attach_rls_policy
- [X] batch_grant_permissions
- [X] batch_revoke_permissions
- [ ] cancel_transaction
- [ ] commit_transaction
- [ ] create_data_cells_filter
- [ ] create_lake_formation_identity_center_configuration
- [ ] create_lake_formation_opt_in
- [X] create_lf_tag
- [ ] create_lf_tag_expression
- [ ] create_rls_policy
- [ ] delete_data_cells_filter
- [ ] delete_lake_formation_identity_center_configuration
- [ ] delete_lake_formation_opt_in
- [X] delete_lf_tag
- [ ] delete_lf_tag_expression
- [ ] delete_objects_on_cancel
- [ ] delete_rls_policy
- [X] deregister_resource
- [ ] describe_lake_formation_identity_center_configuration
- [X] describe_resource
- [ ] describe_transaction
- [ ] detach_rls_policy
- [ ] extend_transaction
- [ ] get_data_cells_filter
- [ ] get_data_lake_principal
- [X] get_data_lake_settings
- [ ] get_effective_permissions_for_path
- [ ] get_glue_function_session_context
- [X] get_lf_tag
- [ ] get_lf_tag_expression
- [ ] get_query_state
- [ ] get_query_statistics
- [X] get_resource_lf_tags
- [ ] get_rls_policy
- [ ] get_table_objects
- [ ] get_temporary_data_location_credentials
- [ ] get_temporary_glue_function_credentials
- [ ] get_temporary_glue_partition_credentials
- [ ] get_temporary_glue_table_credentials
- [ ] get_work_unit_results
- [ ] get_work_units
- [X] grant_permissions
- [X] list_data_cells_filter
  
This currently just returns an empty list, as the corresponding Create is not yet implemented


- [ ] list_lake_formation_opt_ins
- [ ] list_lf_tag_expressions
- [X] list_lf_tags
- [X] list_permissions
  
No pagination has been implemented yet.


- [X] list_resources
- [ ] list_rls_policies
- [ ] list_rls_policy_attachments
- [ ] list_table_storage_optimizers
- [ ] list_transactions
- [X] put_data_lake_settings
- [X] register_resource
- [X] remove_lf_tags_from_resource
- [X] revoke_permissions
- [ ] search_databases_by_lf_tags
- [ ] search_tables_by_lf_tags
- [ ] start_query_planning
- [ ] start_transaction
- [ ] update_data_cells_filter
- [ ] update_lake_formation_identity_center_configuration
- [X] update_lf_tag
- [ ] update_lf_tag_expression
- [ ] update_resource
- [ ] update_rls_policy
- [ ] update_table_objects
- [ ] update_table_storage_optimizer


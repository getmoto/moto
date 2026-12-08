.. _implementedservice_rds:

.. |start-h3| raw:: html

    <h3>

.. |end-h3| raw:: html

    </h3>

===
rds
===

|start-h3| Implemented features for this service |end-h3|

- [ ] add_db_cluster_to_db_cluster_group
- [X] add_role_to_db_cluster
- [X] add_role_to_db_instance
- [ ] add_source_identifier_to_subscription
- [X] add_tags_to_resource
- [ ] apply_pending_maintenance_action
- [ ] authorize_db_security_group_ingress
- [ ] backtrack_db_cluster
- [ ] cancel_db_capacity_reservation
- [X] cancel_export_task
- [X] copy_db_cluster_parameter_group
- [X] copy_db_cluster_snapshot
- [X] copy_db_parameter_group
- [X] copy_db_snapshot
- [ ] copy_option_group
- [X] create_blue_green_deployment
- [ ] create_branch
- [ ] create_custom_db_engine_version
- [ ] create_data_group
- [ ] create_db_capacity_reservation
- [X] create_db_cluster
- [ ] create_db_cluster_endpoint
- [ ] create_db_cluster_group
- [ ] create_db_cluster_group_snapshot
- [X] create_db_cluster_parameter_group
- [X] create_db_cluster_snapshot
- [X] create_db_instance
- [X] create_db_instance_read_replica
- [X] create_db_parameter_group
- [X] create_db_proxy
- [ ] create_db_proxy_endpoint
- [X] create_db_security_group
- [X] create_db_shard_group
- [X] create_db_snapshot
- [X] create_db_subnet_group
- [X] create_event_subscription
- [X] create_global_cluster
- [ ] create_integration
- [X] create_option_group
- [ ] create_tenant_database
- [X] delete_blue_green_deployment
- [ ] delete_branch
- [ ] delete_custom_db_engine_version
- [ ] delete_data_group
- [X] delete_db_cluster
- [ ] delete_db_cluster_automated_backup
- [ ] delete_db_cluster_endpoint
- [ ] delete_db_cluster_group
- [ ] delete_db_cluster_group_automated_backup
- [ ] delete_db_cluster_group_snapshot
- [X] delete_db_cluster_parameter_group
- [X] delete_db_cluster_snapshot
- [X] delete_db_instance
- [ ] delete_db_instance_automated_backup
- [X] delete_db_parameter_group
- [X] delete_db_proxy
- [ ] delete_db_proxy_endpoint
- [ ] delete_db_security_group
- [ ] delete_db_shard_group
- [X] delete_db_snapshot
- [X] delete_db_subnet_group
- [X] delete_event_subscription
- [X] delete_global_cluster
- [ ] delete_integration
- [X] delete_option_group
- [ ] delete_tenant_database
- [X] deregister_db_proxy_targets
- [ ] describe_account_attributes
- [X] describe_blue_green_deployments
- [ ] describe_branches
- [ ] describe_certificates
- [ ] describe_data_group_restore_windows
- [ ] describe_data_groups
- [ ] describe_db_capacity_reservations
- [ ] describe_db_cluster_automated_backups
- [ ] describe_db_cluster_backtracks
- [ ] describe_db_cluster_endpoints
- [ ] describe_db_cluster_group_automated_backup_members
- [ ] describe_db_cluster_group_automated_backups
- [ ] describe_db_cluster_group_snapshots
- [ ] describe_db_cluster_groups
- [X] describe_db_cluster_parameter_groups
- [X] describe_db_cluster_parameters
- [X] describe_db_cluster_snapshot_attributes
- [ ] describe_db_cluster_snapshot_data_groups
- [X] describe_db_cluster_snapshots
- [X] describe_db_clusters
- [X] describe_db_engine_versions
  
Only a small, static set of engine versions is returned. These are the
default versions for the engines that Moto supports, plus the
DocumentDB versions (3.6.0, 4.0.0, 5.0.0).


- [X] describe_db_instance_automated_backups
- [X] describe_db_instances
- [X] describe_db_log_files
- [ ] describe_db_major_engine_versions
- [X] describe_db_parameter_groups
- [ ] describe_db_parameters
- [X] describe_db_proxies
  
The filters-argument is not yet supported


- [ ] describe_db_proxy_endpoints
- [X] describe_db_proxy_target_groups
- [X] describe_db_proxy_targets
- [ ] describe_db_recommendations
- [ ] describe_db_security_groups
- [X] describe_db_shard_groups
- [X] describe_db_snapshot_attributes
- [ ] describe_db_snapshot_tenant_databases
- [X] describe_db_snapshots
- [X] describe_db_subnet_groups
- [X] describe_engine_default_cluster_parameters
  
Default parameters are only returned for the DocumentDB families.
Other families return an empty parameter list.


- [ ] describe_engine_default_parameters
- [ ] describe_event_categories
- [X] describe_event_subscriptions
- [X] describe_events
- [X] describe_export_tasks
- [X] describe_global_clusters
- [ ] describe_integrations
- [X] describe_option_group_options
- [X] describe_option_groups
- [X] describe_orderable_db_instance_options
  
Only the Aurora-Postgresql and Neptune-engine is currently implemented


- [ ] describe_pending_maintenance_actions
- [ ] describe_reserved_db_instances
- [ ] describe_reserved_db_instances_offerings
- [ ] describe_serverless_v2_platform_versions
- [ ] describe_source_regions
- [ ] describe_tenant_databases
- [ ] describe_valid_db_instance_modifications
- [ ] disable_http_endpoint
- [ ] download_db_log_file_portion
- [ ] enable_http_endpoint
- [X] failover_db_cluster
- [ ] failover_global_cluster
- [X] list_tags_for_resource
- [ ] modify_activity_stream
- [ ] modify_certificates
- [ ] modify_current_db_cluster_capacity
- [ ] modify_custom_db_engine_version
- [ ] modify_data_group
- [ ] modify_db_capacity_reservation
- [X] modify_db_cluster
- [ ] modify_db_cluster_endpoint
- [ ] modify_db_cluster_group
- [X] modify_db_cluster_parameter_group
- [X] modify_db_cluster_snapshot_attribute
- [X] modify_db_instance
- [X] modify_db_parameter_group
- [ ] modify_db_proxy
- [ ] modify_db_proxy_endpoint
- [X] modify_db_proxy_target_group
- [ ] modify_db_recommendation
- [ ] modify_db_shard_group
- [ ] modify_db_snapshot
- [X] modify_db_snapshot_attribute
- [X] modify_db_subnet_group
- [ ] modify_event_subscription
- [ ] modify_global_cluster
- [ ] modify_integration
- [X] modify_option_group
- [ ] modify_tenant_database
- [ ] move_data_group
- [X] promote_read_replica
- [X] promote_read_replica_db_cluster
- [ ] purchase_reserved_db_instances_offering
- [ ] reboot_db_cluster
- [X] reboot_db_instance
- [ ] reboot_db_shard_group
- [X] register_db_proxy_targets
- [ ] remove_db_cluster_from_db_cluster_group
- [X] remove_from_global_cluster
- [ ] remove_role_from_db_cluster
- [ ] remove_role_from_db_instance
- [ ] remove_source_identifier_from_subscription
- [X] remove_tags_from_resource
- [X] reset_db_cluster_parameter_group
- [ ] reset_db_parameter_group
- [ ] restore_db_cluster_from_s3
- [X] restore_db_cluster_from_snapshot
- [ ] restore_db_cluster_group_from_snapshot
- [ ] restore_db_cluster_group_to_point_in_time
- [X] restore_db_cluster_to_point_in_time
- [X] restore_db_instance_from_db_snapshot
- [ ] restore_db_instance_from_s3
- [X] restore_db_instance_to_point_in_time
- [ ] resync_integration
- [ ] revoke_db_security_group_ingress
- [ ] start_activity_stream
- [X] start_db_cluster
- [X] start_db_instance
- [ ] start_db_instance_automated_backups_replication
- [X] start_export_task
- [ ] stop_activity_stream
- [X] stop_db_cluster
- [X] stop_db_instance
- [ ] stop_db_instance_automated_backups_replication
- [X] switchover_blue_green_deployment
- [ ] switchover_global_cluster
- [ ] switchover_read_replica


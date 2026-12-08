.. _implementedservice_fsx:

.. |start-h3| raw:: html

    <h3>

.. |end-h3| raw:: html

    </h3>

===
fsx
===

.. autoclass:: moto.fsx.models.FSxBackend

|start-h3| Implemented features for this service |end-h3|

- [ ] associate_file_system_aliases
- [ ] cancel_data_repository_task
- [ ] copy_backup
- [ ] copy_snapshot_and_update_volume
- [ ] create_and_attach_s3_access_point
- [X] create_backup
- [ ] create_cluster_peer
- [ ] create_data_repository_association
- [ ] create_data_repository_task
- [ ] create_file_cache
- [X] create_file_system
- [ ] create_file_system_from_backup
- [ ] create_snapmirror_policy
- [ ] create_snapmirror_relationship
- [ ] create_snapshot
- [ ] create_snapshot_policy
- [X] create_storage_virtual_machine
- [ ] create_storage_virtual_machine_peer
- [X] create_volume
- [ ] create_volume_from_backup
- [X] delete_backup
- [ ] delete_cluster_peer
- [ ] delete_data_repository_association
- [ ] delete_file_cache
- [X] delete_file_system
- [ ] delete_snapmirror_policy
- [ ] delete_snapmirror_relationship
- [ ] delete_snapshot
- [ ] delete_snapshot_policy
- [X] delete_storage_virtual_machine
- [ ] delete_storage_virtual_machine_peer
- [X] delete_volume
  
Deleting an ONTAP volume takes a final backup, unless SkipFinalBackup is set.


- [X] describe_backups
- [ ] describe_cluster_peers
- [ ] describe_data_repository_associations
- [ ] describe_data_repository_tasks
- [ ] describe_file_caches
- [ ] describe_file_system_aliases
- [X] describe_file_systems
- [ ] describe_s3_access_point_attachments
- [ ] describe_shared_vpc_configuration
- [ ] describe_snapmirror_policies
- [ ] describe_snapmirror_relationships
- [ ] describe_snapshot_policies
- [ ] describe_snapshots
- [ ] describe_storage_virtual_machine_peers
- [X] describe_storage_virtual_machines
- [X] describe_volumes
- [ ] detach_and_delete_s3_access_point
- [ ] disassociate_file_system_aliases
- [X] list_tags_for_resource
  
Pagination is not yet implemented


- [ ] release_file_system_nfs_v3_locks
- [ ] restore_volume_from_snapshot
- [ ] start_misconfigured_state_recovery
- [X] tag_resource
- [X] untag_resource
- [ ] update_cluster_peer
- [ ] update_data_repository_association
- [ ] update_file_cache
- [ ] update_file_system
- [ ] update_shared_vpc_configuration
- [ ] update_snapmirror_policy
- [ ] update_snapmirror_relationship
- [ ] update_snapshot
- [ ] update_snapshot_policy
- [X] update_storage_virtual_machine
- [ ] update_storage_virtual_machine_peer
- [X] update_volume


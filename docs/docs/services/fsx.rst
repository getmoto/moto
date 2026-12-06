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
- [ ] create_data_repository_association
- [ ] create_data_repository_task
- [ ] create_file_cache
- [X] create_file_system
- [ ] create_file_system_from_backup
- [ ] create_snapshot
- [X] create_storage_virtual_machine
- [X] create_volume
- [ ] create_volume_from_backup
- [X] delete_backup
- [ ] delete_data_repository_association
- [ ] delete_file_cache
- [X] delete_file_system
- [ ] delete_snapshot
- [X] delete_storage_virtual_machine
- [X] delete_volume
  
Deleting an ONTAP volume takes a final backup, unless SkipFinalBackup is set.


- [X] describe_backups
- [ ] describe_data_repository_associations
- [ ] describe_data_repository_tasks
- [ ] describe_file_caches
- [ ] describe_file_system_aliases
- [X] describe_file_systems
- [ ] describe_s3_access_point_attachments
- [ ] describe_shared_vpc_configuration
- [ ] describe_snapshots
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
- [ ] update_data_repository_association
- [ ] update_file_cache
- [ ] update_file_system
- [ ] update_shared_vpc_configuration
- [ ] update_snapshot
- [X] update_storage_virtual_machine
- [X] update_volume


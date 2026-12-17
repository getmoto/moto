.. _implementedservice_s3files:

.. |start-h3| raw:: html

    <h3>

.. |end-h3| raw:: html

    </h3>

=======
s3files
=======

.. autoclass:: moto.s3files.models.S3FilesBackend

|start-h3| Implemented features for this service |end-h3|

- [X] create_access_point
- [X] create_file_system
  
The acceptBucketWarning-parameter is not yet implemented


- [X] create_mount_target
  
Only one mount target can be created per Availability Zone. Only IPv4
addresses are supported: the ipv6Address- and ipAddressType-parameters
are not yet implemented.


- [X] delete_access_point
- [X] delete_file_system
  
A file system that still has mount targets cannot be deleted. The
forceDelete-parameter is not yet implemented, as there is never any
data pending export.


- [X] delete_file_system_policy
- [X] delete_mount_target
- [X] get_access_point
- [X] get_file_system
- [X] get_file_system_policy
- [X] get_mount_target
- [X] get_synchronization_configuration
  
A synchronization configuration is only available after calling put_synchronization_configuration.


- [X] list_access_points
- [X] list_file_systems
- [X] list_mount_targets
  
Returns the mount targets of all file systems if neither the fileSystemId nor the accessPointId is provided.


- [X] list_tags_for_resource
- [X] put_file_system_policy
- [X] put_synchronization_configuration
- [X] tag_resource
- [X] untag_resource
- [X] update_mount_target


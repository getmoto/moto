.. _implementedservice_securitylake:

.. |start-h3| raw:: html

    <h3>

.. |end-h3| raw:: html

    </h3>

============
securitylake
============

.. autoclass:: moto.securitylake.models.SecurityLakeBackend

|start-h3| Implemented features for this service |end-h3|

- [X] create_aws_log_source
- [X] create_custom_log_source
- [X] create_data_lake

A region where Security Lake is already enabled is updated with the
configuration that is provided.


- [X] create_data_lake_exception_subscription
- [X] create_data_lake_organization_configuration
- [X] create_subscriber
- [X] create_subscriber_notification
  
The SQS queue for an sqsNotificationConfiguration is not created.


- [X] delete_aws_log_source
- [X] delete_custom_log_source
- [X] delete_data_lake
- [X] delete_data_lake_exception_subscription
- [X] delete_data_lake_organization_configuration
- [X] delete_subscriber
- [X] delete_subscriber_notification
- [X] deregister_data_lake_delegated_administrator
- [X] get_data_lake_exception_subscription
- [X] get_data_lake_organization_configuration
- [X] get_data_lake_sources
- [X] get_subscriber
- [X] list_data_lake_exceptions
  
Data lakes in Moto never run into problems, so this is always empty.


- [X] list_data_lakes
- [X] list_log_sources
- [X] list_subscribers
- [X] list_tags_for_resource
- [X] register_data_lake_delegated_administrator
  
If the current account is the management account of an organization, the
account has to be a member account, and it is also registered as a
delegated administrator in Organizations.


- [X] tag_resource
- [X] untag_resource
- [X] update_data_lake
- [X] update_data_lake_exception_subscription
- [X] update_subscriber
- [X] update_subscriber_notification


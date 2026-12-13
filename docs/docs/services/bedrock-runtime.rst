.. _implementedservice_bedrock-runtime:

.. |start-h3| raw:: html

    <h3>

.. |end-h3| raw:: html

    </h3>

===============
bedrock-runtime
===============

.. autoclass:: moto.bedrockruntime.models.BedrockRuntimeBackend

|start-h3| Implemented features for this service |end-h3|

- [ ] apply_guardrail
- [X] converse
  
Moto does not run a model, so this always returns the same static response.


- [X] converse_stream
  
Moto does not run a model, so this always returns the same static events.


- [ ] count_tokens
- [ ] get_async_invoke
- [ ] invoke_guardrail_checks
- [X] invoke_model
- [ ] invoke_model_with_bidirectional_stream
- [ ] invoke_model_with_response_stream
- [ ] list_async_invokes
- [ ] start_async_invoke


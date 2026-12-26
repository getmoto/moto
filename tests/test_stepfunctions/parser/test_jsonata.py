import json
from unittest import SkipTest

from moto import mock_aws, settings

from . import verify_execution_result


@mock_aws(config={"stepfunctions": {"execute_state_machine": True}})
def test_jsonata_output():
    if settings.TEST_SERVER_MODE:
        raise SkipTest("Don't need to test this in ServerMode")

    def _verify_result(client, execution, execution_arn):
        assert json.loads(execution["output"]) == {"sum": 3}

    verify_execution_result(
        _verify_result, "SUCCEEDED", "jsonata_output", exec_input='{"a": 2}'
    )

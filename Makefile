SHELL := /bin/bash

SERVICE_NAME = "default"
TEST_NAMES = "*"

ifeq ($(TEST_SERVER_MODE), true)
	# Exclude parallel tests
	SERIAL_TESTS := ./tests/ --ignore tests/test_acm --ignore tests/test_amp --ignore tests/test_awslambda --ignore tests/test_batch --ignore tests/test_dynamodb --ignore tests/test_ec2 --ignore tests/test_s3/ --ignore tests/test_sqs
	# Parallel tests will be run separate
	PARALLEL_TESTS := ./tests/test_acm/ ./tests/test_acmpca/ ./tests/test_amp/ ./tests/test_awslambda ./tests/test_batch ./tests/test_dynamodb ./tests/test_ec2 ./tests/test_s3/ ./tests/test_sqs
else
	# In decorator mode every pytest-xdist worker is a separate process with its own in-memory state,
	# so all services can run in parallel. Only these stay serial:
	#  - test_core: asserts on process-global state (e.g. no model instances tracked yet), which other tests in the same worker leave behind
	#  - test_xray: aws-xray-sdk patches botocore/requests process-wide; keep it (and its coverage) in the serial run, as before
	SERIAL_TESTS := ./tests/test_core ./tests/test_xray
	PARALLEL_TESTS := ./tests/ $(addprefix --ignore ,$(SERIAL_TESTS))
endif

TESTS := ./tests/
XRAY_TESTS := ./tests/test_xray
ifdef TESTS_FILE
	# `make test-only TESTS_FILE=tests.txt` runs only the tests listed in the file (pytest ids, one per line),
	# each in the same run as below. A run that gets none of them is skipped. CI uses it for test impact.
	# The ids under the paths of a run, minus those under its --ignore paths:
	spec = $(subst --ignore ,!,$(1))
	paths_re = ^($(subst $() ,|,$(strip $(patsubst %/,%,$(patsubst ./%,%,$(1))))))/
	select = grep -E '$(call paths_re,$(filter-out !%,$(call spec,$(1))))' $(TESTS_FILE) \
		$(if $(filter !%,$(call spec,$(1))),| grep -vE '$(call paths_re,$(patsubst !%,%,$(filter !%,$(call spec,$(1)))))') > $(2) || true
	SPLIT_TESTS := $(call select,$(SERIAL_TESTS),$(TESTS_FILE).serial); \
		$(call select,$(XRAY_TESTS),$(TESTS_FILE).xray); \
		$(call select,$(PARALLEL_TESTS),$(TESTS_FILE).parallel)
	TESTS := @$(TESTS_FILE)
	SERIAL_TESTS := @$(TESTS_FILE).serial
	XRAY_TESTS := @$(TESTS_FILE).xray
	PARALLEL_TESTS := @$(TESTS_FILE).parallel
	if_any = [ ! -s $(patsubst @%,%,$(1)) ] ||
	none_left_ok := || [ $$? -eq 5 ]
endif

init:
	@pip install -e .
	@pip install -r requirements-dev.txt

lint:
	@echo "Running ruff..."
	ruff check moto tests
	ruff format --check moto tests
	@echo "Running MyPy..."
	mypy --install-types --non-interactive

format:
	ruff format moto/ tests/
	ruff check --fix moto/ tests/

test-only:
	rm -f .coverage
	rm -rf cover
	$(SPLIT_TESTS)
	$(call if_any,$(SERIAL_TESTS)) pytest -sv -rs --cov=moto --cov-report xml $(SERIAL_TESTS)
	# https://github.com/aws/aws-xray-sdk-python/issues/196 - Run these tests separately without Coverage enabled
	$(call if_any,$(XRAY_TESTS)) pytest -sv -rs $(XRAY_TESTS)
ifeq ($(TEST_SERVER_MODE), true)
	# Run tests that require a clean slate
	$(call if_any,$(TESTS)) pytest -sv --cov=moto --cov-report xml --cov-append $(TESTS) -m requires_clean_slate $(none_left_ok)
	# Run parallel tests - except those that require a clean slate
	$(call if_any,$(PARALLEL_TESTS)) MOTO_CALL_RESET_API=false pytest -sv --cov=moto --cov-report xml --cov-append -n 4 $(PARALLEL_TESTS) --dist loadscope -m "not requires_clean_slate" $(none_left_ok)
else
	# Run parallel tests - including those that require a clean slate:
	# that is only needed against a shared MotoServer. In decorator mode, every test starts with fresh in-process backends
	$(call if_any,$(PARALLEL_TESTS)) MOTO_CALL_RESET_API=false pytest -sv --cov=moto --cov-report xml --cov-append -n 4 $(PARALLEL_TESTS) --dist loadscope
endif

test: lint test-only

test_server:
	@TEST_SERVER_MODE=true pytest -sv --cov=moto --cov-report xml ./tests/

aws_managed_policies:
	scripts/update_managed_policies.py

implementation_coverage:
	./scripts/implementation_coverage.py
	git commit IMPLEMENTATION_COVERAGE.md -m "Updating implementation coverage" || true

cloudformation_coverage:
	./scripts/cloudformation_coverage.py
	git commit CLOUDFORMATION_COVERAGE.md -m "Updating CloudFormation coverage" || true

coverage: implementation_coverage cloudformation_coverage

scaffold:
	@pip install -r requirements-dev.txt > /dev/null
	exec python scripts/scaffold.py

int_test:
	@./scripts/int_test.sh

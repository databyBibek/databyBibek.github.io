import unittest
from concurrent.futures import ThreadPoolExecutor

from inference_broker import (
    ApprovedProvider,
    InferenceBroker,
    InferenceLimits,
    InferenceStatus,
    InferenceUsage,
    ProviderOutput,
    SyntheticRequest,
)


class FixtureProvider:
    def __init__(self, output="ok", fail=False):
        self.output = output
        self.fail = fail
        self.requests = []

    def infer(self, request):
        self.requests.append(request)
        if self.fail:
            raise RuntimeError(request.text)
        return ProviderOutput(self.output)


class InferenceBrokerTests(unittest.TestCase):
    def setUp(self):
        self.adapter = FixtureProvider()
        self.approved = {"fixture": ApprovedProvider("example-v1", self.adapter, 2)}
        self.limits = InferenceLimits(3, 30, 10, 12, 6)
        self.request = SyntheticRequest("synthetic input", 4)

    def broker(self, limits=None):
        return InferenceBroker(limits or self.limits, self.approved, enabled=True)

    def infer(self, broker, request=None):
        return broker.infer("fixture", "example-v1", request or self.request)

    def test_disabled_by_default(self):
        broker = InferenceBroker(self.limits, self.approved)
        self.assertEqual(self.infer(broker).status, InferenceStatus.DISABLED)
        self.assertEqual(broker.usage, InferenceUsage())
        self.assertEqual(self.adapter.requests, [])

    def test_model_and_provider_must_match_allowlist(self):
        broker = self.broker()
        for provider, model in (("other", "example-v1"), ("fixture", "example-v2")):
            result = broker.infer(provider, model, self.request)
            self.assertEqual(result.status, InferenceStatus.PROVIDER_NOT_APPROVED)
        self.assertEqual(self.adapter.requests, [])

    def test_provider_can_be_replaced_and_allowlist_is_copied(self):
        broker = self.broker()
        replacement = FixtureProvider("new")
        self.approved["fixture"] = ApprovedProvider("example-v1", replacement)
        self.assertEqual(self.infer(broker).output.text, "ok")
        self.assertEqual(self.infer(self.broker()).output.text, "new")

    def test_rejects_invalid_and_oversized_requests_before_reservation(self):
        broker = self.broker()
        invalid = [
            SyntheticRequest("", 4),
            SyntheticRequest("é" * 16, 4),
            SyntheticRequest("\ud800", 4),
            SyntheticRequest("fixture", True),
            SyntheticRequest("fixture", 11),
            SyntheticRequest("fixture", 0),
            "primitive",
        ]
        for request in invalid:
            with self.subTest(request_type=type(request)):
                self.assertEqual(self.infer(broker, request).status, InferenceStatus.INVALID_REQUEST)
        self.assertEqual(broker.usage, InferenceUsage())
        self.assertEqual(self.adapter.requests, [])

    def test_each_aggregate_budget_is_enforced_before_provider(self):
        for limits in (
            InferenceLimits(1, 30, 10, 12, 6),
            InferenceLimits(3, 30, 10, 7, 6),
            InferenceLimits(3, 30, 10, 12, 3),
        ):
            with self.subTest(limits=limits):
                self.adapter.requests.clear()
                broker = self.broker(limits)
                self.assertEqual(self.infer(broker).status, InferenceStatus.COMPLETE)
                self.assertEqual(self.infer(broker).status, InferenceStatus.BUDGET_EXHAUSTED)
                self.assertEqual(len(self.adapter.requests), 1)
                self.assertEqual(broker.usage, InferenceUsage(1, 4, 2))

    def test_failures_and_oversized_outputs_keep_the_reserved_budget(self):
        broker = self.broker()
        self.adapter.fail = True
        failure = self.infer(broker)
        self.assertEqual(failure.status, InferenceStatus.PROVIDER_FAILED)
        self.assertNotIn(self.request.text, repr(failure))
        self.adapter.fail = False
        self.adapter.output = "ééé"
        invalid = self.infer(broker)
        self.assertEqual(invalid.status, InferenceStatus.INVALID_OUTPUT)
        self.assertIsNone(invalid.output)
        self.assertEqual(broker.usage, InferenceUsage(2, 8, 4))

    def test_invalid_provider_result_is_rejected(self):
        class WrongProvider:
            def infer(self, request):
                return request.text

        self.approved["fixture"] = ApprovedProvider("example-v1", WrongProvider())
        self.assertEqual(self.infer(self.broker()).status, InferenceStatus.INVALID_OUTPUT)

    def test_concurrent_calls_share_one_budget(self):
        broker = self.broker()
        with ThreadPoolExecutor(max_workers=8) as executor:
            statuses = list(executor.map(lambda _: self.infer(broker).status, range(24)))
        self.assertEqual(statuses.count(InferenceStatus.COMPLETE), 3)
        self.assertEqual(statuses.count(InferenceStatus.BUDGET_EXHAUSTED), 21)
        self.assertEqual(broker.usage, InferenceUsage(3, 12, 6))
        self.assertEqual(len(self.adapter.requests), 3)

    def test_payloads_are_excluded_from_repr(self):
        self.adapter.output = "fixture output"
        request = SyntheticRequest("fixture input", 20)
        broker = self.broker(InferenceLimits(1, 30, 20, 20, 2))
        result = self.infer(broker, request)
        self.assertEqual(result.output.text, "fixture output")
        self.assertNotIn("fixture input", repr(request))
        self.assertNotIn("fixture output", repr(result.output))
        self.assertNotIn("fixture output", repr(result))

    def test_configuration_rejects_negative_and_noninteger_limits(self):
        with self.assertRaises(ValueError):
            InferenceLimits(-1, 10, 10, 10, 0)
        with self.assertRaises(ValueError):
            InferenceLimits(1, 10, 10, 10, 1.5)
        with self.assertRaises(ValueError):
            ApprovedProvider("example-v1", self.adapter, False)

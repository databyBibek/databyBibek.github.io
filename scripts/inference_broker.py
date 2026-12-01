"""Bounded, process-local broker for synthetic inference experiments."""

import re
from dataclasses import dataclass, field
from enum import Enum
from threading import Lock
from types import MappingProxyType
from typing import Mapping, Protocol


_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")


@dataclass(frozen=True, repr=False)
class SyntheticRequest:
    text: str
    max_output_bytes: int


@dataclass(frozen=True, repr=False)
class ProviderOutput:
    text: str


class InferenceProvider(Protocol):
    def infer(self, request: SyntheticRequest) -> ProviderOutput:
        """Run the injected synthetic fixture provider with the stated output limit."""
        ...


@dataclass(frozen=True)
class ApprovedProvider:
    model_id: str
    adapter: InferenceProvider = field(repr=False)
    cost_units_per_call: int = 0

    def __post_init__(self):
        if not _valid_identifier(self.model_id):
            raise ValueError("Invalid model identifier")
        if type(self.cost_units_per_call) is not int or self.cost_units_per_call < 0:
            raise ValueError("Invalid synthetic cost allowance")


@dataclass(frozen=True)
class InferenceLimits:
    max_requests: int
    max_input_bytes: int
    max_output_bytes: int
    total_output_bytes: int
    total_cost_units: int

    def __post_init__(self):
        limits = (
            self.max_requests,
            self.max_input_bytes,
            self.max_output_bytes,
            self.total_output_bytes,
            self.total_cost_units,
        )
        if any(type(limit) is not int or limit < 0 for limit in limits):
            raise ValueError("Inference limits must be nonnegative integers")


class InferenceStatus(str, Enum):
    COMPLETE = "complete"
    DISABLED = "disabled"
    PROVIDER_NOT_APPROVED = "provider_not_approved"
    INVALID_REQUEST = "invalid_request"
    BUDGET_EXHAUSTED = "budget_exhausted"
    PROVIDER_FAILED = "provider_failed"
    INVALID_OUTPUT = "invalid_output"


@dataclass(frozen=True)
class InferenceResult:
    status: InferenceStatus
    output: ProviderOutput | None = field(default=None, repr=False)


@dataclass(frozen=True)
class InferenceUsage:
    requests: int = 0
    reserved_output_bytes: int = 0
    reserved_cost_units: int = 0


def _valid_identifier(value: str) -> bool:
    return type(value) is str and _IDENTIFIER.fullmatch(value) is not None


def _fits_utf8(text: str, size: int) -> bool:
    if type(text) is not str or not text or len(text) > size:
        return False
    try:
        return len(text.encode("utf-8")) <= size
    except UnicodeError:
        return False


class InferenceBroker:
    """Reserve a fixed, caller-defined allowance before invoking an approved adapter."""

    def __init__(
        self,
        limits: InferenceLimits,
        providers: Mapping[str, ApprovedProvider],
        *,
        enabled: bool = False,
    ):
        if any(not _valid_identifier(provider_id) for provider_id in providers):
            raise ValueError("Invalid provider identifier")
        self._limits = limits
        self._providers = MappingProxyType(dict(providers))
        self._enabled = enabled is True
        self._usage = InferenceUsage()
        self._lock = Lock()

    @property
    def usage(self) -> InferenceUsage:
        with self._lock:
            return self._usage

    def infer(
        self, provider_id: str, model_id: str, request: SyntheticRequest
    ) -> InferenceResult:
        if not self._enabled:
            return InferenceResult(InferenceStatus.DISABLED)

        provider = self._providers.get(provider_id) if _valid_identifier(provider_id) else None
        if provider is None or not _valid_identifier(model_id) or model_id != provider.model_id:
            return InferenceResult(InferenceStatus.PROVIDER_NOT_APPROVED)

        if (
            type(request) is not SyntheticRequest
            or type(request.max_output_bytes) is not int
            or not 0 < request.max_output_bytes <= self._limits.max_output_bytes
            or not _fits_utf8(request.text, self._limits.max_input_bytes)
        ):
            return InferenceResult(InferenceStatus.INVALID_REQUEST)

        with self._lock:
            next_usage = InferenceUsage(
                self._usage.requests + 1,
                self._usage.reserved_output_bytes + request.max_output_bytes,
                self._usage.reserved_cost_units + provider.cost_units_per_call,
            )
            if (
                next_usage.requests > self._limits.max_requests
                or next_usage.reserved_output_bytes > self._limits.total_output_bytes
                or next_usage.reserved_cost_units > self._limits.total_cost_units
            ):
                return InferenceResult(InferenceStatus.BUDGET_EXHAUSTED)
            self._usage = next_usage

        try:
            output = provider.adapter.infer(request)
        except Exception:
            return InferenceResult(InferenceStatus.PROVIDER_FAILED)
        if type(output) is not ProviderOutput or not _fits_utf8(output.text, request.max_output_bytes):
            return InferenceResult(InferenceStatus.INVALID_OUTPUT)
        return InferenceResult(InferenceStatus.COMPLETE, output)

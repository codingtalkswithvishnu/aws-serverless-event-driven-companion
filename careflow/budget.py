"""Invocation-local admission checks; socket settings are not an absolute deadline."""
from botocore.config import Config


class BudgetExhausted(RuntimeError):
    pass


def sdk_config():
    return Config(connect_timeout=1, read_timeout=2, retries={"total_max_attempts": 2, "mode": "standard"})


def require_time(remaining_ms, reserve_ms=7500):
    if remaining_ms is not None and remaining_ms() < reserve_ms:
        raise BudgetExhausted("insufficient invocation budget for another operation")


class BudgetedClient:
    def __init__(self, client, remaining_ms):
        self.client, self.remaining_ms = client, remaining_ms

    def __getattr__(self, name):
        value = getattr(self.client, name)
        if name not in {"get_object", "get_item", "transact_write_items", "put_events", "send_message"}:
            return value
        def invoke(**kwargs):
            require_time(self.remaining_ms)
            return value(**kwargs)
        return invoke

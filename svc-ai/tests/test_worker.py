
import importlib
import os
from unittest.mock import MagicMock, patch


def test_worker_main_starts_consumer():
    with patch.dict(
        os.environ,
        {"REDIS_URL": "redis://localhost:6379/0"},
    ):
        worker = importlib.import_module("worker")

    redis_client = MagicMock()
    registry = MagicMock()
    consumer = MagicMock()

    with (
        patch.object(worker, "redis_client", redis_client),
        patch.object(
            worker,
            "HandlerRegistry",
            return_value=registry,
        ) as registry_class,
        patch.object(
            worker,
            "EventConsumer",
            return_value=consumer,
        ) as consumer_class,
    ):
        worker.main()

    registry_class.assert_called_once_with()

    consumer_class.assert_called_once_with(
        redis_client=redis_client,
        handler=registry.dispatch,
    )

    consumer.run.assert_called_once()

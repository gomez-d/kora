import logging

from app.clients.redis_client import redis_client
from app.messaging.consumer import EventConsumer
from app.messaging.handlers import HandlerRegistry


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

logger = logging.getLogger(__name__)


def main():
    logger.info("Starting AI event worker.")

    registry = HandlerRegistry()

    consumer = EventConsumer(
        redis_client=redis_client,
        handler=registry.dispatch,
    )

    consumer.run()


if __name__ == "__main__":
    main()

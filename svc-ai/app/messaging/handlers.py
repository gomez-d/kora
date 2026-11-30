
class HandlerRegistry:
    def __init__(self):
        self._handlers = {}

    def register(self, operation, handler):
        if not isinstance(operation, str) or not operation.strip():
            raise ValueError("Operation must be a non-empty string.")

        if not callable(handler):
            raise TypeError("Handler must be callable.")

        if operation in self._handlers:
            raise ValueError(
                f"Handler already registered for operation: {operation}."
            )

        self._handlers[operation] = handler

    def get_handler(self, operation):
        handler = self._handlers.get(operation)

        if handler is None:
            raise HandlerNotRegisteredError(
                f"No handler registered for operation: {operation}."
            )

        return handler

    def dispatch(self, event):
        operation = event["data"]["operation"]
        handler = self.get_handler(operation)

        return handler(event)


class HandlerNotRegisteredError(Exception):
    pass

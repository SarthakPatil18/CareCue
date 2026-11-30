import logging

from app.config import Settings


class BoundedMessageFilter(logging.Filter):
    """Backstop so a logging mistake cannot dump a full transcript."""

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        if len(message) > 400:
            record.msg = message[:180] + " [truncated]"
            record.args = ()
        return True


def configure_logging(settings: Settings) -> None:
    level = getattr(logging, settings.log_level.upper(), logging.INFO)
    handler = logging.StreamHandler()
    handler.addFilter(BoundedMessageFilter())
    logging.basicConfig(
        level=level,
        handlers=[handler],
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        force=True,
    )
    # SQL text can include bound transcript parameters. Keep it out of logs.
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
    logging.getLogger("saathnote").setLevel(level)

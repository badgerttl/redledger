"""Keep URL query credentials and authorization codes out of access logs."""
import logging


class RedactQueryStrings(logging.Filter):
    def filter(self, record):
        if isinstance(record.args, tuple) and len(record.args) == 5:
            client, method, target, version, status = record.args
            if isinstance(target, str):
                target = target.split('?', 1)[0]
            record.args = (client, method, target, version, status)
        return True


def configure_private_logging():
    logging.getLogger('uvicorn.access').addFilter(RedactQueryStrings())

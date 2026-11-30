from __future__ import annotations

import logging
import logging.handlers
import colorama
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import multiprocessing
    from typing import Optional
    from pathlib import Path

__all__ = ['LoggingConfig', 'config_main_logger', 'start_log_listener_thread']


@dataclass
class LoggingConfig:
    logger_name: str
    log_queue: multiprocessing.Queue
    log_level: int


def config_main_logger(config: LoggingConfig) -> None:
    """Should be run in each process of the app to configure its main logger."""
    import multiprocessing
    process_name = multiprocessing.current_process().name
    print(f"DEBUG: configure main logger in {process_name}", flush=True)

    logger = logging.getLogger(config.logger_name)
    logger.setLevel(config.log_level)
    logger.propagate = False
    for handler in logger.handlers.copy():
        logger.removeHandler(handler)
        handler.close()

    logger.addHandler(logging.handlers.QueueHandler(config.log_queue))


def start_log_listener_thread(
    log_queue: multiprocessing.Queue,
    log_level: int=logging.NOTSET,
    log_dir: Optional[Path]=None,
    terminal_logging: bool=True
) -> None:
    """Returns the thread which listens to the log from the other process of the
    app and which outputs them.
    """
    header_fmt = "%(asctime)s | %(levelname)-8s | %(processName)s | %(name)s"
    kwargs = dict(datefmt="%Y-%m-%d %H:%M:%S", style='%')

    handlers: list[logging.Handler] = []
    if log_dir is not None:
        handlers.append(build_file_handler(log_dir, header_fmt, **kwargs))
    if terminal_logging:
        handlers.append(build_terminal_handler(header_fmt, **kwargs))
    for h in handlers:
        h.setLevel(log_level)

    listener = logging.handlers.QueueListener(log_queue, *handlers, respect_handler_level=True)
    listener.start()


def build_file_handler(log_dir: Path, header_fmt: str, **formatter_kwargs) -> logging.handlers.RotatingFileHandler:
    log_dir.mkdir(parents=True, exist_ok=True)
    h = logging.handlers.RotatingFileHandler(
        log_dir.joinpath("logfile.log"),
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8"
    )
    h.setFormatter(logging.Formatter(
        f"{header_fmt} | %(message)s",
        **formatter_kwargs
    ))
    return h


def build_terminal_handler(header_fmt: str, **formatter_kwargs) -> logging.StreamHandler:
    h = logging.StreamHandler()
    h.setFormatter(logging.Formatter(
        f"%(header_color)s{header_fmt} |{colorama.Style.RESET_ALL} %(message)s",
        **formatter_kwargs
    ))
    h.addFilter(LogLevelColorizer())
    return h


class LogLevelColorizer(logging.Filter):
    level2ansi = {
        logging.DEBUG: colorama.Fore.CYAN + colorama.Style.BRIGHT,
        logging.INFO: colorama.Fore.GREEN + colorama.Style.BRIGHT,
        logging.WARNING: colorama.Fore.YELLOW + colorama.Style.BRIGHT,
        logging.ERROR: colorama.Fore.RED + colorama.Style.BRIGHT,
        logging.CRITICAL: colorama.Back.RED + colorama.Fore.WHITE + colorama.Style.BRIGHT
    }

    def filter(self, record: logging.LogRecord) -> bool:
        record.header_color = self.level2ansi.get(record.levelno, "")
        return True

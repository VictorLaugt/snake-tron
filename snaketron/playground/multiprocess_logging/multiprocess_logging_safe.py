from __future__ import annotations

import multiprocessing
import logging
import logging.handlers
import time
from pathlib import Path
import sys


LOG_FILE = Path(__file__).parent.joinpath("logfile.log")
LOG_FILE.write_bytes(b"")


def debug_print(value, *args, **kwargs):
    process_name = multiprocessing.current_process().name
    print(f"DEBUG PRINT [{process_name}]: {value}", *args, **kwargs, flush=True)


def infinite_loop(loop_identifier, time_step):
    logger = logging.getLogger()

    debug_print(f"starting infinite loop {loop_identifier}")
    logger.info("starting infinite loop %d", loop_identifier)
    step = 0
    while True:
        debug_print(f"infinite loop {loop_identifier}: {step=}")
        logger.info("infinite loop %d: step=%d", loop_identifier, step)
        time.sleep(time_step)
        step += 1


def run_worker_process(loop_identifier, time_step, log_queue):
    setup_logger(log_queue, logging.DEBUG)
    infinite_loop(loop_identifier, time_step)


def setup_logger(log_queue, level=logging.DEBUG):
    debug_print("setup logger")
    logger = logging.getLogger()
    logger.setLevel(level)
    logger.propagate = False

    for handler in logger.handlers.copy():
        logger.removeHandler()
        handler.close()
    logger.addHandler(logging.handlers.QueueHandler(log_queue))


def build_logger_thread(log_queue, level, log_file=None, log_term=False):
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(processName)s | %(name)s | %(message)s",
        datefmt="%H:%M:%S",
        style="%"
    )

    log_handlers = []
    if log_file is not None:
        log_handlers.append(logging.FileHandler(log_file))
    if log_term:
        log_handlers.append(logging.StreamHandler(sys.stderr))

    for handler in log_handlers:
        handler.setLevel(level)
        handler.setFormatter(formatter)

    return logging.handlers.QueueListener(
        log_queue, *log_handlers, respect_handler_level=True
    )


def main():
    log_queue = multiprocessing.Queue()
    logger_thread = build_logger_thread(log_queue, logging.DEBUG, log_file=LOG_FILE, log_term=True)
    logger_thread.start()

    workers: list[multiprocessing.Process] = []
    for i in range(3):
        worker_process = multiprocessing.Process(
            name=f"WorkerProcess-{i}",
            target=run_worker_process,
            kwargs=dict(loop_identifier=i+1, time_step=2.**(-i-1), log_queue=log_queue)
        )
        workers.append(worker_process)

    for worker_process in workers:
        worker_process.start()

    try:
        setup_logger(log_queue, logging.DEBUG)
        infinite_loop(loop_identifier=0, time_step=1.)
    finally:
        for worker_process in workers:
            worker_process.kill()

    run_worker_process(0, .5)


if __name__ == '__main__':
    main()

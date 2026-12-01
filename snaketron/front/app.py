from __future__ import annotations

import json
from threading import Thread
from typing import TYPE_CHECKING
import logging

from kivy.app import App
from kivy.clock import mainthread
from kivy.core.window import Window
from kivy.lang import Builder
from kivy.utils import platform

from snaketron.events.abstract_pipe import AbstractEventSender
from snaketron.events.front2back_protocol import FrontendEvent
from snaketron.front.window import SnakeTronWindow
from snaketron.logging_config import *

if TYPE_CHECKING:
    from typing import Optional
    from pathlib import Path

    from snaketron.events.abstract_pipe import AbstractEventReceiver
    from snaketron.events.back2front_protocol import BackendEvent
    from snaketron.logging_config import LoggingConfig

__all__ = ['SnakeTronFrontend']

logger = logging.getLogger(__name__)


class LoggedFrontendEventSender(AbstractEventSender[FrontendEvent]):
    def __init__(self, event_sender: AbstractEventSender[FrontendEvent]) -> None:
        self.event_sender = event_sender

    def send(self, event: FrontendEvent) -> None:
        logger.info("sending event: %s", event)
        self.event_sender.send(event)


class SnakeTronFrontend(App):
    @log_exception(logger, logging.CRITICAL)
    def __init__(
        self,

        # event communication between backend and frontend
        event_receiver: AbstractEventReceiver[list[BackendEvent]],
        event_sender: AbstractEventSender[FrontendEvent],

        # frontend parameters
        time_step: float,
        ai_explanations: bool,
        layout_dir: Path,
        color_file: Path,
        input_sensitivity: float,

        # frontend logging
        logging_config: Optional[LoggingConfig]=None
    ) -> None:
        super().__init__()
        if logging_config is not None:
            config_main_logger(logging_config)

        self.event_receiver = event_receiver
        self.event_sender = LoggedFrontendEventSender(event_sender)

        self.time_step = time_step
        self.ai_explanations = ai_explanations
        self.layout_dir = layout_dir
        self.color_file = color_file
        self.input_sensitivity = input_sensitivity

        self.main_window: SnakeTronWindow = None
        self.event_receiver_thread = Thread(
            name="EventReceiverThread",
            target=self.event_receiver_loop,
            daemon=True
        )

    def build(self) -> SnakeTronWindow:
        for layout_file in self.layout_dir.rglob('*.kv'):
            Builder.load_file(str(layout_file))

        with self.color_file.open(mode='r') as fp:
            colors = json.load(fp)

        if platform in ('linux', 'win', 'macosx'):
            screen_width, screen_height = Window.system_size
            width, height = int(432/891 * screen_height), screen_height
            scale = screen_width / width
            if scale < 1:
                width, height = int(width * scale), int(height * scale)
            Window.size = (width, height)

        self.main_window = SnakeTronWindow()
        self.main_window.init_logic(
            self.event_sender,
            self.time_step,
            self.ai_explanations,
            colors,
            self.input_sensitivity
        )
        return self.main_window

    @log_exception(logger, logging.CRITICAL)
    def run(self) -> None:
        self.event_receiver_thread.start()
        super().run()

    @log_exception(logger, logging.CRITICAL)
    def event_receiver_loop(self) -> None:
        while True:
            logger.info("waiting for events ...")
            events = self.event_receiver.recv()
            self.process_backend_events(events)

    @mainthread
    def process_backend_events(self, events: list[BackendEvent]) -> None:
        for e in events:
            logger.info("handling event: %s", e)
            self.main_window.process_backend_event(e)

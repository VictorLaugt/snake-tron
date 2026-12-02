#Pydroid should import kivy
from __future__ import annotations

import multiprocessing
import pathlib
import logging
from typing import TYPE_CHECKING

# enables __main__.py to be executed as a script if SnakeTron is not installed
if __name__ == "__main__":
    from importlib.metadata import PackageNotFoundError, distribution
    try:
        distribution("SnakeTron")
    except PackageNotFoundError:
        import sys
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
        print(f"SnakeTron installation not found, running entry point as a script: {__file__}", flush=True, file=sys.stderr)

from snaketron.back.backend_process import run_backend_process
from snaketron.events.multiprocessing_pipe import MultiprocessEventPipe
from snaketron.front.app import SnakeTronFrontend
from snaketron.logging_config import build_log_listener_thread, LoggingConfig

if TYPE_CHECKING:
    from snaketron.events.back2front_protocol import BackendEvent
    from snaketron.events.front2back_protocol import FrontendEvent

"""
TODO:
 Priorité 1:
 - rendre dynamique le nombre d'agents dans le monde pour qu'il soit possible d'ajouter un nouveau joueur à la volée, par un appui fixe prolongé (réglable depuis le menu de pause)

Priorité 2:
 - essayer de faire des agents qui ignorent la latency pour le calcul de leurs chemins d'attaques, mais qui la respectent pour le calcul des chemins vers la nourriture
 - latency et caution variables grâce à une callback : dépendants de la taille du serpent, ou aléatoire

Priorité 3:
 - optimiser le path finding

IDÉE DE GAMEPLAY:
 - Dash utilisable au bout d'un certain nombre de nouriture mangée
 - Apparition aléatoire de zones carrées 3x3 qui forcent à changer de direction
"""

def main():
    app_name = "snaketron"
    app_dir = pathlib.Path(__file__).resolve().parent
    assert app_dir.name == app_name

    # Configures inter-process communication
    log_queue = multiprocessing.Queue()
    back2front_event_pipe: MultiprocessEventPipe[list[BackendEvent]] = MultiprocessEventPipe()
    front2back_event_pipe: MultiprocessEventPipe[FrontendEvent] = MultiprocessEventPipe()

    # Listens to the logs of each process and handles them
    log_listener_thread = build_log_listener_thread(
        log_queue=log_queue,
        log_dir=app_dir.joinpath("logs"),
        terminal_logging=True
    )
    log_listener_thread.start()
    log_level = logging.WARNING

    # Prepares the app frontend to run in the MainProcess
    frontend = SnakeTronFrontend(
        event_receiver=back2front_event_pipe.get_receiver(),
        event_sender=front2back_event_pipe.get_sender(),

        # FIXME: A partir d'un certain time_step, l'affichage initial de l'arène dans le frontend est extremement zoomé
        # time_step=0.15,
        time_step=0.2,
        # time_step=0.25,
        # time_step=0.3,
        # time_step=1.0,

        ai_explanations=False,
        layout_dir=app_dir.joinpath('front', 'kivy_layout', 'mobile'),
        color_file=app_dir.joinpath('front', 'color_scheme', 'dark.json'),
        input_sensitivity=1/100,

        logging_config=LoggingConfig(app_name, log_queue, log_level)
    )

    # Prepares the app backend to run in the BackendProcess
    backend_process = multiprocessing.Process(
        name="BackendProcess",
        kwargs=dict(
            # REFACTOR: remove arg `time_step`: the frontend should send a
            # SimulationSpeedUpdateRequest event in order to set the initial
            # time_step. The event shoud be sent only when the frontend is ready
            # for display
            time_step=frontend.time_step,
            event_sender=back2front_event_pipe.get_sender(),
            event_receiver=front2back_event_pipe.get_receiver(),

            n_snakes=4,
            n_players=1,
            respawn_cooldown=15,

            logging_config=LoggingConfig(app_name, log_queue, log_level)
        ),
        target=run_backend_process,
        daemon=True
    )

    # Runs the app
    backend_process.start()
    try:
        frontend.run()
    finally:
        backend_process.kill()
        log_listener_thread.stop()


if __name__ == "__main__":
    main()

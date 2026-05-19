import logging
import sys
import os


def _configure_utf8_console():
    """Force UTF-8 console output on Windows to avoid UnicodeEncodeError."""
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        if stream and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                # Keep runtime alive even if reconfigure is unsupported by host.
                pass


def setup_logging(log_level=logging.INFO):
    """Configure logging for the application."""
    _configure_utf8_console()

    # Create logs directory if it doesn't exist
    log_dir = "logs"
    if not os.path.exists(log_dir):
        os.makedirs(log_dir)

    logging.basicConfig(
        level=log_level,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(os.path.join(log_dir, "app.log"), encoding="utf-8")
        ]
    )
    logging.info("Logging initialized.")

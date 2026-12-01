import logging
import os
import sys

# Define standard formats
CONSOLE_FORMAT = "%(message)s"
FILE_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"

class CallbackHandler(logging.Handler):
    """Custom logging handler to forward logs to a callback function (e.g. GUI log panel)."""
    def __init__(self, callback) -> None:
        super().__init__()
        self.callback = callback

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = self.format(record)
            self.callback(msg)
        except Exception:
            self.handleError(record)

def setup_logger(log_dir: str = ".") -> logging.Logger:
    """Sets up the custom dual logger for console progress and file logs."""
    logger = logging.getLogger("Extractor")
    logger.setLevel(logging.DEBUG)
    
    # Avoid adding duplicate handlers if configured again
    # Clear existing handlers except our callback handler if it was added
    existing_callback = None
    for h in list(logger.handlers):
        if isinstance(h, CallbackHandler):
            existing_callback = h
        logger.removeHandler(h)
        
    # Create console handler (Level: INFO) for clean user-facing logging
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_formatter = logging.Formatter(CONSOLE_FORMAT)
    console_handler.setFormatter(console_formatter)
    logger.addHandler(console_handler)
    
    # Create file handler (Level: DEBUG) for detailed logging
    log_path = os.path.join(log_dir, "extraction.log")
    try:
        file_handler = logging.FileHandler(log_path, encoding="utf-8")
        file_handler.setLevel(logging.DEBUG)
        file_formatter = logging.Formatter(FILE_FORMAT, datefmt="%Y-%m-%d %H:%M:%S")
        file_handler.setFormatter(file_formatter)
        logger.addHandler(file_handler)
    except Exception as e:
        print(f"Warning: Failed to initialize file logger at {log_path}: {e}")
        
    if existing_callback:
        logger.addHandler(existing_callback)
        
    return logger

def set_log_callback(callback) -> None:
    """Installs or replaces a log callback handler."""
    logger = logging.getLogger("Extractor")
    
    # Remove any existing CallbackHandler
    for h in list(logger.handlers):
        if isinstance(h, CallbackHandler):
            logger.removeHandler(h)
            
    if callback:
        handler = CallbackHandler(callback)
        handler.setLevel(logging.INFO)
        handler.setFormatter(logging.Formatter(CONSOLE_FORMAT))
        logger.addHandler(handler)

# Get default module-level logger
logger = logging.getLogger("Extractor")

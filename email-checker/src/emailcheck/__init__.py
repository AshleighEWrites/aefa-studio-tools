"""A quality check for outgoing studio email against your own style rules."""

from emailcheck.checker import Config, Email, Result, check_email, check_batch, load_config

__all__ = ["Config", "Email", "Result", "check_email", "check_batch", "load_config"]
__version__ = "1.0.0"

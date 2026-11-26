"""After-Hours Receptionist: conversation logic with no voice dependencies."""
from .logic import Receptionist, load_rules, load_sample_config

__all__ = ["Receptionist", "load_rules", "load_sample_config"]

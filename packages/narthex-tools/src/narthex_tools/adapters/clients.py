"""Public facade for the framework-independent client generators."""

from narthex_tools.adapters.clientgen import EMITTERS, FILENAMES, Generated, generate

__all__ = ["EMITTERS", "FILENAMES", "Generated", "generate"]

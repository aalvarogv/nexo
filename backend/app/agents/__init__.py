# Importing built-in agents registers them (see app.agents.core.registry)
# as a side effect of each package's own __init__.
from app.agents import meteo as _meteo  # noqa: F401

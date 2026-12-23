# Importing built-in agents registers them (see app.agents.core.registry)
# as a side effect of each package's own __init__.
from app.agents import baymax as _baymax  # noqa: F401
from app.agents import centinela as _centinela  # noqa: F401
from app.agents import florentino as _florentino  # noqa: F401
from app.agents import meteo as _meteo  # noqa: F401
from app.agents import mourinho as _mourinho  # noqa: F401
from app.agents import pat as _pat  # noqa: F401

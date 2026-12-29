"""Job source of the LoomLoom video runs (engine "loomloom-video"): a project when it finishes.

The runs are made in app/studio/classic/loomloom.py; this file only exposes the adapter the registry imports.
"""

from app.studio.classic.loomloom import ENGINE, outputs_of, parse_line
from app.studio.engines.background import BackgroundSource

SOURCE = BackgroundSource(ENGINE, "Clip LoomLoom", parser=parse_line, outputs=outputs_of, makes_video=True)

"""Creative Engine read side for the Studio: storyboards, finished films and their reports.

Writing (build, topic request, series) goes through the background job adapters and is not
here yet. Every path comes from the engine's own folders: a client never names a file path,
only an opaque storyboard id that is checked against the allowed folders again on each call.
"""

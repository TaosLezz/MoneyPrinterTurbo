"""Work that outlives the page: one process per folder, followed through its log.

The functions live in app/studio/engines/creative_jobs.py (shared with the Studio API).
"""

import time
from pathlib import Path

import streamlit as st

from app.studio.engines.creative_jobs import (  # noqa: F401  (re-exported for the legacy UI)
    ROOT, STAGES, _lines, _stage, last_line, launch, progress, running, stop,
)


@st.fragment(run_every="3s")
def _follow(folder: Path, doing: str, key: str):
    if not running(folder):
        st.rerun()  # the whole page: buttons and results change with it
    st.info(f"{doing} · {progress(folder)}")
    if st.button("Dừng", key=key):
        stop(folder)
        time.sleep(1)
        st.rerun()


def follow(folder: Path, doing: str, key: str):
    """Progress that refreshes by itself, and a way to stop."""
    _follow(folder, doing, key)

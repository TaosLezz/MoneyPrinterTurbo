"""Voice Trend Agent: the list of recap videos, their states, and the background jobs that move them on.

The steps themselves (YouTube scan, excerpt, separation, A/B evaluation, saving a voice) live in
``vn.trends`` and are shared with the Streamlit page. This package adds the rights checks, the GPU
gate, the stage and outcome files that the screen reads, and the duplicate-click protection.
"""

"""Access mode for the public Streamlit deployment."""

from os import environ

PUBLIC_READ_ONLY = environ.get("GARMIN_PUBLIC_READ_ONLY") == "1"

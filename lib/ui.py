"""
Shared Streamlit UI fragments used across pages.
"""

import streamlit as st

from lib.access import PUBLIC_READ_ONLY
from lib.cache import sync_all_users
from lib.garmin import get_connected_users


def render_sync_button(label: str = "🔄 Sync now") -> None:
    """Sync button for all connected users. Reruns the page after syncing."""
    if PUBLIC_READ_ONLY:
        return
    connected = get_connected_users()
    if not connected:
        return

    if st.button(label, use_container_width=True):
        with st.spinner("Fetching activities from Garmin..."):
            results = sync_all_users(connected)
        for r in results:
            if "error" in r:
                st.error(f"❌ {r['user'].title()}: {r['error']}")
            else:
                st.success(
                    f"✅ {r['display_name']}: {r['new']} new — {r['cached']} total"
                )
        st.rerun()

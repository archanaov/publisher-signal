"""Community Cloud entry point: temporary public Analyze and private workspace."""
from hashlib import pbkdf2_hmac
from hmac import compare_digest
from pathlib import Path
import runpy
import os
import time

import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError

def access_config():
    try:
        value = st.secrets["PUBLISHER_SIGNAL_ACCESS"]
        salt_str, hash_str = value.split(":", 1)
        salt, digest = bytes.fromhex(salt_str), bytes.fromhex(hash_str)
    except (StreamlitSecretNotFoundError, KeyError, ValueError, TypeError, AttributeError):
        return None
    return (salt, digest) if len(salt) == 16 and len(digest) == 32 else None

def run():
    config = access_config()
    public_qa = os.environ.get("PUBLISHER_SIGNAL_PUBLIC_QA", "1") == "1"
    authenticated = bool(config and
        st.session_state.get("_signal_verified") == config[1].hex() and
        time.time() < st.session_state.get("_signal_expires", 0))
    if authenticated:
        if st.sidebar.button("Sign out"):
            st.session_state.clear()
            st.rerun()
        runpy.run_path(str(Path(__file__).with_name("app.py")), run_name="__main__")
        return

    # An expired or invalid private session must never render its cached
    # results, form inputs, or other data into the public QA interface.
    if "_signal_verified" in st.session_state or "_signal_expires" in st.session_state:
        st.session_state.clear()

    if not public_qa:
        st.title("Publisher Signal")
        st.caption("Enter the app passphrase to open your research workspace.")

    if not config:
        st.sidebar.info("Private workspace access is not configured.")
        if not public_qa:
            st.stop()
    else:
        salt, digest = config
        with st.sidebar.form("publisher_signal_access", clear_on_submit=True):
            st.caption("Private workspace (Scout, bookmarks and AppGoblin)")
            password = st.text_input("App passphrase", type="password", max_chars=128)
            if st.form_submit_button("Unlock"):
                if time.monotonic() < st.session_state.get("_signal_retry", 0):
                    st.error("Please wait a few seconds before trying again.")
                elif compare_digest(pbkdf2_hmac("sha256", password.encode(), salt, 600_000), digest):
                    st.session_state.clear()
                    st.session_state["_signal_verified"] = digest.hex()
                    st.session_state["_signal_expires"] = time.time() + 8*60*60
                    st.rerun()
                else:
                    st.session_state["_signal_retry"] = time.monotonic() + 3
                    st.error("That passphrase did not match.")

    if public_qa:
        runpy.run_path(str(Path(__file__).with_name("app.py")), run_name="__main__", init_globals={"_PUBLIC_QA":True})

run()

"""Load the model once and keep it in memory while the app runs."""
import streamlit as st

from .predictor import Predictor


@st.cache_resource(show_spinner="Loading the trained model ...")
def load_predictor():
    return Predictor()     # raises ModelNotReady with a clear instruction if files are missing

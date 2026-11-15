"""Shared user-facing text for model outputs."""

#: Shown on every recommendation. Safety is a basic discontinuity check and the
#: confidence/explanation/simulation layers do not exist in this build, so the
#: output must never be mistaken for validated clinical advice.
UNSAFE_NOTE = (
    "Model-based recommendation. Safety is a basic level-jump check, not clinical "
    "validation. Confidence, explanation, and simulation layers are not implemented "
    "in this build."
)

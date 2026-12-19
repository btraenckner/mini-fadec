"""GUI-independent design tokens shared with headless Matplotlib exports."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Theme:
    background: str = "#111413"
    surface: str = "#191D1B"
    raised: str = "#232925"
    border: str = "#353D38"
    edge: str = "#49534D"
    text: str = "#E9EBE4"
    secondary: str = "#B1B9B2"
    muted: str = "#98A39C"
    accent: str = "#C4D7B3"
    selected: str = "#303D35"
    success: str = "#88D1A2"
    warning: str = "#E8BC79"
    error: str = "#F18E88"
    info: str = "#94BDE3"
    focus: str = "#BAD5FF"
    disabled: str = "#7F8982"
    plot: str = "#141816"
    comparison: str = "#D2A9DC"
    # Logical pixels. Qt applies the screen density scale.
    unit: int = 4
    inset: int = 12
    gutter: int = 16
    radius: int = 4
    control: int = 32
    row: int = 34
    sidebar: int = 208
    body: int = 13
    small: int = 12
    caption: int = 11
    heading: int = 20
    strong: int = 600
    sans: str = "Helvetica Neue"
    mono: str = "Menlo"

    @property
    def series(self):
        return (
            self.accent,
            self.info,
            self.warning,
            self.comparison,
            self.success,
            self.error,
        )


T = Theme()

# Each state has both a readable name and a distinct Material glyph.
STATUS = {
    "PASS": (T.success, "check-circle-outline"),
    "VALID": (T.success, "check-circle-outline"),
    "COMPLETED": (T.secondary, "flag-checkered"),
    "FAIL": (T.error, "close-circle-outline"),
    "FAULT": (T.error, "alert-octagon-outline"),
    "INVALID": (T.error, "alert-circle-outline"),
    "CRITICAL": (T.error, "alert-octagon-outline"),
    "ERROR": (T.error, "alert-octagon-outline"),
    "INCOMPLETE": (T.warning, "circle-half-full"),
    "SUSPECT": (T.warning, "alert-outline"),
    "PAUSED": (T.muted, "pause-circle-outline"),
    "WARNING": (T.warning, "alert-outline"),
    "NOT_EVALUATED": (T.warning, "help-circle-outline"),
    "CANCELLED": (T.warning, "cancel"),
    "CANCELLING": (T.warning, "timer-sand"),
    "TIMED_OUT": (T.warning, "timer-alert-outline"),
    "FAILED": (T.error, "alert-circle-outline"),
    "RUNNING": (T.info, "play-circle-outline"),
    "NOT_APPLICABLE": (T.muted, "minus-circle-outline"),
    "NOT_RUN": (T.muted, "circle-outline"),
}

# Color, dash sequence in typographic points.
ROLES = {
    "truth": (T.accent, ()),
    "measured": (T.info, (1, 2)),
    "validated": (T.warning, (5, 2)),
    "target": (T.comparison, (8, 3, 1, 3)),
    "threshold": (T.error, (4, 3)),
    "applied": (T.success, ()),
    "requested": (T.info, (6, 3)),
    "compared": (T.comparison, (7, 3)),
}


def signal_role(name: str) -> str:
    """Map numeric CSV columns to the same trace styles as live channels."""
    if name.startswith("measured_"):
        return "measured"
    if name.startswith("validated_"):
        return "validated"
    if name in ("speed_setpoint_rpm", "egt_intervention_temperature_c"):
        return "target"
    if name == "allowed_fuel_command":
        return "applied"
    if name == "requested_fuel_command":
        return "requested"
    if "limit" in name or "maximum" in name or "minimum" in name:
        return "threshold"
    return "truth"


def plot_style(figure, *, stacked=True):
    """Style only this figure. Leave global pyplot defaults untouched."""
    figure.set_facecolor(T.background)
    if stacked:
        count = len(figure.axes)
        figure.set_size_inches(
            max(12, figure.get_figwidth()),
            max(2.4 * count + 0.8, figure.get_figheight()),
        )
    for text in figure.texts:
        text.set_color(T.text)
    for ax in figure.axes:
        ax.set_facecolor(T.plot)
        ax.tick_params(colors=T.secondary, labelsize=9)
        for label in (ax.xaxis.label, ax.yaxis.label, ax.title):
            label.set_color(T.text)
        ax.xaxis.get_offset_text().set_color(T.secondary)
        ax.yaxis.get_offset_text().set_color(T.secondary)
        for annotation in ax.texts:
            annotation.set_color(T.secondary)
        for spine in ax.spines.values():
            spine.set_color(T.border)
        for line in [*ax.get_xgridlines(), *ax.get_ygridlines()]:
            line.set_color(T.edge)
            line.set_alpha(0.5)
        for i, line in enumerate(ax.lines):
            name = line.get_label().lower()
            if name.startswith("_child") and line.get_color() == T.error:
                continue
            role = next(
                (
                    role
                    for prefix, role in (
                        ("true", "truth"),
                        ("raw", "measured"),
                        ("measured", "measured"),
                        ("validated", "validated"),
                        ("setpoint", "target"),
                        ("requested", "requested"),
                        ("allowed", "applied"),
                        ("final", "applied"),
                        ("protected", "applied"),
                        ("limit", "threshold"),
                        ("intervention", "target"),
                    )
                    if name.startswith(prefix)
                ),
                None,
            )
            if role:
                color, dashes = ROLES[role]
                line.set_color(color)
                if dashes:
                    line.set_dashes(dashes)
            elif line.get_color() not in (*T.series, T.error):
                line.set_color(T.series[i % len(T.series)])
        legend = ax.get_legend()
        if legend:
            if stacked:
                legend = ax.legend(
                    loc="center left",
                    bbox_to_anchor=(1.01, 0.5),
                    frameon=False,
                    fontsize=9,
                )
            legend.get_frame().set_facecolor(T.surface)
            legend.get_frame().set_edgecolor(T.border)
            for label in legend.get_texts():
                label.set_color(T.text)
    return figure

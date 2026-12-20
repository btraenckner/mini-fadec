"""Linked PyQtGraph panels with inspection of native samples."""

from pathlib import Path

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QFileDialog, QWidget

from simulation.paths import data_root
from simulation.ui.design import ROLES, T
from simulation.ui.theme import font
from simulation.ui.widgets import label, layout


def pen(role, comparison=False):
    color, dash = ROLES["compared" if comparison else role]
    p = pg.mkPen(color, width=1.6)
    if dash:
        p.setDashPattern(dash)
    return p


class Charts(QWidget):
    def __init__(self):
        super().__init__()
        self.box = layout(self, gap=T.unit)
        self.cursor = label("", "mono")
        self.cursor.setMinimumHeight(T.control)
        self.box.addWidget(self.cursor)
        self.plots = []
        self.lines = {}
        self.markers = []
        self.guides = []
        self.tracking = True
        self.reset_cursor()

    def reset_cursor(self):
        for guide in self.guides:
            guide.hide()
        self.cursor.setToolTip("")
        self.cursor.setText(
            "Move over a trace for sample values  ·  Select a legend symbol to hide its line"
        )

    def clear(self):
        for plot in self.plots:
            self.box.removeWidget(plot)
            plot.close()
            plot.deleteLater()
        self.plots.clear()
        self.lines.clear()
        self.guides.clear()
        self.markers.clear()
        self.reset_cursor()

    def add(self, title, units, last=False, axis="Simulation time [s]"):
        plot = pg.PlotWidget(background=T.plot)
        plot.setMinimumHeight(T.control * (4 if last else 3) + T.inset)
        plot.setAccessibleName(title)
        plot.setToolTip(
            "Wheel to zoom, drag to pan, click legend symbols to toggle lines"
        )
        plot.showGrid(x=True, y=True, alpha=0.16)
        plot.getPlotItem().setMenuEnabled(False)
        plot.setLabel("left", title, color=T.secondary, **{"font-size": f"{T.small}px"})
        plot.getAxis("left").setWidth(T.control * 3)
        plot.getAxis("left").setTickDensity(0.8)
        for side in ("left", "bottom"):
            a = plot.getAxis(side)
            a.setTickFont(font(True, T.caption))
            a.setPen(T.edge)
            a.setTextPen(T.muted)
            a.enableAutoSIPrefix(False)
        plot.getAxis("left").setLabel(text=title, units=units)
        if last:
            plot.setLabel("bottom", axis, color=T.secondary)
        else:
            plot.getAxis("bottom").setStyle(showValues=False)
            plot.getAxis("bottom").setHeight(T.unit)
        if self.plots:
            plot.setXLink(self.plots[0])
        plot.getViewBox().sigRangeChangedManually.connect(self._stop_follow)
        plot.addLegend(
            offset=None,
            labelTextColor=T.text,
            labelTextSize=f"{T.small}px",
            colCount=5,
            horSpacing=T.inset,
            brush=pg.mkBrush(T.plot + "DC"),
        )
        # Place the legend in its own row. It cannot cover a signal peak.
        item = plot.getPlotItem()
        legend = item.legend
        legend.layout.setContentsMargins(T.unit, 0, T.unit, 0)
        item.layout.removeItem(item.titleLabel)
        legend.setParentItem(item)
        item.layout.addItem(legend, 0, 1)
        item.layout.setRowFixedHeight(0, T.control)
        item.layout.setAlignment(legend, Qt.AlignLeft | Qt.AlignVCenter)
        cursor = pg.InfiniteLine(
            angle=90, movable=False, pen=pg.mkPen(T.secondary, style=Qt.DotLine)
        )
        cursor.hide()
        plot.addItem(cursor, ignoreBounds=True)
        self.guides.append(cursor)
        plot.scene().sigMouseMoved.connect(lambda pos: self.inspect(plot, pos))
        self.box.insertWidget(len(self.plots), plot, 1)
        self.plots.append(plot)
        return plot

    def resizeEvent(self, event):
        super().resizeEvent(event)
        for plot in self.plots:
            self.fit_legend(plot)

    def fit_legend(self, plot):
        item = plot.getPlotItem()
        legend = item.legend
        if not legend.items:
            return
        max_width = max(label.minimumWidth() for _, label in legend.items)
        capacity = max(
            1, int((self.width() - T.control * 3) / (max_width + T.control + T.inset))
        )
        columns = min(len(legend.items), capacity)
        legend.setColumnCount(columns)
        for i in range(columns):
            legend.layout.setColumnFixedWidth(2 * i, T.unit * 6)
            legend.layout.setColumnSpacing(2 * i, T.unit)
        rows = (len(legend.items) + columns - 1) // columns
        item.layout.setRowFixedHeight(0, T.unit * 6 * rows + T.unit)

    def _stop_follow(self, *_):
        self.tracking = False

    def trace(self, plot, key, name, role, compared=False):
        line = plot.plot(name=name, pen=pen(role, compared), connect="finite")
        self.lines[key] = (line, plot, name)
        return line

    def marker(self, plot, x, message, failed=False):
        item = pg.InfiniteLine(
            pos=x,
            angle=90,
            movable=False,
            pen=pg.mkPen(T.error if failed else T.muted, style=Qt.DotLine),
        )
        item.setToolTip(message)
        plot.addItem(item, ignoreBounds=True)
        self.markers.append((plot, item))

    def remove_markers(self):
        for plot, marker in self.markers:
            plot.removeItem(marker)
        self.markers.clear()

    def window(self, plot, left, right):
        color = QColor(T.info)
        color.setAlpha(23)
        band = pg.LinearRegionItem(
            values=(left, right), movable=False, brush=color, pen=pg.mkPen(T.edge)
        )
        band.setZValue(-5)
        plot.addItem(band, ignoreBounds=True)

    def inspect(self, plot, pos):
        if plot not in self.plots or not plot.sceneBoundingRect().contains(pos):
            return
        x = plot.getViewBox().mapSceneToView(pos).x()
        for guide in self.guides:
            guide.setValue(x)
            guide.show()
        readings = []
        for line, parent, name in self.lines.values():
            if parent != plot or not line.isVisible():
                continue
            xs, ys = line.getData()
            if xs is None or not len(xs):
                continue
            mask = np.isfinite(xs)
            if not mask.any() or not xs[mask][0] <= x <= xs[mask][-1]:
                continue
            i = int(np.nanargmin(np.abs(xs - x)))
            val = f"{ys[i]:.6g}" if np.isfinite(ys[i]) else "missing"
            readings.append(f"{name}  {val} @ {xs[i]:.3f}s")
        if readings:
            self.cursor.setText("   ·   ".join(readings))
            self.cursor.setToolTip(self.cursor.text())

    def reset(self):
        self.tracking = True
        for p in self.plots:
            p.enableAutoRange(y=True)
        if self.plots:
            self.plots[0].enableAutoRange(x=True)
            self.plots[0].autoRange()

    def export(self, notify):
        directory = data_root() / "plots"
        try:
            directory.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            notify(str(exc), True)
            return
        filename, _ = QFileDialog.getSaveFileName(
            self,
            "Export visible plots",
            str(directory / "signals.png"),
            "PNG image (*.png)",
        )
        if not filename:
            return
        if not self.grab().save(filename, "PNG"):
            notify("Unable to write " + filename, True)
        else:
            notify(f"Saved {Path(filename).name}")

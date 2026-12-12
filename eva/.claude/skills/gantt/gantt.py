#!/usr/bin/env python3
"""
gantt.py - draw a project timeline (a Gantt chart) as a single SVG file, and
optionally as an editable draw.io diagram, in the same house design as the
org chart: a dark canvas, the project name in wide capitals top left, then one
bar per phase on its own row, dated gridlines, and under the dates a bulleted
list of what each phase covers, set under the phase it belongs to.

Part of the /gantt skill (eva/.claude/skills/gantt). The skill (or your own
skill built on it, pulling phases from Jira say) writes the JSON below; this
script draws it. Standard library only, Python 3.8+.

USAGE
-----
    python gantt.py "H:\\Eva\\documents\\images\\Portal Timeline.json"
        -> writes "Portal Timeline.svg" beside it

    python gantt.py timeline.json --drawio        also write "timeline.drawio"
    python gantt.py timeline.json -o other.svg    name the output
    python gantt.py timeline.json --overwrite     replace existing output
    python gantt.py --sample sample.json          write a worked example JSON

Existing output is never replaced without --overwrite. Messages go to stderr;
exit code 0 = written, 1 = could not read/write a file, 2 = bad data.

INPUT (JSON, UTF-8)
-------------------
    {
      "title": "Mission Portal",                  required - top left
      "subtitle": "Timeline",                     optional (this default)
      "as_of": "2026-02-20",                      optional: ISO date (shown as
                                                  20 FEB 2026), free text, or
                                                  "" for no date; default today
      "theme": "dark",                            optional: "dark" | "light"
      "today": "2026-02-20",                      optional - see TODAY
      "ticks": "auto",                            optional: "auto", "week",
                                                  "fortnight", "month",
                                                  "quarter" - see DATES
      "start": "2026-01-05",                      optional: first date shown
      "end": "2026-03-22",                        optional: last date shown
      "phases": [                                 required, at least one
        {
          "name": "Research and discovery",       required - on the bar
          "start": "2026-01-05",                  required, YYYY-MM-DD
          "end": "2026-01-18",                    required, YYYY-MM-DD; the
                                                  bar runs to the END of this
                                                  day (a one-day phase has
                                                  start = end)
          "items": ["Hypothesis", "User research"]   optional bullet list
        }
      ]
    }

Phases are drawn top to bottom in the order given, one row each. Their bullet
lists sit under the dates, each starting under its own phase's start, all
ending on the same line (the reference design's bottom alignment). An item is
a string, or {"text": "..."}.

DATES
-----
The axis runs from the earliest start to the latest end, widened to whole
ticks, unless "start" / "end" set it (they may only widen it: a phase outside
them is refused). Gridlines are drawn at each tick and labelled underneath
the bars: "week" ticks fall on Mondays, "fortnight" on every second Monday,
"month" on the 1st, "quarter" on 1 Jan / Apr / Jul / Oct. "auto" picks the
finest of those that keeps labels at least 120px apart. The year is shown on
the first label and on the first label of each new year.

TODAY
-----
A thin coloured line marks today, labelled TODAY with the date. Default is
the system date; "today": "YYYY-MM-DD" sets it (use the as-of date for a
chart of how things stood then); "today": false (or "") hides it. A today
outside the axis is not drawn, and the summary says so.

LAYOUT LIMITS
-------------
SVG cannot wrap text, so this script wraps it, using estimated widths for
Segoe UI (on the generous side). A phase name too long for its bar wraps onto
a second line and the bar grows; a bar too short for even one word has its
name drawn just past its end instead. Bullet lists wrap to the space before
the next list. When two lists would start closer together than 170px (phases
starting days apart), the later list is moved right to make room, and the
summary says how many were moved; the chart grows wider rather than overlap.

DRAW.IO
-------
--drawio also writes the same chart as a draw.io (diagrams.net) diagram,
"<name>.drawio" beside the SVG, in which every bar, line, dot and piece of
text is its own editable shape. It is plain XML (a bare <mxGraphModel>).
To put it on a Confluence page:
  1. Add a draw.io diagram to the page (or edit an existing one).
  2. Extras > Edit Diagram, select everything in the box, and replace it with
     the contents of the .drawio file (open it in Notepad, Ctrl+A, Ctrl+C).
  3. OK, then Save. Saving is what makes draw.io refresh the page's preview.
File > Import from > Device, choosing the .drawio file, also works. The
background is a locked shape (Arrange > Unlock to move it).

FONTS
-----
No font is embedded (the endpoint is offline). Text uses Segoe UI / Consolas,
which every Windows machine has, falling back to Helvetica/Arial and Courier.

TESTING
-------
    python gantt.py --sample sample.json
    python gantt.py sample.json --drawio
    start sample.svg            (opens it in the default browser)
    notepad sample.drawio       (paste into draw.io as under DRAW.IO)

The sample is a five-phase design project, January to March 2026, with the
today line on 20 Feb. Check: five bars stepping down to the right, the Design
and Test bars overlapping in March, five bullet lists ending on one line, and
weekly date labels from 5 JAN 2026.
"""

import argparse
import datetime
import json
import os
import sys
from xml.sax.saxutils import escape as _xml_escape

# ---------------------------------------------------------------------------
# Design constants. Shared look with orgchart.py (same header, type and
# colours); change them here, not in the drawing code.
# ---------------------------------------------------------------------------
SANS = "'Segoe UI', 'Helvetica Neue', Helvetica, Arial, sans-serif"
MONO = "Consolas, 'Cascadia Mono', 'Courier New', monospace"

THEMES = {
    # Dark: light bars on a dark canvas, as the org chart's team bands.
    "dark": {
        "bg": "#0b0b0b", "text": "#f2f2f0", "label": "#8c8c8c",
        "item": "#b4b4b4", "rule": "#262626", "grid": "#2e2e2e",
        "bar_fill": "#efefec", "bar_text": "#111111", "dot": "#6a6a6a",
        "today": "#f06a4c",
    },
    # Light: dark bars on white, as the reference timeline.
    "light": {
        "bg": "#ffffff", "text": "#141414", "label": "#6b6b6b",
        "item": "#3c3c3c", "rule": "#dcdcdc", "grid": "#e2e2e2",
        "bar_fill": "#1b1b1b", "bar_text": "#f5f5f3", "dot": "#9a9a9a",
        "today": "#d4462a",
    },
}

MARGIN = 64            # left/right page margin
HEADER_BASELINE = 77   # baseline of the title and the subtitle
RULE_Y = 113           # the thin line under the header
BOTTOM_MARGIN = 40
BASE_PLOT_W = 1500     # width of the date axis before any widening

TITLE = dict(size=22, weight=700, spacing=7.0, font="sans")
SUBTITLE = dict(size=13, weight=400, spacing=3.8, font="mono")

TODAY_LABEL = dict(size=11, weight=600, spacing=2.4, font="mono")
TODAY_BASELINE = 152   # the TODAY label, above the first bar
CHART_TOP = 176        # top of the first bar

BAR_NAME = dict(size=14, weight=700, spacing=2.4, font="sans")
BAR_H = 44             # a one-line bar
BAR_LINE = 20          # each extra line of a wrapped name
BAR_RX = 8             # corner radius
BAR_PAD = 18           # name inset inside a bar
BAR_GAP = 12           # between rows
OUTSIDE_GAP = 12       # bar end -> a name drawn past it

DATE_LABEL = dict(size=11, weight=400, spacing=2.0, font="mono")
DATE_DY = 40           # last bar bottom -> date label baseline
ITEMS_DY = 46          # date label baseline -> top of the tallest list

ITEM = dict(size=14, weight=400, spacing=0.2, font="sans")
ITEM_LINE = 20         # line pitch inside a wrapped item
ITEM_GAP = 9           # extra space between items
DOT_R = 2.5
DOT_DX = 3             # column x -> dot centre
TEXT_DX = 16           # column x -> item text
MIN_COL = 170          # narrowest a bullet list may be
COL_GAP = 22           # space kept between neighbouring lists
GRID_PAD = 18          # gridlines run this far past the content

STROKE = 1.5

# Australian month abbreviations, as the org chart writes dates.
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "June", "July", "Aug", "Sept",
          "Oct", "Nov", "Dec"]

TICK_UNITS = ("week", "fortnight", "month", "quarter")
TICK_DAYS = {"week": 7, "fortnight": 14, "month": 30.4, "quarter": 91.3}
MIN_TICK_PX = 120      # room for the widest label, "30 SEPT 2026", and a gap


class ChartError(Exception):
    """Bad input data; the message says which field and how to fix it."""


# ---------------------------------------------------------------------------
# Text width estimation (as orgchart.py): per-character advances for Segoe UI
# in em, on the generous side - a little slack is fine, overrun is not.
# ---------------------------------------------------------------------------
_NARROW_UPPER = {"I": 0.30, "J": 0.44, "L": 0.55, "F": 0.58, "E": 0.60,
                 "T": 0.62, "S": 0.62, "P": 0.64, "Z": 0.64}
_WIDE_UPPER = {"M": 0.90, "W": 0.98, "O": 0.76, "Q": 0.76, "G": 0.74,
               "C": 0.68, "D": 0.74, "H": 0.74, "N": 0.76, "U": 0.74}
_NARROW_LOWER = {"i": 0.26, "l": 0.26, "j": 0.28, "f": 0.36, "t": 0.38,
                 "r": 0.40, "s": 0.47}
_WIDE_LOWER = {"m": 0.86, "w": 0.78}
_PUNCT = {" ": 0.28, ".": 0.28, ",": 0.28, ":": 0.28, ";": 0.28, "'": 0.24,
          "-": 0.40, "(": 0.34, ")": 0.34, "/": 0.42, "&": 0.74,
          "\u00b7": 0.28}


def _char_em(ch):
    if ch in _PUNCT:
        return _PUNCT[ch]
    if ch.isdigit():
        return 0.58
    if ch.isupper():
        return _NARROW_UPPER.get(ch, _WIDE_UPPER.get(ch, 0.68))
    if ch.islower():
        return _NARROW_LOWER.get(ch, _WIDE_LOWER.get(ch, 0.55))
    return 0.72  # anything else (symbols, CJK): assume wide


def text_width(text, style):
    """Estimated rendered width in px of 'text' in 'style'."""
    if not text:
        return 0.0
    if style["font"] == "mono":
        em = 0.56 * len(text)
    else:
        em = sum(_char_em(ch) for ch in text)
        if style["weight"] >= 700:
            em *= 1.06
        elif style["weight"] >= 600:
            em *= 1.04
    # Browsers add letter-spacing after every character, the last included.
    return em * style["size"] + style["spacing"] * len(text)


def wrap(text, style, max_w):
    """
    Greedy word wrap to max_w px. A single word wider than max_w gets a line
    of its own (and overruns it) rather than being split mid-word.
    """
    lines, current = [], ""
    for word in text.split():
        trial = word if not current else current + " " + word
        if current and text_width(trial, style) > max_w:
            lines.append(current)
            current = word
        else:
            current = trial
    if current:
        lines.append(current)
    return lines or [""]


# ---------------------------------------------------------------------------
# Input
# ---------------------------------------------------------------------------
def _str(value):
    return "" if value is None else str(value).strip()


def _date(value, where):
    text = _str(value)
    try:
        return datetime.date.fromisoformat(text[:10])
    except ValueError:
        raise ChartError("{} must be a date as YYYY-MM-DD (got {!r})."
                         .format(where, value))


def format_day(day, year=True):
    """30 SEPT 2026 (or 30 SEPT), in capitals, as the org chart writes it."""
    text = "{} {}".format(day.day, MONTHS[day.month - 1])
    if year:
        text += " {}".format(day.year)
    return text.upper()


def format_as_of(value):
    """The date shown after 'AS OF': an ISO date becomes '30 SEPT 2026'."""
    if value is None:
        return format_day(datetime.date.today())
    text = _str(value)
    if not text:
        return ""
    try:
        return format_day(datetime.date.fromisoformat(text[:10]))
    except ValueError:
        return text.upper()


def load_chart(data):
    """Validate the parsed JSON and return a normalised chart dict."""
    if not isinstance(data, dict):
        raise ChartError("The file must hold one JSON object (see the "
                         "docstring at the top of gantt.py).")
    title = _str(data.get("title"))
    if not title:
        raise ChartError("\"title\" is required - the project's name, shown "
                         "top left.")
    theme = _str(data.get("theme")).lower() or "dark"
    if theme not in THEMES:
        raise ChartError("\"theme\" must be one of {} (got {!r}).".format(
            ", ".join(THEMES), data.get("theme")))
    ticks = _str(data.get("ticks")).lower() or "auto"
    if ticks != "auto" and ticks not in TICK_UNITS:
        raise ChartError("\"ticks\" must be auto, {} (got {!r}).".format(
            ", ".join(TICK_UNITS), data.get("ticks")))

    raw_phases = data.get("phases")
    if not isinstance(raw_phases, list) or not raw_phases:
        raise ChartError("\"phases\" is required: a list of at least one "
                         "{\"name\", \"start\", \"end\"}.")
    phases = []
    for i, raw in enumerate(raw_phases):
        where = "phases[{}]".format(i)
        if not isinstance(raw, dict):
            raise ChartError("{} must be an object.".format(where))
        name = _str(raw.get("name"))
        if not name:
            raise ChartError("{} has no \"name\".".format(where))
        where = "phase {!r}".format(name)
        if not _str(raw.get("start")) or not _str(raw.get("end")):
            raise ChartError("{} needs both \"start\" and \"end\". A phase "
                             "with no dates cannot be placed: leave it out and "
                             "say so, rather than guess.".format(where))
        start = _date(raw.get("start"), where + " \"start\"")
        end = _date(raw.get("end"), where + " \"end\"")
        if end < start:
            raise ChartError("{} ends ({}) before it starts ({}).".format(
                where, end, start))
        items_raw = raw.get("items") or []
        if not isinstance(items_raw, list):
            raise ChartError("{}: \"items\" must be a list.".format(where))
        items = []
        for j, item in enumerate(items_raw):
            text = _str(item.get("text")) if isinstance(item, dict) else _str(item)
            if not text:
                raise ChartError("{} items[{}] is blank.".format(where, j))
            items.append(text)
        phases.append({"name": name, "start": start, "end": end,
                       "items": items})

    first = min(p["start"] for p in phases)
    last = max(p["end"] for p in phases)
    axis_start, axis_end = first, last
    if _str(data.get("start")):
        axis_start = _date(data.get("start"), "\"start\"")
        if axis_start > first:
            raise ChartError("\"start\" ({}) is after the first phase starts "
                             "({}); it can only widen the axis.".format(
                                 axis_start, first))
    if _str(data.get("end")):
        axis_end = _date(data.get("end"), "\"end\"")
        if axis_end < last:
            raise ChartError("\"end\" ({}) is before the last phase ends "
                             "({}); it can only widen the axis.".format(
                                 axis_end, last))

    # TODAY: default the system date; false or "" hides it.
    today_raw = data.get("today", True)
    if today_raw is True:
        today = datetime.date.today()
    elif today_raw is False or not _str(today_raw):
        today = None
    else:
        today = _date(today_raw, "\"today\"")

    return {
        "title": title,
        "subtitle": _str(data.get("subtitle")) or "Timeline",
        "as_of": format_as_of(data.get("as_of")),
        "theme": theme,
        "ticks": ticks,
        "phases": phases,
        "axis_start": axis_start,
        "axis_end": axis_end,
        "today": today,
    }


# ---------------------------------------------------------------------------
# Dates -> x
# ---------------------------------------------------------------------------
def _tick_floor(day, unit):
    """The tick on or before 'day'."""
    if unit in ("week", "fortnight"):
        return day - datetime.timedelta(days=day.weekday())   # Monday
    if unit == "month":
        return day.replace(day=1)
    return day.replace(month=(day.month - 1) // 3 * 3 + 1, day=1)


def _tick_next(day, unit):
    if unit == "week":
        return day + datetime.timedelta(days=7)
    if unit == "fortnight":
        return day + datetime.timedelta(days=14)
    step = 1 if unit == "month" else 3
    month = day.month - 1 + step
    return day.replace(year=day.year + month // 12, month=month % 12 + 1, day=1)


def make_ticks(chart):
    """
    (unit, list of tick dates, axis start, axis end) where the axis start
    and end are the first and last tick: the axis is widened to whole ticks.
    The axis end is exclusive (the day after the last day shown).
    """
    first, last = chart["axis_start"], chart["axis_end"] + datetime.timedelta(days=1)

    def ticks_for(unit):
        ticks = [_tick_floor(first, unit)]
        while ticks[-1] < last:
            ticks.append(_tick_next(ticks[-1], unit))
        return ticks

    unit = chart["ticks"]
    if unit != "auto":
        ticks = ticks_for(unit)
        return unit, ticks, ticks[0], ticks[-1]
    # The finest unit whose ticks land far enough apart, measured on the
    # axis as widened to that unit's whole ticks (the widening shrinks them).
    for unit in TICK_UNITS:
        ticks = ticks_for(unit)
        ppd = BASE_PLOT_W / float((ticks[-1] - ticks[0]).days)
        if TICK_DAYS[unit] * ppd >= MIN_TICK_PX:
            break
    return unit, ticks, ticks[0], ticks[-1]


# ---------------------------------------------------------------------------
# Drawing back ends: SVG and draw.io, driven by the same calls.
# ---------------------------------------------------------------------------
def _esc(text):
    return _xml_escape(text, {'"': "&quot;"})


def _num(value):
    """Coordinates to at most one decimal place, without a trailing .0."""
    value = round(value, 1)
    return str(int(value)) if value == int(value) else str(value)


class Svg:
    def __init__(self):
        self.parts = []

    def rect(self, x, y, w, h, fill, rx=0):
        self.parts.append('<rect x="{}" y="{}" width="{}" height="{}" '
                          'fill="{}"{}/>'.format(
                              _num(x), _num(y), _num(w), _num(h), fill,
                              ' rx="{}"'.format(_num(rx)) if rx else ""))

    def circle(self, cx, cy, r, fill):
        self.parts.append('<circle cx="{}" cy="{}" r="{}" fill="{}"/>'.format(
            _num(cx), _num(cy), _num(r), fill))

    def line(self, x1, y1, x2, y2, colour, dash=None, width=STROKE):
        self.parts.append('<line x1="{}" y1="{}" x2="{}" y2="{}" stroke="{}" '
                          'stroke-width="{}"{}/>'.format(
                              _num(x1), _num(y1), _num(x2), _num(y2), colour,
                              _num(width),
                              ' stroke-dasharray="{}"'.format(dash) if dash else ""))

    def text(self, x, y, text, style, colour, anchor="start"):
        if not text:
            return
        # Letter-spacing trails the last character too; shift centred and
        # right-aligned text back by the share of it that would offset it.
        if anchor == "middle":
            x += style["spacing"] / 2.0
        elif anchor == "end":
            x += style["spacing"]
        self.parts.append(
            '<text x="{}" y="{}" font-family="{}" font-size="{}" '
            'font-weight="{}" letter-spacing="{}" fill="{}"{}>{}</text>'.format(
                _num(x), _num(y), _esc(MONO if style["font"] == "mono" else SANS),
                style["size"], style["weight"], style["spacing"], colour,
                ' text-anchor="{}"'.format(anchor) if anchor != "start" else "",
                _esc(text)))


class DrawIo:
    """
    The same drawing as draw.io cells, each shape editable on its own (as in
    orgchart.py). Text is a draw.io "text" shape with an HTML label, the only
    kind that keeps letter-spacing; its box is set so the baseline lands
    where the SVG's does (about 0.97 em below the top of a 1.2 em line).
    """

    def __init__(self):
        self.cells = []

    def _add(self, value, style, geometry, edge=False):
        self.cells.append(
            '<mxCell id="c{}" value="{}" style="{}" {} parent="1">{}</mxCell>'
            .format(len(self.cells) + 2, _esc(value), style,
                    'edge="1"' if edge else 'vertex="1"', geometry))

    @staticmethod
    def _box(x, y, w, h):
        return ('<mxGeometry x="{}" y="{}" width="{}" height="{}" '
                'as="geometry"/>'.format(_num(x), _num(y), _num(w), _num(h)))

    @staticmethod
    def _font(style):
        # Commas, not quotes: a draw.io style value cannot hold a quote.
        return ("Consolas,Courier New,monospace" if style["font"] == "mono"
                else "Segoe UI,Helvetica,Arial,sans-serif")

    def rect(self, x, y, w, h, fill, rx=0):
        shape = ("rounded=1;absoluteArcSize=1;arcSize={};".format(_num(2 * rx))
                 if rx else "rounded=0;")
        self._add("", "{}html=1;fillColor={};strokeColor=none;".format(
            shape, fill), self._box(x, y, w, h))

    def circle(self, cx, cy, r, fill):
        self._add("", "ellipse;shape=ellipse;html=1;fillColor={};strokeColor=none;".format(
            fill), self._box(cx - r, cy - r, 2 * r, 2 * r))

    def line(self, x1, y1, x2, y2, colour, dash=None, width=STROKE):
        self._add("", "endArrow=none;startArrow=none;html=1;rounded=0;"
                  "strokeColor={};strokeWidth={};{}".format(
                      colour, _num(width),
                      "dashed=1;dashPattern={};".format(dash) if dash else ""),
                  '<mxGeometry relative="1" as="geometry">'
                  '<mxPoint x="{}" y="{}" as="sourcePoint"/>'
                  '<mxPoint x="{}" y="{}" as="targetPoint"/></mxGeometry>'.format(
                      _num(x1), _num(y1), _num(x2), _num(y2)), edge=True)

    def text(self, x, y, text, style, colour, anchor="start"):
        if not text:
            return
        w = text_width(text, style) + 4      # a little slack against wrapping
        if anchor == "middle":
            x += style["spacing"] / 2.0 - w / 2.0
        elif anchor == "end":
            x += style["spacing"] - w
        label = ('<span style="font-weight:{};letter-spacing:{}px">{}</span>'
                 .format(style["weight"], _num(style["spacing"]),
                         _xml_escape(text)))
        self._add(label,
                  "text;html=1;whiteSpace=nowrap;align={};verticalAlign=top;"
                  "spacing=0;fontFamily={};fontSize={};fontColor={};"
                  "strokeColor=none;fillColor=none;connectable=0;".format(
                      {"start": "left", "middle": "center", "end": "right"}[anchor],
                      self._font(style), style["size"], colour),
                  self._box(x, y - style["size"] * 0.97, w, style["size"] * 1.2))


class _Both:
    """Sends every drawing call to both canvases."""

    def __init__(self, *canvases):
        self.canvases = canvases

    def __getattr__(self, name):
        def call(*args, **kwargs):
            for canvas in self.canvases:
                getattr(canvas, name)(*args, **kwargs)
        return call


# ---------------------------------------------------------------------------
# Layout and drawing
# ---------------------------------------------------------------------------
def render(chart):
    """
    The chart as (SVG document, draw.io document, notes for the caller).
    Both documents come from one drawing pass, so they always match.
    """
    c = THEMES[chart["theme"]]
    phases = chart["phases"]
    unit, ticks, axis_start, axis_end = make_ticks(chart)
    total_days = float((axis_end - axis_start).days)
    plot_x0 = MARGIN
    plot_x1 = MARGIN + BASE_PLOT_W
    ppd = BASE_PLOT_W / total_days

    def x_of(day):
        return plot_x0 + (day - axis_start).days * ppd

    right_edge = plot_x1    # the rightmost thing drawn, for the canvas width

    # Bars: one row each, in the order given. A name wraps to the bar; a bar
    # too short for its longest word gets the name past its end instead.
    rows, y = [], CHART_TOP
    for p in phases:
        x0 = x_of(p["start"])
        x1 = x_of(p["end"] + datetime.timedelta(days=1))
        name = p["name"].upper()
        room = x1 - x0 - 2 * BAR_PAD
        longest = max(text_width(w, BAR_NAME) for w in name.split())
        if longest <= room:
            lines, outside = wrap(name, BAR_NAME, room), False
        else:
            lines, outside = [name], True
            right_edge = max(right_edge, x1 + OUTSIDE_GAP
                             + text_width(name, BAR_NAME))
        h = BAR_H + (len(lines) - 1) * BAR_LINE
        rows.append({"x0": x0, "x1": x1, "y": y, "h": h, "lines": lines,
                     "outside": outside})
        y += h + BAR_GAP
    bars_bottom = y - BAR_GAP
    date_y = bars_bottom + DATE_DY

    # Bullet lists, left to right by start. Each starts under its phase's
    # start unless that is too close to the list before it, when it moves
    # right; each wraps to the room before the next list.
    listed = sorted((i for i, p in enumerate(phases) if p["items"]),
                    key=lambda i: (phases[i]["start"], i))
    col_x, moved, prev = {}, 0, None
    for i in listed:
        x = rows[i]["x0"]
        if prev is not None and x < prev + MIN_COL + COL_GAP:
            x = prev + MIN_COL + COL_GAP
            moved += 1
        col_x[i] = x
        prev = x
    columns = {}
    for k, i in enumerate(listed):
        x = col_x[i]
        limit = (col_x[listed[k + 1]] - COL_GAP if k + 1 < len(listed)
                 else max(plot_x1, x + MIN_COL))
        width = limit - x - TEXT_DX
        wrapped = [wrap(text, ITEM, width) for text in phases[i]["items"]]
        height = (sum(len(w) for w in wrapped) * ITEM_LINE
                  + (len(wrapped) - 1) * ITEM_GAP)
        columns[i] = {"x": x, "wrapped": wrapped, "height": height}
        right_edge = max(right_edge, x + TEXT_DX + max(
            text_width(line, ITEM) for w in wrapped for line in w))
    tallest = max([col["height"] for col in columns.values()] or [0])
    items_top = date_y + ITEMS_DY
    content_bottom = items_top + tallest if columns else date_y
    grid_bottom = content_bottom + GRID_PAD
    height = grid_bottom + BOTTOM_MARGIN

    # Canvas width: the axis, anything past it, and the header.
    right_text = chart["subtitle"].upper()
    if chart["as_of"]:
        right_text += " \u00b7 AS OF " + chart["as_of"]
    header_w = (text_width(chart["title"].upper(), TITLE) + 80
                + text_width(right_text, SUBTITLE))
    width = max(right_edge + MARGIN, header_w + 2 * MARGIN)

    svg_out, drawio_out = Svg(), DrawIo()
    d = _Both(svg_out, drawio_out)

    # Header (as the org chart).
    d.text(MARGIN, HEADER_BASELINE, chart["title"].upper(), TITLE, c["text"])
    d.text(width - MARGIN, HEADER_BASELINE, right_text, SUBTITLE, c["label"],
           anchor="end")
    d.line(MARGIN, RULE_Y, width - MARGIN, RULE_Y, c["rule"])

    # Gridlines and their date labels. The year shows on the first label and
    # on the first of each new year.
    grid_top = CHART_TOP - GRID_PAD
    year = None
    for t in ticks:
        x = x_of(t)
        d.line(x, grid_top, x, grid_bottom, c["grid"], dash="4 4", width=1)
        if t < axis_end:
            d.text(x + 8, date_y, format_day(t, year=t.year != year),
                   DATE_LABEL, c["label"])
            year = t.year

    # Today marker, over the gridlines and under the bars' names.
    today_drawn = None
    today = chart["today"]
    if today is not None:
        if axis_start <= today < axis_end:
            # Mid-day, so the line sits inside today's slot on the axis.
            tx = x_of(today) + ppd / 2.0
            # It stops just under the bars: through the bullet lists it would
            # strike out their text.
            d.line(tx, TODAY_BASELINE + 8, tx, bars_bottom + GRID_PAD, c["today"])
            d.text(tx, TODAY_BASELINE, "TODAY \u00b7 " + format_day(today, False),
                   TODAY_LABEL, c["today"], anchor="middle")
            today_drawn = True
        else:
            today_drawn = False

    # Bars.
    for p, r in zip(phases, rows):
        d.rect(r["x0"], r["y"], r["x1"] - r["x0"], r["h"], c["bar_fill"],
               rx=BAR_RX)
        # Text block centred in the bar: cap height about 0.7 em.
        block = (len(r["lines"]) - 1) * BAR_LINE
        base = r["y"] + (r["h"] - block) / 2.0 + BAR_NAME["size"] * 0.36
        if r["outside"]:
            d.text(r["x1"] + OUTSIDE_GAP, base, r["lines"][0], BAR_NAME,
                   c["text"])
        else:
            for k, line in enumerate(r["lines"]):
                d.text(r["x0"] + BAR_PAD, base + k * BAR_LINE, line, BAR_NAME,
                       c["bar_text"])

    # Bullet lists, bottom-aligned on the tallest.
    for i, col in columns.items():
        y = items_top + tallest - col["height"]
        for lines in col["wrapped"]:
            first_base = y + ITEM["size"]
            d.circle(col["x"] + DOT_DX, first_base - ITEM["size"] * 0.33,
                     DOT_R, c["dot"])
            for k, line in enumerate(lines):
                d.text(col["x"] + TEXT_DX, first_base + k * ITEM_LINE, line,
                       ITEM, c["item"])
            y += len(lines) * ITEM_LINE + ITEM_GAP

    label = "{} timeline".format(chart["title"])
    first_day = min(p["start"] for p in phases)
    last_day = max(p["end"] for p in phases)
    desc = "{} phase{} from {} to {}".format(
        len(phases), "" if len(phases) == 1 else "s", format_day(first_day).title(),
        format_day(last_day).title())
    svg_doc = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        'viewBox="0 0 {w} {h}" role="img" aria-label="{label}">\n'
        '<title>{label}</title>\n<desc>{desc}</desc>\n'
        '<rect width="100%" height="100%" fill="{bg}"/>\n'
    ).format(w=_num(width), h=_num(height), label=_esc(label),
             desc=_esc(desc), bg=c["bg"]) + "\n".join(svg_out.parts) + "\n</svg>\n"

    # draw.io: a bare <mxGraphModel> (what Extras > Edit Diagram shows and
    # accepts), the background a locked rectangle under everything.
    background = (
        '<mxCell id="c1" value="" style="rounded=0;html=1;fillColor={};'
        'strokeColor=none;locked=1;" vertex="1" parent="1">'
        '<mxGeometry x="0" y="0" width="{}" height="{}" as="geometry"/>'
        '</mxCell>'.format(c["bg"], _num(width), _num(height)))
    drawio_doc = (
        '<mxGraphModel dx="0" dy="0" grid="0" gridSize="10" guides="1" '
        'tooltips="1" connect="0" arrows="0" fold="1" page="0" pageScale="1" '
        'pageWidth="{w}" pageHeight="{h}" background="{bg}" math="0" '
        'shadow="0">\n<root>\n<mxCell id="0"/>\n<mxCell id="1" parent="0"/>\n'
        '{cells}\n</root>\n</mxGraphModel>\n').format(
            w=_num(width), h=_num(height), bg=c["bg"],
            cells="\n".join([background] + drawio_out.cells))

    notes = {
        "width": round(width), "height": round(height),
        "phases": len(phases),
        "items": sum(len(p["items"]) for p in phases),
        "first": first_day, "last": last_day, "unit": unit,
        "today": today, "today_drawn": today_drawn,
        "moved": moved,
        "outside": sum(1 for r in rows if r["outside"]),
    }
    return svg_doc, drawio_doc, notes


# ---------------------------------------------------------------------------
# Sample data: a five-phase design project.
# ---------------------------------------------------------------------------
SAMPLE = {
    "title": "Mission Portal",
    "subtitle": "Timeline",
    "as_of": "2026-02-20",
    "theme": "dark",
    "today": "2026-02-20",
    "ticks": "auto",
    "phases": [
        {"name": "Research and discovery", "start": "2026-01-05",
         "end": "2026-01-18",
         "items": ["Hypothesis", "User research", "Competitive analysis",
                   "Interview questions", "Survey questions"]},
        {"name": "Define", "start": "2026-01-19", "end": "2026-02-01",
         "items": ["Interview", "Survey", "Persona card"]},
        {"name": "Ideate", "start": "2026-02-02", "end": "2026-02-15",
         "items": ["Info architecture", "User flow"]},
        {"name": "Design", "start": "2026-02-16", "end": "2026-03-22",
         "items": ["Low wireframe", "High wireframe", "Prototype",
                   "Usability testing"]},
        {"name": "Test", "start": "2026-03-09", "end": "2026-03-22",
         "items": ["UI", "Case study"]},
    ],
}


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------
def err(message):
    print("gantt: " + message, file=sys.stderr)


def write_file(path, text, overwrite):
    """Write text to path via a temporary file; returns an exit code."""
    if os.path.exists(path) and not overwrite:
        err("{} already exists, so nothing was written. Re-run with "
            "--overwrite to replace it, or -o for another name.".format(path))
        return 1
    folder = os.path.dirname(os.path.abspath(path))
    if not os.path.isdir(folder):
        err("The folder {} does not exist. Create it (or copy the eva\\ "
            "folder to H:\\Eva) and try again.".format(folder))
        return 1
    partial = path + ".part"
    try:
        with open(partial, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        os.replace(partial, path)
    except OSError as e:
        try:
            os.remove(partial)
        except OSError:
            pass
        err("Could not write {} ({}). If it is open in another program, "
            "close it and try again.".format(path, e))
        return 1
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        description="Draw a project timeline (Gantt chart) as an SVG from a "
                    "JSON file (see the docstring at the top of this file "
                    "for the format).")
    parser.add_argument("input", nargs="?", help="the timeline's JSON file")
    parser.add_argument("-o", "--output",
                        help="the SVG to write (default: the input's name "
                             "with .svg)")
    parser.add_argument("--drawio", action="store_true",
                        help="also write a draw.io diagram (.drawio) beside "
                             "the SVG, to paste into draw.io and edit")
    parser.add_argument("--overwrite", action="store_true",
                        help="replace the output file(s) if they already exist")
    parser.add_argument("--sample", metavar="PATH",
                        help="write the worked example JSON to PATH and exit")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)

    if args.sample:
        code = write_file(args.sample, json.dumps(SAMPLE, indent=2,
                                                  ensure_ascii=False) + "\n",
                          args.overwrite)
        if code == 0:
            err("wrote the sample timeline to {}".format(args.sample))
        return code

    if not args.input:
        build_parser().print_usage(sys.stderr)
        err("give the timeline's JSON file (or --sample PATH for an example).")
        return 2
    try:
        # utf-8-sig: a file saved by Notepad may start with a byte-order mark.
        with open(args.input, "r", encoding="utf-8-sig") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        err("No file at {}.".format(args.input))
        return 1
    except OSError as e:
        err("Could not read {} ({}).".format(args.input, e))
        return 1
    except ValueError as e:
        err("{} is not valid JSON: {}".format(args.input, e))
        return 2

    try:
        chart = load_chart(data)
    except ChartError as e:
        err(str(e))
        return 2
    svg_doc, drawio_doc, notes = render(chart)

    output = args.output or os.path.splitext(args.input)[0] + ".svg"
    drawio_path = os.path.splitext(output)[0] + ".drawio"
    if args.drawio and not args.overwrite:
        # Check both before writing either, so a refusal leaves no half pair.
        taken = [p for p in (output, drawio_path) if os.path.exists(p)]
        if taken:
            err("{} already exist{}, so nothing was written. Re-run with "
                "--overwrite to replace, or -o for another name.".format(
                    " and ".join(taken), "s" if len(taken) == 1 else ""))
            return 1
    code = write_file(output, svg_doc, args.overwrite)
    if code:
        return code
    if args.drawio:
        code = write_file(drawio_path, drawio_doc, args.overwrite)
        if code:
            return code

    err("wrote {}{} ({} x {} px): {} phase{}, {} item{}, {} to {}, {} "
        "ticks".format(
            output, " and " + drawio_path if args.drawio else "",
            notes["width"], notes["height"], notes["phases"],
            "" if notes["phases"] == 1 else "s", notes["items"],
            "" if notes["items"] == 1 else "s",
            format_day(notes["first"]), format_day(notes["last"]),
            notes["unit"]))
    if notes["today_drawn"]:
        err("today line at {}".format(format_day(notes["today"])))
    elif notes["today_drawn"] is False:
        err("note: today ({}) is outside the timeline, so no today line was "
            "drawn.".format(format_day(notes["today"])))
    if notes["moved"]:
        err("note: {} bullet list{} moved right to keep clear of the one "
            "before (phases starting close together); the chart is wider "
            "for it.".format(notes["moved"], "" if notes["moved"] == 1 else "s"))
    if notes["outside"]:
        err("note: {} phase name{} drawn past the end of a bar too short to "
            "hold it.".format(notes["outside"],
                              "" if notes["outside"] == 1 else "s"))
    return 0


if __name__ == "__main__":
    sys.exit(main())

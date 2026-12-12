# gantt

Draws a project timeline (a Gantt chart) as a single **SVG**, and optionally an
editable **draw.io** diagram, in the same house design as the org chart: a dark
canvas, the project's name in wide capitals, one bar per phase stepping down
the page, dated gridlines, a today line, and under the dates a bulleted list of
what each phase covers.

You point it at the project (usually Jira: epics become the bars, their stories
the bullets). Claude works out the phases and their dates, writes that to a
small JSON file, and runs the bundled `gantt.py` to draw it. Redrawing after a
date moves is a one-line edit to the JSON.

Like `org-chart`, this skill ships code: `gantt.py`, one file using only the
Python standard library, run under the same `EVA_PYTHON` as the plugins.

## Install

Nothing extra: it ships in the `eva\` scaffold at `eva\.claude\skills\gantt\`,
so copying `eva\` to `H:\Eva` installs it. It needs:

- `EVA_PYTHON` set (the plugins need it anyway).
- The `H:\Eva\documents\images` folder, where timelines are saved.
- For Jira: the `jira` plugin, **3.5.0 or later** (search results carry the
  dates and epic links the timeline is built from).
- For the Confluence round trip: the `confluence` plugin, with
  `CONFLUENCE_ALLOW_WRITE=true` if the image is to be uploaded.

## Use

```
/gantt Build a timeline of the ABC project's epics
/gantt Redraw the Portal Timeline - Design now ends on 29 March
```

Your own skill can sit on top of it: have it run the Jira searches you want,
write the JSON in the format at the top of `gantt.py`, and run the script.

## What it draws

- **Bars** in the order given, each from its start to the end of its end day.
  A long name wraps onto two lines; a bar too short for its name has the name
  just past its end.
- **Gridlines** at weekly, fortnightly, monthly or quarterly ticks (picked to
  fit, or set with `ticks`), labelled under the bars, with the year on the
  first label and at each new year.
- **A today line** at today's date, or a date you give, or none.
- **Bullet lists** under each phase's start, wrapped to the room before the
  next list and bottom-aligned, as in the reference design. Lists for phases
  starting close together are moved right rather than overlapped.
- A **light** theme (dark bars on white) when asked by name.

## What it will not do

- **Invent a date.** A phase with no dates is reported to you, not guessed.
- **Overwrite a timeline** it was not asked to redraw.

## draw.io

Add `--drawio` and the script also writes `<name>.drawio`. To put it on a
Confluence page, open the file in Notepad and copy it all, edit (or add) a
draw.io diagram on the page, choose **Extras > Edit Diagram**, replace the
contents with what you copied, then **OK** and **Save**.

## Running the script yourself

```powershell
& $env:EVA_PYTHON H:\Eva\.claude\skills\gantt\gantt.py --sample H:\Eva\documents\images\sample-timeline.json
& $env:EVA_PYTHON H:\Eva\.claude\skills\gantt\gantt.py H:\Eva\documents\images\sample-timeline.json --drawio
start H:\Eva\documents\images\sample-timeline.svg
```

`--sample` writes a worked example. Add `--overwrite` to replace existing
output, or `-o` to name it. The JSON format and every option are documented at
the top of `gantt.py`.

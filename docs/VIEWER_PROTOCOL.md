# How one talks to the result windows

This describes what goes over the pipe between a program (Python, the command line, the MCP server) and the viewer, the process that owns the
result windows. It was written from the code of 1.3.5 (`fullseye_view.py`, `fullseye_view_service.py` and the panes). A viewer in another language
is right when it does what stands here and passes `tests/viewer_contract`.

Sections marked **Finding** are places where today's behaviour is odd, or belongs to Python. They are described, not changed.

## 1. The two ends

There is one viewer per person, desktop and protocol number. The first program that shows something starts it. All programs of that person share it.
Each program, or each session of an AI model, has a *conversation* with its own windows, W1, W2 and so on.

| | Windows | Linux, macOS |
|---|---|---|
| Connection | named pipe `\\.\pipe\<name>` | Unix stream socket `<tmp>/fullseye-<uid>/<name>` |
| Only one viewer | mutex `Local\<name>` | `flock` on `<name>.lock` beside the socket |
| Who may connect | the DACL gives only this user access | folder with mode 0700, owned by this user |
| Check by the caller, before it sends anything | the owner of the pipe is this user (or the Administrators group, with a server process of this user) | the folder is real, owned by this user and closed to others; the peer has the same uid |

The caller opens the pipe with the identification level only (`SECURITY_SQOS_PRESENT`), so that the server cannot act in its name.

**Name.** `fullseye-view-` and the first 20 hexadecimal digits of the SHA-256 of these texts, joined by newlines: protocol number (`1`); user name;
temporary folder in its normal form; `True` or `False` for "without a screen" (`FULLSEYE_VIEW_OFFSCREEN=1`); then on Windows the session id and the
name of the desktop, elsewhere `DISPLAY` and `WAYLAND_DISPLAY`. On Windows, a caller inside a job that ends all its processes gets a viewer of its own;
its name has `-` and 8 more digits at its end.

**Start.** The viewer is started with the name as its only argument. Exit codes: 0 normal, 3 another viewer has this name already, 4 it could not start.
The caller waits up to 60 s for it to listen.

**Version.** The protocol number is a part of the name, and therefore two numbers never meet: the newer program starts a newer viewer beside the old one.
Each answer also says `"viewer": {"version": "1.3.5", "kinds": [...]}`. A caller with a kind of content that is not in the list says that an older viewer
is still open.
**Finding:** the header has `"v": 1`, but the viewer does not check it.

`"can"` in the same place lists abilities. `"files"`: a `do` that carries `"files": {name: path}` or a `"server"` opens only the files of that table. The MCP
server sends a `do` that may name a file only to a viewer that says so.

**End.** The viewer ends 1 s after the last conversation is over, 20 s after its start when nobody used it, and after a `bye`.

## 2. Messages

A request is one line of JSON that ends with `\n`, then `bytes` bytes of raw data. An answer has the same form.

* The line has at most 1 MiB, otherwise `the message is too long`. UTF-8; the Python client writes only ASCII.
* `bytes` is 0 to 1 GiB (2^30), 0 when it is left out; otherwise `the picture is too large`.
* What is no JSON object: `the message cannot be read`.
* Several requests may follow each other on one connection; they are answered in that order. After a refusal of the message itself the rest of the
  connection is ignored.
* An error is `{"error": "one sentence"}`. The sentence is made for people and AI models. It says what would be right. There are no error codes.
* The viewer handles one request after the other, in the order in which they are complete. Large bodies of several connections may arrive at the same
  time without getting mixed.
* Fields that are unknown are ignored.

**Finding:** an unexpected error is told as `Type: text` of Python, for example `KeyError: 'owner'` when `owner` is missing. A new viewer should say which
field is missing. The contract asks only for an error.

**Finding:** a connection that is opened and closed in the moment in which the viewer begins to listen can break the next one. Callers try again, up to 3
times, when the connection is lost before an answer. A new viewer must therefore bear the same request twice.

Waiting time of the Python client: 45 s for `show`, 15 s for changes, 4 s for a list.

### Arrays

The data are the arrays of `item.arrays` one after the other, without gaps, each in C order (last index fastest). `dtype` is the text of NumPy:
`|u1 |i1 <u2 <i2 <u4 <i4 <u8 <i8 <f2 <f4 <f8` and `|b1`. The first character is the byte order; the client always sends little endian. Other types are
refused with `numbers of the type ... are not accepted`. The client sends `bool` as `|u1` with `"bool": true` in `meta`.

There is no shared memory and no pickle: every byte goes through the pipe. (One helper process of the film window uses shared memory. That is
inside the viewer and no part of this protocol.)

Shape and type come from outside, so the viewer checks them before one byte is read as a number (`_received` in `fullseye_view_source.py`):

* `dtype` is a text and one of the types above, each number at most 8 bytes: `numbers of the type ... are not accepted`;
* `shape` is a list of 1 to 8 whole numbers above 0. The size is computed without overflow. The arrays together have exactly `bytes` bytes:
  `the picture does not have the announced size`;
* a `picture` is one array, (H, W), (H, W, 3) or (H, W, 4): `a picture is one array with height and width, ...`;
* an unknown `kind` is refused before a window is made.

The panes check what only they can know: columns of the same length, runs that fill the picture, points inside of the size that `meta` gives.
Up to 1.3.6 a `picture` with four sides, a table with a column of two dimensions, and 3-D points with NaN ended the viewer with all of its windows.
**Finding:** content that is refused in a new window uses up a window number, although no window appears.

### The header

| Field | Type | Meaning |
|---|---|---|
| `do` | text | the command, section 3 |
| `v` | 1 | protocol number |
| `bytes` | whole number | length of the data |
| `owner` | object | the conversation, see below; needed by everything but `bye` |
| `server` | object | the MCP server, when one is the caller: `{pid, start, name, client?}` |

`owner` is `{key, name, client, watch, stay?, inside?}`:

* `key`: which conversation. Same key, same windows. Any text; the client uses the program and the time of its start.
* `client`: name in the title bar, at most 24 characters. Two at the same time become `Qwen` and `Qwen2`.
* `watch`: the processes on which the conversation depends, `[{pid, start, name, kind, client}]`. `start` tells a process from a later one with the
  same number. When all have ended the windows close; `stay` keeps them open until the person closes them.
* `inside`: processes around the caller. The viewer uses them to find the terminal window and not to cover it.

## 3. Commands

### `show`: put a result into a window

| Field | Type, default | Meaning |
|---|---|---|
| `window` | text, `main` | name, at most 40 characters. The window is made when it is not there |
| `title` | text, "" | at most 200 characters |
| `item` | object | `{kind, label, meta, arrays: [{dtype, shape}]}`, section 4 |
| `place` | text or 4 numbers | a word, or x, y, width, height; section 5 |
| `screen` | number | from 1 |
| `zoom`, `at`, `area` | | as in `windows` / `zoom` |
| `overlays` | text | as in `windows` / `overlays` |
| `run` | text | results with the same run are the steps of one computation: a click on the bar of the times goes to the picture of that step |

The answer comes when the content has really been drawn:

`shown` (`true`; `"opening"` after 30 s without a drawing; `false` with a reason when the window stays hidden for 4 s), `covered`, `window` (`W1`), `name`,
`new_window`, `content`, `remark` (the result is there, but `zoom`, `at` or `overlays` was wrong), `left_pinned`, `dropped` and `dropped_why`,
`placed_by_system`, `closed_by_person` (windows that the person has closed since the last answer), `lost` (section 7), `windows`, `client`, `viewer`.
A field that says nothing is left out.

A wrong `place`, content that cannot be read, or an unknown kind changes nothing: no window is opened.
A window keeps the last 20 results, at most 512 MB together, and always the newest one. The same content with the same title is not kept twice: it moves to the end.

### `windows`: change or list the own windows

`window` is a number (`W2`, `2`), a name, a part of a title that fits only one, a word for a place, or `all`. Exact names go first. When several fit, the
error lists them. A window that was closed is never confused with another one: the answer says that it is closed and by whom.

| `action` | Fields | |
|---|---|---|
| `list` | `window`, `everyone` | the facts, section 6. `everyone` also counts the windows of other conversations, without their content |
| `place` | `place`, `screen` | a pinned window (moved by the person) stays |
| `front` | `on` | once in front; `true` always; `false` no longer always |
| `pin` | `on` | |
| `tile` | `screen`, `join` | arranges all that are not pinned |
| `zoom` | `zoom`, `at`, `area`, and for 3-D `view`, `yaw`, `pitch`, `pivot` | `zoom` is `fit`, `1:1` or screen pixels per picture pixel (0.02 to 256); `at` is x, y or `here`; `area` is x, y, width, height. Numbers that are all at most 1 are parts of the picture |
| `overlays` | `what` | `none`, `all`, or `NAME on`, `NAME off`, several with a comma |
| `do` | `what` | a line for the content, section 4. `help` lists the words |
| `copy` | `what` | to the clipboard |
| `save` | `path` | `NAME.seen.png` as it is seen, `NAME.shown.png` the whole picture in false colours with the bar; other names the data (`.png .tif .jpg .bmp .webp .npy`). Never half a file: written beside it and then renamed |
| `rename` | `name` | with `window` = `client` the name of the conversation |
| `close` | | |

Without `action`: `place` when there is one, `zoom` when there is one of its fields, otherwise `list`. The answer has `done` (a sentence) and `windows`.

**Rights of the person.** What the person selected is not replaced by a call: `select 3` is refused and says what the person has selected; `select 3 anyway`
does it. A pinned window stays. A conversation cannot change the windows of another one.

### `data`: read the picture back

`window`, and `exact` (only a window with exactly this name). Answer: `arrays` = `[[dtype, shape]]`, `bool`, `sort`, `window`, `name`, `shows`, `source`, `file`,
`stamp`, `kind`, `labels`, and the bytes. They are the bytes that were sent, whatever is laid over them or however it is coloured. The table of
regions gives its label image. Kinds without a picture refuse it.

### `busy`, `ready`, `bye`

* `busy`: `window`, `work`, `worker` (a process). The caller is computing for this window; its time runs there. Answer `{"ok": true}`.
* `ready`: starts the viewer before it is needed. Answer `{"ok": true}`.
* `bye`: `server`. The MCP server ends; the viewer ends what depended on it. Needs no `owner`.

### `grab`: only without a screen

With `FULLSEYE_VIEW_OFFSCREEN=1`: `window`, `whole`. Answer: `png` (base64) of the area with the picture, or of the whole window, and `facts`. Otherwise it is an
unknown request. Section 8 uses it.

## 4. Content

`label` is a short name (at most 200 characters). `meta` depends on `kind`. Common to all: `type`, `note`, `path`, `stamp` = `[size, time in ns]` of the file, `source`,
`timing`, `number`, `append`.

| `kind` | `arrays` | `meta` |
|---|---|---|
| `picture` | one, (H, W), (H, W, 3) or (H, W, 4) | `low`, `high`, `labels`, `bool`, `alpha`, `colours` |
| `features` | runs: values, lengths; numbers of the regions; table (columns x regions, `<f8`); picture, if any | `shape`, `scale`, `unit`, `keys`, `low`, `high`, `layers`, options |
| `chart` | the pictures, then the planes | `names`, `units`, `options`, `planes`, `bool`, `paths` |
| `video` | the frames, or a small first picture; then JSON of the steps | `sequence`, `steps`, `size`, `frames`, `duration` |
| `lens` | the table of surfaces | `lens` (JSON as text) |
| `diagram` | JSON, format `docs/DRAWING_FORMAT.md` | |
| `3d` | as named in `meta.arrays` | `view`, `up`, `unit`, `dot` |
| `text` | UTF-8 | `format`, `lines`, `first`, `cut` |
| `table`, `graph`, `number` | JSON first, then the columns or series that it names by their index | `rows`, `columns`, `states`; `series`, `points`; `count` |
| `timing` | spans | `parts`, `comparison` |

JSON as an array is `|u1` with the UTF-8 bytes. So far only `picture` and `features` are covered by the contract.

### `picture`

What is seen, for the number `v`:

* `|u1` colour as it is, in the order red, green, blue, alpha. Alpha is laid over a chequered ground.
* Otherwise `rint((v - low) * 255 / (high - low))`, cut to 0..255. Rounding is to the even number at one half. NaN and infinite numbers are black.
* `labels`: 0 is black. Number n takes colour `(n - 1) mod 1023 + 1` of a table of 1024. The first ones are (55, 103, 220), (165, 240, 60), (205, 51, 186).
* `colours` = `{lut, unit, steps, reverse, low, high}`: false colours with a bar. Below `low`, above `high` and NaN have colours of their own.
* Pixel (x, y) covers the square from (x, y) to (x+1, y+1). At a zoom of 1 and more there is no smoothing; below 1 the mean is taken.
* A click names what is drawn under the middle of the pixel of the window that the mouse is on: the pixel of a picture, the region, the point of a thing in
  space. `tests/viewer_contract/pointing.py` measures it from the drawing. (The Python viewer up to 1.4.0 counted from the upper left corner of that pixel.)
* From 12 screen pixels per pixel there is a grid, from 44 the values are written in. Whole numbers in full, others with 5 digits; colours as `(84, 155, 226)`.

Words for `do`: `lut NAME; range LOW,HIGH; steps N; reverse; unit TEXT; colours`.

**Finding:** the tables of false colours are those of Fullseye, made from a few corner points in CIELAB. The middle of `viridis` is (34, 162, 134) and not
(33, 145, 140) as elsewhere. A new viewer must take the tables over as data (`tests/viewer_contract/cases/colours.json` has 11 colours of 7 of them).

**Finding:** the scroll bars take their place only after the first drawing. `at` in the same request as a new window may then miss the middle by half a bar.
The contract sends `at` a second time.

### `features`: the table of regions

Runs cover the picture row by row, and no run goes beyond the end of a row. Value 0 is the background; value i is the i-th region, whose number is
`numbers[i-1]`. The viewer computes no features: the table comes with the message.

Words for `do`: `where CONDITION`, `range COLUMN LOW HIGH`, `limits COLUMN=LOW..HIGH`, `select N, N | + N | none | passing | area X,Y,W,H [touch]`,
`sort COLUMN [desc] [, COLUMN [desc]] | none`, `columns A, B`, `only on | selected | off`, `gather`, `rule`, `numbers on | off | auto`, `regions outline | fill | off`, `look N`,
`zoom`, `layout`, `tool`. `where`, `range` and `limits` without anything remove it. `range` is added to a condition that is already there.

A condition has numbers, names of columns, `+ - * /`, `abs()`, comparisons (also `200 <= area <= 800`), `and`, `or`, `not` and brackets.
It is read by the small parser of `selectcond.py`; a viewer in another language needs one of its own. The error for a mistake in the form begins with `condition:` and
says at which character; an unknown column is named.

Colours of the outlines: passes (86, 182, 232); does not pass (150, 150, 150); outside of the limits (240, 100, 106); selected (224, 64, 251). With a
condition, what does not pass is paler. `only on` shortens the table; the picture stays the same.
Regions without a value in the column are last in both directions.
A new result in the same window keeps columns and zoom. Condition, limits, order, and what is selected as far as those numbers still exist, stay when the result is of the same kind: the names are equal without their numbers (`part_01`, `part_02`), or the picture is the same. For another name they are removed, and come again when the person goes back to the earlier result. After `hold on` they always stay.
Files: `.csv` and `.tsv` (numbers with 10 digits, units in the head), `.json` (all digits), `.png`.

A picture window that is named as the source (`meta.source` = `window:NAME`) shows the selected regions, too.

## 5. Places

A word (`left`, `right`, `top`, `bottom`, `top-left` ... `bottom-right`, `center`, `full`), or x, y, width, height: all between 0 and 1 are parts of the
free area, otherwise pixels of the desktop. A list, a text with commas or spaces, and an object with these four names are the same. 0, 0, 1, 1 is `full`.
The smallest window is 280 x 200 pixels at 100 %.

## 6. The facts about a window

Entries of `windows`; a field that says nothing is left out: `window`, `name`, `shows`, `title`, `kind`, `type`, `picture` (width, height), `zoom`, `mode` (`fit`, `1:1`,
`free`), `area` (visible part), `place`, `word`, `screen`, `changed`, `pinned`, `minimized`, `overlays`, `hidden`, `marked`, `result` (`2 of 3`), `note`.
`marked` is what the person has marked: `{point, value}` or `{area}`; for regions `{labels, by, point | area, frame?, frame_rule?, clicked?}`, and `by` is
`person` or `program`. The table of regions adds `counts`, `columns`, `units`, `sort`, `where`, `limits`, `numbers`, `regions`.

Numbers of windows are counted per conversation and never given twice, not even after a crash.

## 7. After a crash

The viewer writes a small file after each change, `%TEMP%\<name>.state` or `<socket>.state` (only for this user): which conversations there are, their
names and colours, the count of windows, which are open and which are gone. It never holds pictures. The next viewer reads it. It says once per
conversation in `lost` which windows were there, and goes on with the numbers. Contents are not brought back: the caller shows them again.
The file is JSON, `{pid, start, v: 1, talks: [{key, name, known, color, count, open, gone, lost, keep}]}`, and is internal to the viewer.

### Settings of the person

| What | Where |
|---|---|
| Buttons, list, cube, columns | `%LOCALAPPDATA%\Fullseye\windows.json`, elsewhere `$XDG_DATA_HOME/fullseye/windows.json`; `FULLSEYE_WINDOWS` names another file. Without a screen nothing is kept unless that variable is set |
| Theme, language | shared with Fullseye Studio: `QSettings("Fullseye", "Studio")`, or the ini file in `FULLSEYE_STUDIO_SETTINGS`; `FULLSEYE_LANG` goes first |

**Finding:** theme and language are in the place and form of Qt (the registry on Windows). A viewer without Qt has to read `HKCU\Software\Fullseye\Studio`, or
the setting must move into a file.

### What still belongs to Python

* the names of the number types (`<f4`); easy to read in every language;
* conditions, and error texts with the name of a Python exception, see above;
* the environment variable `FULLSEYE_VIEW_OWNER`, which the client uses to pass a conversation to its child processes; the viewer does not see it;
* the client ends a viewer that hangs only when that process is a Python. It must also know the name of a new viewer.

## 8. Input for tests: a proposal

A viewer that is to be tested from outside needs a way to say "the person clicks here". The proposal is one more command, which the shipped Python viewer
does **not** have. `tests/viewer_contract/python_viewer.py` adds it while it loads the viewer.

`{"do": "input", "token": ..., "window": ..., "what": ..., "keys": ["shift", "ctrl", "alt"]}`; `what` is

* `click` (the default), `double`, `drag` with `at` and `to`: positions in the picture, the middle of that pixel; or `row` = number of a region, `head` = name of a column;
* `wheel` with `notches`, `key` with `key` (`Right`, `Escape`), `close` (the cross in the title bar), `unpin`.

It goes through the same event handling as the real mouse. The answer comes after the event has been worked off.

It is closed for everybody else:

1. it exists only without a screen, never where a person has windows;
2. it needs a token of at least 32 characters that the test passes to the viewer in `FULLSEYE_VIEW_TEST` at its start; the comparison takes the same time for each
   wrong token;
3. in all other cases the answer is the one for an unknown command, so that nobody learns that it exists;
4. the pipe is open to the same user only, as always.

Better still for a compiled viewer: leave it out of the release build, and test the release build with the cases that need no input.

## 9. The contract tests

```
python tests/viewer_contract/contract.py --start "python tests/viewer_contract/python_viewer.py {endpoint}"
python tests/viewer_contract/contract.py --start "my_viewer {endpoint}" --file picture --only zoom
python tests/viewer_contract/faults.py
```

The first argument is the only thing that a viewer in another language changes. `cases/*.json` hold what is sent and what must come back; `contract.py` carries it
out and uses nothing of Fullseye. A case with `"needs": ["input"]` is not run when the viewer has no input for tests. `--big` adds the case with more than
512 MB. `--record` writes missing reference pictures: look at them before they are committed.

What is seen is compared by position and colour, with a tolerance that stands in the case. Text is never compared as a picture. `faults.py` starts the Python
viewer with one deliberate mistake after the other and says which case notices it.

The Python viewer needs a PySide6 other than 6.12.0, as `pyproject.toml` says. With 6.12.0 and Python 3.11, calls of `QPainter` that return nothing
take one reference of `None` too many (measured: exactly one per call), and the viewer ends after some thousand of them.

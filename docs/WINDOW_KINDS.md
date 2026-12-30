# The kinds of windows, and how to add one

`fullseye.show(value)`, `fullseye show FILE` and the MCP tool `fullseye_show` open the same windows. One program holds them all
(`fullseye_view_service`). What is inside a window is its **kind**. The table `KINDS` in `fullseye_view_kinds.py` is the one place where a kind is added.

| Kind | Opens by itself for | Named with | Example |
|---|---|---|---|
| picture | arrays, picture files | `picture` | `fullseye show height.tif --lut turbo --range 0,2.5` |
| text, table, number, graph | `.md` `.txt`, `.csv`, a single number | the same words | `fullseye show grains.csv --limits area=200:800` |
| 3d | `.ply` `.stl` `.obj` ... | `points` `mesh` `height` `depth` `volume` | `fullseye show height.npy --kind height --lut turbo` |
| diagram | a `Drawing` ([format](DRAWING_FORMAT.md)) | `diagram` | `fullseye show flow.json` |
| lens | `.zmx`, `.lens.json` | `lens` | `fullseye show triplet.zmx` |
| video | film files, animated GIF, arrays (time, height, width, 3) | `video` | `fullseye show line.mp4 --set op=gaussian --set curve=mean` |
| timing | `fullseye.Cycles`, `.timing.json` | `timing` | `fullseye show live.timing.json --set limit=20ms --set rule=every` |
| chart | never by itself | `histogram` `profile` `joint` `scatter` | `fullseye show coins.png --kind histogram` |
| plot | a chart made by `fullseye.plot` | `individuals` `xbar_r` `ewma` `cusum` `capability`; `box` `errorbar`; `pareto`; `bar` `area` `radar` `pie` `treemap` `waterfall`; `combo`; `bubble`; `heatmap` `contour` | `fullseye.show(values, kind="individuals")` |
| waveform | never by itself | `waveform` | `fullseye show record.npy --kind waveform --set rate=1e6 --set unit=V` |
| formula | never by itself | `formula` | `fullseye show "E = mc^2" --kind formula` |
| features | never by itself | `features` | `fullseye show mask.png --kind features` |

## What is the same for all kinds

- **Window**: name, place, tile, pin, always in front, list, title, zoom, copy, save, close. No kind does any of this itself.
- **Files**: how a `.csv` file is read is found out and written below the table. To say it instead: `encoding`, `delimiter`, `decimal`, `header`
  (the line with the names, from 1, or false), `skip_footer`; for table, graph and plot, `--set header=3` on the command line.
- **Options**: `show(value, lut="turbo")`, `show(value, options={"lut": "turbo"})` and `--set lut=turbo` are the same. An option that the kind does not
  have is refused with a sentence that names the kind it belongs to.
- **Commands**: what the mouse can do in a window can also be said: `fullseye windows do NAME WORDS`, `fullseye.windows("do", NAME, what="...")`,
  `fullseye_windows(action="do", window=NAME, what="...")`. `what="help"` lists the words. A command never reads or writes a file; the action
  `save` does, because only there the MCP server checks the folder.
- **Drawings**: diagrams, charts, light paths and the colour bar all become one type, `fullseye.Drawing`.

## Regions that overlap

`fullseye.show([mask1, mask2, ...], kind="features")` takes masks or contours (N x 2, row and column) that may lie on top of each other; their numbers are
their places in the list, from 1. A click means the smallest region at that place, the next click there the next larger one; with the same area the smaller number is
first. The status line says which one it is, for example "Region 7 (1 of 3 here)". `windows()` gives `marked`: `labels` (selected), `by` (person or program)
and `clicked` with all regions at that point. The commands `select 3,7`, `select + 9` and `only selected` do the same by words. `frame` is the last rectangle in pixels of the picture, `frame_rule` says inside or touch. After the person
has selected something, `select` needs `anyway` at its end: ask first.

A picture window is linked with the table when it shows the same file (`image=`), or when it is named with `source="window:NAME"`, and
only while its picture has the size of the regions.

## Recorded waveforms

`fullseye.show(volts, kind="waveform", rate=1e6, unit="V")` shows up to four lines over time: one row, a list, a dictionary with names, a 2-D array (its short
side counts the lines), a `.npy` or a `.wav` file. Only arrays and files are read; no instrument, sound device or port is opened.

| What | In the window | Command (`windows("do", NAME, what=...)`) |
|---|---|---|
| time, height, move, everything | wheel, Ctrl + wheel, drag, double click | `view 0.001 0.002`, `all` |
| the line whose values are shown | click it, or 1 to 4 | `channel 2` |
| trigger: passes laid over each other, the latest is the brightest | T, drag the small triangle | `trigger rising 2.5`, `trigger off` |
| cursors for time and level, with their difference | V, H, drag | `cursors 0.001 0.002`, `levels 0 5`, `cursors off` |

At most 8 passes are laid over each other, the latest ones; the line at the foot says how many there are, and a peak in an
earlier pass, not drawn any more, is told above the line. How passes are counted is told below. A height that the line never passes leaves the
record as it is, not aligned, and the foot says so. Another record in the same window keeps what you have set as long as the line can be seen in it. Where a pixel holds many samples its lowest and highest are drawn, so a peak of one sample stays. The values, their bounds and the
sentence below them are those of `waveform_edges` for the whole line; levels are listed for the visible time, equal
heights with the same number and the time where each begins. Units such as V, A, Hz and s take a prefix (nA, kV), any other text stays as you wrote it. `.png` and `.svg` save what is seen, `.csv` the values.

### How the trigger counts

- **English**: After a pass the signal must go back by 6 times its noise, at most half of the way to where it usually is on that side; if passes then lie far too close together, half of that way is asked for, and in strong noise the mean of neighbours is looked at.
  Not suited: a drifting base line, a sine whose size changes, ringing that comes back to the height. The foot then says "about 14 passes (13 to 15 ...)"; choose another height or a shorter record.
- **日本語**: 1 回横切った後は、雑音の 6 倍(ただし、その側で普段いる所までの半分以下)戻るまで次を数えません。間隔が極端に詰まる時は半分まで戻ることを求め、雑音が大きい時は隣どうしの平均で見ます。
  向かない波: 基線が揺れる波、振幅の変わる正弦、しきい値まで戻る大きな揺れ。その時は足元に「約 14 回(数え方で 13〜15)」と出ます。高さを変えるか、短い区間で見てください。
- **简体中文**: 每次越过后，信号须回退噪声的 6 倍（不超过到该侧通常位置的一半）才计下一次。间隔过密时要求回退一半；噪声很大时改看相邻点的平均值。
  不适合：基线漂移、幅度变化的正弦、振铃回到触发高度的波形。此时底部显示“约 14 次（因计数方式而异：13～15）”，请更换高度或缩短记录。
- **繁體中文**: 每次越過後，訊號須回退雜訊的 6 倍（不超過到該側通常位置的一半）才計下一次。間隔過密時要求回退一半；雜訊很大時改看相鄰點的平均值。
  不適合：基線漂移、振幅變化的正弦、振鈴回到觸發高度的波形。此時底部顯示「約 14 次（因計數方式而異：13～15）」，請更換高度或縮短記錄。
- **한국어**: 한 번 지난 뒤에는 잡음의 6배(그쪽에서 평소 있는 곳까지의 절반 이하)만큼 되돌아가야 다음을 셉니다. 간격이 지나치게 촘촘하면 절반까지 되돌아가야 하고, 잡음이 크면 이웃 샘플의 평균으로 봅니다.
  맞지 않는 파형: 기준선이 흔들리는 파형, 진폭이 변하는 사인파, 트리거 높이까지 돌아오는 링잉. 이때 아래에 “약 14회(세는 방법에 따라 13~15)”가 나옵니다. 높이를 바꾸거나 더 짧은 구간을 보세요.
- **Deutsch**: Nach einem Durchgang muss das Signal um das 6-Fache seines Rauschens zurückgehen, höchstens um den halben Weg zu seiner üblichen Lage auf dieser Seite. Liegen Durchgänge viel zu dicht, wird der halbe Weg verlangt; bei starkem Rauschen zählt der Mittelwert der Nachbarn.
  Ungeeignet: driftende Grundlinie, Sinus mit wechselnder Amplitude, Überschwingen bis zur Triggerhöhe. Unten steht dann „etwa 14 Durchgänge (je nach Zählweise 13 bis 15)“; andere Höhe oder kürzere Aufzeichnung wählen.
- **हिन्दी**: एक बार पार करने के बाद सिग्नल को अपने शोर का 6 गुना (उस ओर की सामान्य जगह तक की आधी दूरी से अधिक नहीं) लौटना होता है, तभी अगला गिना जाता है। बहुत पास-पास होने पर आधी दूरी लौटना ज़रूरी है; तेज़ शोर में पड़ोसी नमूनों का औसत देखा जाता है।
  अनुपयुक्त: खिसकती आधार रेखा, बदलते आयाम की साइन तरंग, ट्रिगर की ऊँचाई तक लौटने वाला दोलन। तब नीचे लगभग संख्या और उसकी सीमा दिखती है; दूसरी ऊँचाई या छोटा रिकॉर्ड चुनें।

## Add a kind

A kind is two modules. The first needs no Qt and makes a message out of the value; the second draws it.

```python
# fullseye_view_swatch.py
import numpy as np

OPTIONS = ("colour",)


def pack(value, kind=None, data_kind=None, labels=False, append=False, title="", colour="#ff8800"):
    if kind != "swatch":                 # None = "not mine": the next kind is asked
        return None
    return {"kind": "swatch", "label": "", "meta": {"colour": colour}, "arrays": [np.zeros(1)]}
```

```python
# in fullseye_view_kinds.KINDS, before "picture"
"swatch": Kind("fullseye_view_swatch", "fullseye_view_swatch_pane", asked=False),
```

The second module has `pane_class(QtWidgets, QtGui, QtCore)`. It returns a widget class with the attributes `kind` and `COPIES`, the signals `painted(int)`,
`status(str)`, `said(str)`, `view_changed()` and the methods `set_content`, `describe`, `view`, `set_view`, `tool_actions`, `menu_actions`, `data`,
`marked`, `copy`, `save`, `release`. `PANE` in `fullseye_view_service.py` says what each of them does. Optional: `command(text)` with `COMMANDS` for
the action `do`, `wish()` for the size of a new window, `follow(pane)` for a link with another window.

- `asked=False` means: chosen only when it is named, or by an option that no other kind has.
- Add the modules to `py-modules` in `pyproject.toml`.
- `tests/test_view_kinds_2026_12_27.py` runs its rules on every entry of the table, also on a new one.

## The menu, the numbers and the choice of features

| What | In the window | Command, Python (`windows("do", NAME, what=...)`) and MCP |
|---|---|---|
| menu with all that the window can do | three lines at the left, F10 | - |
| numbers of the regions | `#` button, N | `numbers auto`, `on`, `off`; `--numbers off` |
| regions as outline, filled, not at all | menu View, O | `regions outline`, `fill`, `off` |
| which features, their order, sets with a name | button at the left of the table, Ctrl+K | `columns area,mean`, `columns NAME`; `--features NAME` |
| only these regions | - | `--labels 3,7`; MCP `labels: [3, 7]` |

The choice of features is kept in `windows.json` in the folder for data of the user (`FULLSEYE_WINDOWS` names another file). Regions may be as small as one
pixel: up to 2 million of them. Where they are smaller than a point of the screen the window shows how dense they are, and says so.

The names in conditions and commands are those of the features, also where the heading is shorter: `rect_length` (Length) and `rect_width` (Width) of the smallest rotated
box, `orientation_deg` (Orientation) and `rect_angle_deg`, both counter-clockwise from the x axis.

A condition such as `x > 500` leaves all rows in the table and makes those that fail pale; the button with the funnel, or `only on`, hides them. A dash means that
the shape does not decide the feature: outline, box, axes and direction of fewer than 3 pixels, the circularity of fewer than 9, the direction of a square. These rows are
last when sorted and do not meet a condition on that feature; the line at the foot says how many they are.

### A condition without knowing the names

| What | In the window |
|---|---|
| list of all names: heading, name in a condition, smallest and largest value now, meaning; a click writes the name into the field | "List of names" beside the field, Ctrl+M. Pale: not in the table now; using it adds the column |
| the names below the headings of the table | menu, View |
| build the condition in rows: feature, comparison, numbers, histogram with handles | "Build a condition", Ctrl+B. Every row can be switched off for a moment, and says how many regions it alone removes |
| from a value in the table | right mouse button on the cell: at least, at most, close to this value |
| names, signs and words while typing; a name with a mistake is put right with a click | Down in the field, Tab takes the first one |
| condition from samples | K marks the selected regions to keep, X those to remove; then "From samples" in the board |

| plain words, `面積が200以上で、丸い順に3個`, `area at least 200 and no holes` | in the field; the line below shows how it was read and how many regions remain, Enter takes it |

Plain words are read by fixed rules on this computer (`fullseye_view_spoken.py`), in the seven languages of the window. A word that is not known, or a sentence with two
meanings, is asked back and never used in part. "Large" or "round" without a number gets a border from the data, the third of the regions at that end, and says so.
The command `where` and `show(..., where=...)` take the words, too, but no such guess: the message names the condition to use.

The field, the board and the histograms show one and the same condition. What is no row, such as `area / perimeter > 2`, stays in the board as text and is not
changed. The field also takes the headings in the language of the window, `かつ`, `and`, `&&`, `≥`, full-width signs, and `+ - * /` and `abs()`; what is copied has the
English names. One reader, `selectcond.py`, reads the conditions of the window and of the commands, Python and MCP.

### Choose by overlap

Right mouse button, "Choose by overlap": take the selected regions as the reference area, or draw a rectangle, a circle (from its middle) or an outline in the picture, and
keep what overlaps it, what lies completely in it, or what does not overlap it. The condition gets `pattern_overlap > 0`, `pattern_overlap_share == 1` or
`pattern_overlap == 0`; the rest of it stays. The table gets the two columns: pixels in the area, and their share of the region. The area is a dashed line in the picture
(a box around regions).

| Command (`windows("do", NAME, what=...)`), option `pattern=` without the last word | |
|---|---|
| `pattern rect 10,20,300,200 overlap` | first column, first row, width, height |
| `pattern circle 120,80,40 inside` | centre and radius |
| `pattern polygon 10,10 90,15 50,80 apart` | corners; several areas with `;` between them |
| `pattern regions 3,7 overlap` | the regions 3 and 7 themselves stay, too: they overlap themselves |
| `pattern off` | removes the area, the two columns and what the condition said about them |

A region that only stands beside the area, without a common pixel, does not overlap it. In a label image regions never overlap each other; with masks or lists of regions that
do, every region is counted with all its pixels. The numbers are those of `object_table(regions, pattern=mask)`, and `object_select` takes the same condition.

### Ranges from good and bad samples

1. Select good regions and press `K`, select bad ones and press `X`: at least five good ones and one bad one. In the histograms a good sample is a tick from the top, a bad one
   a cross at the foot.
2. Open "Build a condition" and press "Ranges from samples". "miss × 5" says that a bad part that passes costs as much as five good ones thrown away. The window goes on
   working; the button stops the calculation.
3. "Use it" puts the ranges into the condition and the histograms. Move their ends with the mouse: the line below counts the good samples dropped and the bad ones missed.
   Nothing changes your ranges until you ask again.
4. Two conditions are used together: the ranges that divide good from bad (in the field), and the ranges in which the good samples lie (`known ...`, the line with ×). Outside
   of the second a region is unknown, whatever the first one says: a new kind of fault would pass otherwise. Unknown regions are orange with a question mark and have a count
   of their own; one that you have marked with `X` is bad, not unknown. Neither passes. "Copy the condition" and the command to repeat contain both.
5. "Samples to look at again" are good samples far from the others, the farthest first. They may be bad, or the good parts vary that much. A click on a number selects the
   region; press `X` or remove its mark if it is wrong, and calculate again.

The numbers in the answer are those of samples that were held back from the calculation. When there are too few for that, the answer says so. "The distance divides better"
means that single ranges are not enough here: use `mt_optimize` and its distance. Position and direction of a region are not used.

### The next picture

A condition, the limits, the selection and the order stay for the next result of the same kind: without a name, with a name that differs only in its number (`part_01`,
`part_02`), or over the same picture. For other things (`screws`, then `pills`) they are removed; the line below names what was removed, and going back to the earlier result
brings it again. "Keep the condition for every new picture" in the menu, or `hold on`, keeps them always.

### The span in a histogram

| Mouse | What it does |
|---|---|
| on a handle (arrows to both sides) | moves that end |
| inside the span (hand) | moves the span and keeps its width; it stops at the ends of the data. A span open on one side moves its one end |
| outside | a new span |
| with Ctrl | ten times finer |
| with Shift | the same for the limits (red, dotted, hollow handles) |
| click, or F2 | the histogram large, with two number fields; arrow keys move the end, Down goes to the next handle |
| Esc while the button is down | everything as before |

Directions go round: `orientation_deg in [80, -80]` is the span across the end of the axis. Limits cannot go round.

A distribution of two pictures (`joint`) has at most 255 steps along each side. An 8-bit picture that uses all 256 values therefore has the values 0 and 1
together in its darkest step.

## Where the buttons, the small pictures and the cube are

All are chosen in the menu under View, with the right mouse button on them, or (last items) with the right mouse button in the content. One choice holds for all windows
and is remembered in `windows.json` (parts `buttons`, `list` and `cube`).

| | Side | Shown |
|---|---|---|
| buttons | automatic (default), top, bottom, left, right | always (default), or hidden until the mouse comes to the edge |
| small pictures of the last results | bottom (default), top, left, right | from two results on (default), always, or hidden until the mouse comes to the edge |
| cube of a 3-D window | top right (default), top left, bottom right, bottom left | always (default), or hidden until the mouse comes to its corner |

The automatic side is top or left, never bottom or right:

- A picture and a film: the side where the picture becomes larger. The side changes only when that makes the longer side of the picture at least 10 pixels larger, so that it does not jump at
  the limit. While the picture is enlarged by the person nothing moves.
- All other kinds (`RULES` in `fullseye_view_tools.py`): the rule of the panels of Fullseye Studio, from the shape of the room.
- Left is not taken when the column would have to fold buttons that fit into a row.

What is hidden leaves a thin line at its edge. It comes over the content: size, place and scale of the content stay. It comes when the mouse stays at the edge for 0.15 s (not while a
button of the mouse, Ctrl or Shift is held, and after a click there only when the mouse has left the edge once), with Tab for the buttons, with the arrow keys for the small pictures, and with a touch. It goes half a second after the mouse has left. At
the same edge the small pictures are outside and the buttons inside of them, and both come together. A new result lights the line of hidden small pictures and opens
nothing. A pin or "always in front" that is on stays visible as a small sign.

The cube stands beside the axes, the scale, the colour scale and the place of hidden buttons. Hidden, it leaves three thin lines that turn with the view; it does not go
while it is held, and does not come while the solid is turned. The part is `fullseye_view_nook.py`: any small widget over a content can use it.

A new kind of window needs an entry in `RULES`, and a pane with a content of fixed proportions a method `shown()`: the size of that content.

## What lies over the content

Everything below can be hidden by kind. The menus list only what there is in the window at the moment.

| Window | Laid over the content (`name`) |
|---|---|
| picture | cross or rectangle (`mark`), regions of a linked table and what is selected in a linked distribution (`selection`), borders and values of large pixels (`grid`), colour bar (`colours`) |
| regions | colours and outlines (`regions`), numbers (`numbers`), what is selected (`selection`) |
| 3-D | cross (`mark`), axes (`axes`), scale bar and the factor of the heights (`scale`), colour bar (`colours`) |
| distribution | selected range (`selection`), legend (`legend`) |
| graph | legend (`legend`), lines of the limits (`limits`) |
| timing | legend (`legend`), lines of the limits (`limits`), selected bar (`selection`) |
| lens | names of surfaces and glasses (`names`), dimensions (`dimensions`), scale bar (`scale`), selected surface or ray (`selection`) |
| diagram | selected and found elements (`selection`), lines of the time (`time`), overview (`map`) |
| film | cross or rectangle (`mark`), captions (`captions`) |
| text, table, number | nothing |

- The eye (H) hides all, and brings back the combination from before. It stands left of the pin, in the title bar or in the row, and goes first when there is little room;
  the key and the menus stay. It is pale when there is nothing to hide.
- The choice belongs to the window: the next result in it keeps it, a new window shows everything.
- "Tidy for a screenshot" (Shift+H) hides the buttons, the small pictures and the cube, too, and is not remembered. Esc, the right mouse button and the eye end it.
- "Copy as seen in the window" has what is shown, never the buttons, the cube or what follows the mouse. "Copy only the original picture" never has any of it. A file name
  such as `result.seen.png` saves the picture as seen.
- The numbers of the regions are the same switch as "Numbers" in that window.

Calls: `show(x, overlays=...)`, `windows("overlays", "W1", what=...)`, `fullseye show --overlays ...`, `fullseye windows overlays W1 ...`, and the same in MCP. The words:
`none`, `all`, `back`, `tidy`, names alone for only these (`"legend scale"`), or changes (`"legend off, scale on"`, `"-legend +scale"`).

A new kind of window takes `fullseye_view_overlays.Overlays` as a second base class, says in `present()` what there is, and asks `name in self.hidden` where it paints.

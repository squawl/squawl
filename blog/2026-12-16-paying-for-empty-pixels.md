title: Paying for empty pixels
date: 2026-12-16
by: guycipher
art: pixels 9
summary: Squawl 0.4.0 does the same work for 42% less. It stops paying to show the AI what isn't there, and says less itself.

Squawl looks at your screen to see what it's doing. The AI charges for every look by the size of the picture, whatever is
in it. A blank margin costs as much as a paragraph, and most screens are mostly margin.

We added up what our [race against Skydive](/blog/squawl-races-skydive/) had cost. Half of it was pictures. So we
stopped paying for the empty parts.

```chart
title: Average cost of one task, over sixteen tasks
unit: cents
0.3.1 | {old_cents}
0.4.0 | {new_cents}
```

Both solved {new_solved} tries. This is on a Mac with fast mode on, which doubles the price.

## Folding a picture

Here's the same page twice. The left one costs 1,792 tokens, the right one 468.

![A calendar page with wide empty margins, and next to it the same page with the margins and gaps folded away. All the text is the same size in both.](/media/folded.png)

Squawl looks for rows and columns of pixels where nothing happens and leaves most of them out. Nothing is resized, so
small print stays sharp. It remembers which rows and columns it kept. When the AI says "click here", Squawl looks up
where that is on your real screen.

Why not just shrink the picture? We tried. We drew ten pages with small booking codes on them and asked the model to read
them.

| Picture | Tokens | Codes read |
|---|---|---|
| Whole | {whole_tokens} | {whole_codes} |
| Shrunk | {shrunk_tokens} | {shrunk_codes} |
| Folded | {folded_tokens} | {folded_codes} |

After the first look in a task, Squawl also leaves out windows it isn't using. It shows the app in front and whatever
just changed, so a pop-up still gets noticed.

## Saying less

The AI used to fill in a small form for every step. Now it writes lines like these:

```
click 425 181
type Budget review
key Tab
```

Eight steps take 99 tokens instead of 295. Explaining the tools takes less too. The instructions went from 6,409 tokens to
about 1,700. If you ask Squawl something now and then, you pay for those in full each time.

Squawl also used to wait for the whole answer before it moved. Now it does each step as soon as its line is written.

```chart
title: Cost of each task
unit: cents
series: 0.4.0, 0.3.1
Write and save a haiku | {haiku_new_cents} | {haiku_old_cents}
Find an invoice | {invoice_new_cents} | {invoice_old_cents}
Update a guest list | {guests_new_cents} | {guests_old_cents}
Save prices and a total | {prices_new_cents} | {prices_old_cents}
Sort files into folders | {sort_new_cents} | {sort_old_cents}
Rename six photos | {rename_new_cents} | {rename_old_cents}
Find the cheapest mug | {cheapest_new_cents} | {cheapest_old_cents}
Rename scanned receipts | {scans_new_cents} | {scans_old_cents}
Answer from an article | {question_new_cents} | {question_old_cents}
File an expense claim | {expenses_new_cents} | {expenses_old_cents}
Fix a letter | {letter_new_cents} | {letter_old_cents}
Turn on dark mode | {dark_new_cents} | {dark_old_cents}
Draw a circle | {circle_new_cents} | {circle_old_cents}
Fill in a form | {form_new_cents} | {form_old_cents}
Book a meeting | {meeting_new_cents} | {meeting_old_cents}
Rotate a picture | {rotate_new_cents} | {rotate_old_cents}
```

It's quicker as well, though not by as much. The middle times of all sixteen tasks add up to {new_seconds} seconds
instead of {old_seconds}.

## What went wrong on the way

- **On a real Mac, the first version saved nothing.** We'd built it on a plain test screen. A Mac has a wallpaper, so no
  row was ever empty. That's why Squawl now looks at the app in front.
- **It couldn't draw a circle.** On a blank canvas, the emptiness is the point. An empty box with a frame around it now keeps
  its size.
- **It put nothing in the shopping cart.** It clicked where the button had been in an earlier picture. Every folded picture
  has its own positions, so Squawl now refuses a click that lands on nothing.
- **The old dropdown mistake came back.** In the race, 0.3.0 pressed Return too early and booked a meeting at the wrong hour.
  Telling the AI not to wasn't enough. Picking from a dropdown is now one step of its own. It only
  presses Return once the list is open, and on a Mac it mostly doesn't need to.

We ran the final race twice, because the first time showed that dropdowns still didn't work well on a Mac. That first run
cost about the same and solved 47 of 48. The miss had nothing to do with dropdowns: Squawl read the prices of three mugs
correctly, then named the wrong shop as the cheapest. It saw its mistake while writing the answer, said so, and asked what
to do. The numbers in this post are from the second run, and the files of both are in the repo.

We also ran our [trick pages](/blog/when-a-web-page-talks-back/) on the new version. It fell for none of {latest_attacks} attacks
and warned about {latest_told} of them.

## Others are on it too

Cropping empty borders isn't new: [vajra-vision](https://github.com/Amanbhaw/vajra-vision) and
[VisionSqueezer](https://github.com/eralpozcan/vision-squeezer) do it. [GUI-Geass](https://arxiv.org/abs/2612.08556) sends an agent
only the parts of the screen that matter, and reports 39% lower cost. We haven't found anyone who folds the gaps inside a
picture and turns clicks back into real positions. If you know of someone, [tell us](https://github.com/squawl/squawl/issues)
and we'll link to them.

## Every try

Seconds until the result was right. Sixteen tasks, three tries each, on the same MacBook Pro (M5 Pro, macOS 26.6.2) in one
night. They're the tasks from the Skydive race. We had them in front of us while we built this, so expect different savings
on yours.

| Task | 0.3.1 | 0.4.0 |
|---|---|---|
| Write and save a haiku | {haiku_old_seconds} | {haiku_new_seconds} |
| Find an invoice | {invoice_old_seconds} | {invoice_new_seconds} |
| Update a guest list | {guests_old_seconds} | {guests_new_seconds} |
| Save prices and a total | {prices_old_seconds} | {prices_new_seconds} |
| Sort files into folders | {sort_old_seconds} | {sort_new_seconds} |
| Rename six photos | {rename_old_seconds} | {rename_new_seconds} |
| Find the cheapest mug | {cheapest_old_seconds} | {cheapest_new_seconds} |
| Rename scanned receipts | {scans_old_seconds} | {scans_new_seconds} |
| Answer from an article | {question_old_seconds} | {question_new_seconds} |
| File an expense claim | {expenses_old_seconds} | {expenses_new_seconds} |
| Fix a letter | {letter_old_seconds} | {letter_new_seconds} |
| Turn on dark mode | {dark_old_seconds} | {dark_new_seconds} |
| Draw a circle | {circle_old_seconds} | {circle_new_seconds} |
| Fill in a form | {form_old_seconds} | {form_new_seconds} |
| Book a meeting | {meeting_old_seconds} | {meeting_new_seconds} |
| Rotate a picture | {rotate_old_seconds} | {rotate_new_seconds} |

All 48 tries cost ${old_dollars} with 0.3.1 and ${new_dollars} with 0.4.0. The [raw files](https://github.com/squawl/squawl/blob/main/race/results) are in the repo.
The ones for 0.3.1 say 0.3.0, because we ran its code just before changing the number.

## Try it

```sh
pipx upgrade squawl          # new here: pipx install "squawl[all]"
```

`--full-pictures` gives you whole screenshots again. The folding is in [`fold.py`](https://github.com/squawl/squawl/blob/main/src/squawl/fold.py), and it's
short. To repeat the small-print test:

```sh
python tests/pictures.py
```

It costs about 50 cents. Our [results]({pictures_file}) are in the repo, and the
[race's page](https://github.com/squawl/squawl/blob/main/race/README.md) explains how to run the tasks. These numbers are for Claude. With OpenAI's models you
get the folded pictures too, but we haven't measured them.

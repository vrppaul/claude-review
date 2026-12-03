# TODO

Roadmap for the review-experience overhaul. Each item is one commit with its
tests. Remove items when done — don't check them off.

## Left from the overhaul

- [ ] `feat(ui)`: mark where a thread would be, in the file it belongs to.
      The bar lists the threads a narrower base cannot draw and takes the
      reader to any of them, so none is stranded — but inside a file that is
      on screen, one hanging on lines this base leaves out shows nothing at
      all. A dashed stub at the top of that file was drawn on the canvas.
- [ ] `feat(cli)`: say what is still waiting on this side. `catch-up` prints
      the whole review as an index; what an agent actually needs between
      turns is the short list — questions asked and not answered, panel
      messages taken and not closed — so it can check itself rather than
      leave a message hanging with a Take back button on it. Found by
      leaving one hanging: answering "first" without naming the message
      never closes it.

- [ ] `perf(review)`: opening a review stages the working tree twice — the
      command line reads the diff from one staging, and the review takes it
      again from another to leave round one's mark. A retake already serves
      what changed, the diff and the new mark from one staging; the opening
      could hand its staging on the same way.

- [ ] `test(ui)`: the base picker has no component test — the filter, the
      three sections, the loading and empty states, the error line, and
      whether a row says its size or its age. Nor do the marks it produces:
      the dot in the tree, the chip in the file header, "Show what changed".

- [ ] `build(page)`: `pnpm build` warns of a chunk over 500 kB: mermaid's
      langium parsers (630 kB), fetched only by the kinds of diagram mermaid
      parses with them (architecture, git graphs and others), never by a
      flowchart. Leave them out of the build if mermaid lets it be done
      cleanly, as elkjs is; the warning's limit is not raised to hide it.

- [ ] `refactor(ui)`: draw the file read alone's wait and failure with
      `lib/ui/ReadingOrFailed`, as the name lookup, its window and a run's
      history draw theirs: `FileAloneView` lays out its own failure and
      Try again under its bar, the fourth copy of that block.

- [ ] `fix(ui)`: a file's bar cuts a long path while what became of the
      file is still said in a word: the word gives way only where the bar
      is narrower than 40rem (`section-bar`), so between that and a path
      too long for the bar the name is cut first, against "words give way
      first". The order wants the word to go wherever the path would be cut.

- [ ] `feat(ui)`: let a turn be deleted. A comment can be removed and a
      thread resolved, but a reply — the reader's or the author's — stays
      whatever it says. A duplicate answer has no way out of the thread.

## Bugs

- [ ] `fix(server)`: a file git takes for text may hold a NUL past its
      first 8,000 bytes, and the read callback that feeds a parse
      (`services/code_names/reading.py`, `_parsed`) hands tree-sitter
      nothing past it, so no name after it is read.
- [ ] `fix(test)`: `tests/e2e/test_name_lookup.py`,
      `test_the_first_ctrl_click_on_the_line_arrived_at_opens_where_its_name_is_defined_and_used`,
      failed twice in about forty whole runs and passes alone; the cause is
      not found. Measured: after "Go to symbol" the page calls `focus()`
      once, and a press that lands before that call opens a pane the
      arrival then takes the keyboard from.
- [ ] `fix(ui)`: a press with the lookup's key on the `$` of `$state` asks
      nothing: the page's word is letters, digits and `_`
      (`utils/code-words.ts`), and only a word it finds is asked of the
      server.
- [ ] `fix(ui)`: an empty text file read alone draws its bar and nothing
      under it: it comes as one hunk of no lines, which `FileNotes` takes
      for lines to draw.
- [ ] `fix(ui)`: in a window narrowed to 900 px with both side columns
      open, the agent's panel lies over the reading area from 521 px: a
      file's "Put away" and whatever is centred in the area stand under it,
      in the change's files as in a file read alone.
- [ ] `fix(ui)`: with the keyboard on a thread's fold toggle, or on a line's
      number, `u` folds the file it stands in and leaves the keyboard on
      nothing (BODY), with less motion asked for or not; page.md says what
      remains takes it. Found by the review of chunk 8's last motion, older.
- [ ] `fix(server)`: two reviews running at once can lose one another's
      change to a record about the reader. The lock that makes changes to
      a record one after the other is each review's own
      (`ReaderRecordService._changing`), and every review is a process of
      its own: one keeping the release a reader was shown while another
      keeps that Story was introduced can both read `guide.json` before
      either writes, and the second puts back what the first changed. The
      settings, several choices in one file, have the same gap.

- [ ] `fix(cli)`: three usage errors print what the command was handed as
      it was written — a field's name from the story's document, the text
      given for `--lines`, the story file's path — so a terminal's control
      sequence in any of them reaches the terminal. Whatever the reader or
      the repository wrote goes through `terminal_text`; what the agent
      hands a command does not.
- [ ] `fix(cli)`: a value the review's own rule refuses is said with
      pydantic's "Value error, " before the review's words: "Value error,
      says nothing", "Value error, the range runs backwards", and the same
      before a story's lines that name none.
- [ ] `fix(cli)`: `point --lines 0` says "Input should be greater than or
      equal to 1" twice, once for each end of the range.
- [ ] `fix(ui)`: `]` pressed twice with the keyboard on a line goes to the
      same section twice. The section the reader is in is the one holding
      the keyboard before the one in view (`FileSections.current`), and a
      jump moves the screen and leaves the keyboard where it was. `[` the
      same. Read in the code, and seen in a browser by the second review
      of the story's page.
- [ ] `fix(ui)`: `k` brings the line above to the top edge of the reading
      area, under its file's sticky header, and deep in a chapter of a
      story under the chapter's bar too (`dom/keyboard.ts`, `moveByLine`).
      Read in the code, not looked at in a browser.
- [ ] `fix(ui)`: a file the page was taking the reader to stays the one
      being read after a thread in another file took them instead — a
      file shown, then `n` within the frames before it comes to rest —
      until the reader scrolls on: the band is handed back once they are
      at rest, and nothing crosses it until they move
      (`dom/reading-band.svelte.ts`).
      Read in the code, not looked at in a browser.

- [ ] `fix(ui)`: what the browser noted of a section before it was taken
      back, and says after, is counted as crossing the band where the
      section still stands on the page, and stays counted until the area is
      watched anew (`dom/crossing.ts`): no file is then said to be read
      while that section comes first of those counted. Read in the code,
      not seen in a browser.

- [ ] `fix(ui)`: ending a review no agent is attached to, Send says every
      thread goes ("Finish review (2 comments go with it)", `going` in
      `FinishReview.svelte`) while the end sends only what the agent does not
      have (`Submission.submit` sends `threads.unsent`): a thread that went
      with a round, or by Ask agent now, before the agent left is counted and
      not sent. One fact should give both; what the end carries is the
      owner's to say.
- [ ] `fix(ui)`: a thread deleted while a round is on its way is not brought
      back by the review's word of what the agent has (`Threads.agentHas`
      maps only the threads held), while a reply deleted then is
      (`asTheAgentHasIt`, `api/thread-wire.ts`); the agent's answer in that
      thread is then dropped (`receiveReply` finds no thread).
- [ ] `refactor(api)`: what the agent has of each thread, as the API says
      it, is made twice — `{thread_id: ThreadAsHanded.from_domain(has)}` in
      `presentation/event_pushes.py` and in `routers/page.py` (`held_threads`).
- [ ] `refactor(rounds)`: whether a reader's message is answered is decided
      twice: by the page pairing ids (`awaitsAnswer`,
      `review/conversation.svelte.ts`) and by the server (`_answers`,
      `services/review/conversation.py`). It belongs on the server, said on
      `SaidInPanel` as a round's end is on `RoundInPanel`.
- [ ] `fix(ui)`: the round's pane says "round N" on a thread the agent
      raised (`FinishReview.svelte`), which its bar never says
      (`ThreadBar.svelte`: it went out with nobody's round).
- [ ] `fix(ui)`: with two pages open, each gives an answer of the agent's an
      id of its own (`Threads.receiveReply`, `#turnIds.next()`), and what the
      agent has is matched to the page's turns by id (`turnsTheAgentHas`), so
      one page may take another's turn for its own. Read in the code, not
      reproduced.
- [ ] `fix(ui)`: "Not now" on the tour's offer leaves the keyboard on Help
      (`open-help`), one stop before the control the reader pressed. Seen by
      the review of chunk 7 part 1; why, not traced.
- [ ] `fix(ui)`: on a Mac the page names the keys of a PC: the hints and
      the help write `Ctrl+Enter`, `Ctrl+Shift+Enter` and `Alt+Enter`, where
      the reader presses Cmd and Option. `keymap.ts` reads Cmd as Ctrl, so
      the chords work; only their names are wrong. Every name comes from
      `chordName`, by `MODIFIER_NAMES` (`keymap.ts`): that table is the one
      place to name them for each platform.
- [ ] `fix(ui)`: with the comment field's hint at `Ctrl+Enter adds,
      Alt+Enter asks`, its row of acts wraps at 461–500 px (a 615–655 px
      window with both columns as rails), and Add to review drops alone to a
      second line; the shorter hint wrapped below 460 px. The owner's call,
      2026-11-10: left as is until the page is made for small screens.
- [ ] `fix(anchors)`: a thread on a file the change then renames loses its
      file. Following looks for the thread's path, which the take holds no
      more, though the diff holds the file under its new name with
      `old_path` saying where it was: the thread should go with the file.
- [ ] `refactor(server)`: a plain file of a review of files, and a
      transcript's entry, is a `DiffFile` with `status=ADDED`
      (`services/whole_file.py`): what became of it in a change, said of a
      file no change made. The page hides it (`FileRow` is handed no status
      outside a diff). What is read whole wants a model that says only what
      it is, as `FileOfTake` does.

## The story, from the reviews of its server side

- [ ] `fix(cli)`: `story` says "0 lines not in the story (docs/logo.png)" of
      a file the change shows no line of — binary, too large, only moved.
      Say such a file apart from lines left out.
- [ ] `docs(story)`: `PlacedFile.left_out` takes runs that share no row —
      the story's checks refuse a line told twice before it is asked — and
      does not say so.
- [ ] `test(story)`: the test that a story is told off the event loop waits
      three turns of the loop and then looks. That the telling runs in
      another thread is the fact, and a test of that needs no count.
- [ ] `refactor(story)`: a told story is frozen, and the rows its pieces
      show are the take's own `DiffLine`s, which are not.
- [ ] `fix(story)`: a story told while the working tree has moved on from
      the take on screen is checked against the take, and nobody is told.
- [ ] `fix(cli)`: `story` prints every file it left out on its one line.
- [ ] `feat(story)`: a step of a file renamed between two takes stands
      nowhere: the diff between them finds the rename, and nothing follows
      the step to the new name.

## The story, on the page

- [ ] `fix(ui)`: the story's title, lent the keyboard where what was said
      under its round goes with no act in its place (the story told again,
      or asked for with no agent attached), draws its ring `--spacing(2)`
      off it (`.cr-lent-keyboard`, `main.css`), and the ring's lower edge
      strikes through the round, which stands `--spacing(0.5)` under the
      title.
      Seen in a browser, in both themes.
- [ ] `refactor(ui)`: three effects hand the keyboard on as the story's
      wait changes under it, each written its own way: `StoryView` (from
      the wait to the story told), `StoryWaiting` (from one wait to the
      next) and `StoryHead` (what is said under the round). Each looks,
      before the page redraws, at whether what it drew held the keyboard,
      and gives it to what is drawn in its place.
- [ ] `fix(ui)`: a story the reader asks for by hand whose request fails
      is said in the panel and nowhere else. The page goes on holding no
      asking, and the story view goes on saying "Asking the agent for a
      story", with the files as the one way on (`StoryWaiting.svelte`).
- [ ] `fix(ui)`: a story the page reads only as it catches up, told in a
      gap the review could not hand over, is held and never offered under
      the switch: the page notes a story as arrived unseen only where it
      heard it being told (`ReviewStory.readAnother`).
- [ ] `fix(ui)`: at 420 pixels the reading area stands one pixel lower
      while the Story segment says "writing" than while it says "Story":
      the dots that breathe in place of its icon make the header's first
      row a pixel taller. Measured by an independent review, in a look.
- [ ] `fix(ui)`: at 420 pixels the reading area is 789 pixels tall in Files
      and 821 in Story: the header wraps a third row in Files, for the base
      picker, so a switch between the views moves the reading area 32
      pixels. Measured by an independent review, in a look.
- [ ] `fix(ui)`: a node of the story's diagram takes the reader to its
      chapter and leaves the keyboard on the node, out of sight, so the
      next Tab scrolls back (`StoryDiagram.svelte`, `parts.goTo`); a way
      to a chapter on a piece's head hands it on (`parts.takeTo`). Read in
      the code by the review of chunk 7 part 2, not run.
- [ ] `fix(ui)`: deep in a chapter, the step its bar and the contents say
      is being read changes late. The band that says which section is read
      begins at the top of the reading area (`dom/reading-band.svelte.ts`),
      behind the bar: a piece whose last rows are behind the bar is still
      the one read. Read in the code, not looked at in a browser.
- [ ] `feat(ui)`: a step the reader is taken to stands right under the bar
      of its chapter, or under the page's header, with no room above its
      reason.
- [ ] `refactor(ui)`: what is being read has three names: `fileInView` and
      `sectionInView` in `FileSections`; `beingRead` in `ReadingParts` and
      in what keeps whatever announced itself for both
      (`dom/announced.ts`); and `earliest` in the band they are read in
      (`dom/reading-band.svelte.ts`).
- [ ] `fix(ui)`: when the whole review cannot be put back for a thread or
      a file the reader asked for, the files come on screen and the bar
      says why, and the keyboard is left on nothing.
- [ ] `fix(ui)`: a button of a chapter's bar that goes while the bar stays
      drops the keyboard it holds. The bar hands the keyboard on only when
      the whole of it goes (`ChapterBar.svelte`); the way to the chapter
      after goes alone when the reader is at once deep in the last chapter,
      no head having crossed the screen. Seen in a browser: the keyboard
      on that button deep in chapter 2 of 3, the area scrolled at once to
      deep in chapter 3, and the keyboard is on the page itself.
- [ ] `fix(ui)`: a line key pressed with the keyboard on a button that is
      kept in sight counts from where the button stands in the document,
      not on screen (`steppedTo`, `dom/keyboard.ts`): from a chapter's bar
      it lands on the first line of the story, and from a file's header
      kept over the middle of its file, on that file's first line. Read in
      the code, not looked at in a browser.
- [ ] `refactor(ui)`: whose numbers a drawing's lines carry is named
      `'the-reviews'`, `'a-narrower-bases'` (`anchors/numbering.ts`):
      possessives with the apostrophe gone.
- [ ] `refactor(ui)`: where a thread hangs is said twice: `#hangsHere` in
      `components/line-commenting.svelte.ts`, over the lines a drawing
      places, and `fileDraws` in `anchors/placement.ts`, over the diff's
      rows, for the narrower base's notice and the story's pieces. They
      differ on the old number of a kept line, which the diff's rows carry
      and a drawing places on the new side only: `fileDraws` counts a
      thread on it as drawn, and it hangs under no line of the drawing.
- [ ] `refactor(ui)`: a failed request for a diff is said three ways: an
      `Attempt` in two notices, `changedSinceFailed` in `FileSection`, and
      what the diff itself keeps of the whole review not put back.

## Left from the quality-of-life work

Each waits on the owner's word; asked on 2026-11-23, not answered yet.

- [ ] `fix(ui)`: Back from the agent's jump out of the story. A file the
      agent shows that the story does not draw brings Files on screen and
      notes no Back (`Navigator.#noteComingInto` notes only a file read
      alone). Note Back whenever a jump changes the view on screen.
- [ ] `fix(ui)`: a late answer landing inside a fold leaves rows that fold
      one turn each, "Show 1 earlier reply". Keep them (nothing moves under
      the reader), or show a one-turn run at once.
- [ ] `fix(ui)`: "Back to step 2.6" sets the step in the code font, as the
      way back sets every place's name (`cr-ui-back-to-place`). Keep it, or
      set titles and steps in plain type and paths in code.
- [ ] `style`: `story_telling.py` `_as_told_step` and `_cut_again` hold
      `StepNow(...)`'s arguments on one line; a trailing comma would set one
      to a line, which the owner asked about.

## Findings on added lines, beside the chunks planned

What the server's first two chunks left that no later chunk of the design
names.

- [ ] `feat(findings)`: a detector says which files it could not read (a
      parse given up), as the design's `Detected.unread`: the built-in one
      now finds nothing in such a file, which a finding judged fixed would
      take for its line made right. Comes with FIXED.
- [ ] `perf(findings)`: every take reads each blob with added lines again,
      though the built-in detector holds what it found in each content: a
      retake of 10 files in a change of 410 takes 150–220 ms, most of it
      reading. A detector that asks for content only where it has none
      held would read 10.
- [ ] `feat(findings)`: nothing holds a detector to rule ids that start
      with its own source; the built-in one writes them so. The wrapper of
      a detector from an entry point drops any other, with a WARNING, as
      the design's later sources say.

## Finding your way in a review

The owner's idea of 2026-11-18, a language server built in to find a name
and where it is used, and what came of thinking it through: what a reader
asks of a change, and what the review cannot answer yet. None is designed.
The order proposed is Back from every jump, then the uses of a name, each
ready for the next; the rest in any order.

Where a thing is:

- [ ] `feat(ui)`: Back from every jump, not only to a line: going to a file
      (the agent's `show`, a file's row), a thread (n and p, a, the chips)
      or a chapter notes the place left, as going to where a check failed
      does.
- [ ] `feat(ui)`: one key to open a thing by its name: a file of the
      change, a function it touches, a chapter, a thread.

What a thing is:

- [ ] `feat`: what the server does not find yet. A Svelte component is
      defined by its file, which the lookup reports as no definition
      (`CommentThread` gave 13 places and none defining it); a loop's
      target and an import are no definition either.
- [ ] `feat`: a language server behind the same pane where the reader has
      one installed, its answers marked exact. One for each language, and
      slow to start on a large repository: never the only way.

What matters:

- [ ] `feat`: what is noise folded, with a count: lock files, generated
      files, a file only moved, a hunk only reformatted.

How far along:

- [ ] `feat(ui)`: find words across the whole change, folded files too. The
      page has only the tree's filter by path.
- [ ] `feat(ui)`: a ruler along the scroll that marks the threads, the
      unread replies and what was found, and a count of files read.

## The page's look, for later

The owner's list of 2026-10-15, after the story's UI round ("потом"): none
of it is built yet.

- [ ] `feat(ui)`: a review of the page itself, for its look. Behind a flag
      of `scripts/look.py`, the reader holds Alt, sees the element under
      the pointer named, clicks it and writes what is wrong with it and
      why. The thread hangs on that element, a third `AnchorKind` beside
      the lines and the story's words, and goes stale as a thread on a
      deleted line does when the element is gone. The agent reads the
      comment, the `cr-ui-*` parts from the pane down to the element (a
      fold's chevron reads as `cr-ui-row` › `cr-ui-icon`), its text, the
      theme, the window's size and a selector. The domain model changes:
      the owner's yes first. Open, his to decide: whether a comment leaves
      with the round (proposed: the agent rebuilds once for a batch) or at
      once. Later, his idea of 2026-10-20: a user's own front end in the
      review's window, commented the same way beside the agent's panel.
      Its hard part is reaching into a page served from another address:
      the review serves it under its own with its script added, or the
      user adds a plugin to their bundler, as visdiff does.
- [ ] `feat(ui)`: a board of the page's parts, each in every state, and of
      its colours, kept apart from the page: one place to see what there
      is, and to change it on the board itself. The design canvas of
      2026-10-20 drew it by hand (its Colours board, its sheets of
      states), so it ages with each change to the page; this one is drawn
      from the library's own parts and tokens. Open: how a change made on
      the board reaches the code.
- [ ] `feat(ui)`: say that the agent joined, where the reader sees it. The
      panel used to come out by itself when an agent turned up; once
      nothing moves but in answer to the reader, its rail's presence dot
      alone says it. Not designed.
- [ ] `feat(ui)`: the weights line behind a ring in the agent panel's
      head, its arc the agent's share of its context, as the canvas draws
      it. Waits for a way to learn that share: Claude Code hands it to its
      status line alone, so what an agent passes to `status --context` is
      its own words, or a guess. Until then the line stands under the
      panel's head.
- [ ] `feat(ui)`: folding over a fold's time. The canvas's motion note asks
      a fold's height to move with its chevron's turn; opening does (a
      folder, a thread, a list), folding goes at once, since what is folded
      is not drawn: it would have to stay drawn while it shrinks.
- [ ] `feat(ui)`: a new look for the rows of the tree of files, and a new
      design of the tree itself.

## The page's library, what its steps left

- [ ] `refactor(ui)`: the welcome, the tour and the feedback card keep
      their row of acts in what scrolls, where the news card keeps its in
      the pane's foot: in a short window their acts scroll out of sight.
- [ ] `refactor(ui)`: RawView and SplitView size each column twice, on its
      `<col>` and again on every `<td>` in it; under a fixed table layout
      the `<col>` decides. Drop the cells' widths once a browser shows the
      columns stand as they did.
- [ ] `refactor(ui)`: what every gate still lets through: a quiet or done
      notice bar on base-200; an opacity form such as `bg-warning/10` (a
      colour `tokens.css` never wrote); a mark whose corner and ground are
      split over two strings, or over a class and a stylesheet rule; a role
      or an element in a spread of attributes; a mark, a question or a
      heading drawn by `main.css` or by utilities; a round drawing of
      `main.css`, an avatar drawn there anew as much as a story's nodes;
      the story contents' axis laid out in `main.css` from Row's tokens;
      utilities held in a script's string and handed to `class={…}`, which
      no gate of a class list reads; a list's or a view's "nothing here"
      drawn by hand rather than with `EmptyNote`, muted words with room
      round them that no pattern tells from other words; a tour's name in
      a spread of attributes; a bar drawn by a rule of `main.css`, its
      raised ground and its rule across in one rule, which no stylesheet
      gate reads as a pair; a selector of another stylesheet reading the
      library's classes or the kept-in-sight role by a part of an
      attribute (`[class*='cr-ui-']`, `[data-role~='kept-in-sight']`); a
      raised ground or a comment's size written with a type hint in markup
      (`bg-(color:--color-base-200)`, `text-(length:--cr-comment-size)`); a
      row of acts with no primary or danger act laid out by hand rather
      than with `Actions`, which no pattern tells from a bar's controls (the
      chapter bar's ways, a thread's own); in a row of `Actions`, a button a
      snippet rendered into it draws, which the row's rules do not reach;
      a main act laid out by hand among other acts under an `{:else if}`,
      an `{#each}` or a `{#key}`; a turn of a conversation drawn with no
      avatar, as the panel's were on cards, which no import tells. A rule
      that each look class has one owner is to hold them.
- [ ] `refactor(ui)`: the colours DaisyUI's themes named keep its names:
      the line between surfaces, `--color-base-300`, the page's words,
      `--color-base-content`, and the words on a warning's and an error's
      fill, `--color-warning-content` and `--color-error-content`. The
      reading area, the columns and the cards stand on grounds named by
      what they hold (`--cr-ground-reading`, `-column`, `-card`), but a
      pane, a bar (the header, a column's, a file's, a hunk's header and
      gap), a button, a notice, code in a line of words and the story
      sketch's nodes still stand on `--color-base-100` or `-200`. Give each
      a ground by what it holds, as the canvas drew it, and the markup's
      utilities with it (`bg-base-200`, `border-base-300`).
- [ ] `feat(ui)`: whether a pane keeps its side while the page scrolls under
      it: one now opens the other way the moment it stops fitting.
- [ ] `feat(ui)`: whether a notice other than a broken part's announces
      itself (`role="status"`), and whether the end of a review, a notice
      like any other since `8fae66a`, should stand out more.

## Infrastructure

- [ ] Submit to the official Claude Code plugin marketplace
- [ ] `refactor`: names that abbreviate, against `.claude/rules/code.md`:
      `msg` for a refusal's words, 153 places under `src/` and `scripts/`
      (the name ruff's `EM` rule is answered with), and `tmp` in 3; in the
      page's tests, 99 names of one or two letters. No gate here reads a
      name of three letters or more.
- [ ] `line_span(start, end)` takes two numbers where `lines_named` gives
      back a `LineSpan`, so two callers take a `LineSpan` apart to say it:
      one shape, written twice.
- [ ] Move file reading out of `read_text_files`
      (`services/text_files.py`) into `repositories/`, behind an interface,
      the way `ImageService` keeps policy and `DirectoryImageStore` touches
      the disk. It reads files itself today.
- [ ] `refactor(server)`: three routes call two methods of the `Review`
      where the rule is that a route calls one (`.claude/rules/api.md`):
      GET /api/review (`presentation/routers/page.py:81-82`), GET
      /api/diff (`178-179`) and GET /api/versions (`192-193`).
- [ ] `refactor(scripts)`: a gate's fault is written twice: `scripts/faults.py`
      for the gates that read a file by its lines, and a `Fault` of its own
      in `scripts/check_instruction_files.py`, whose fault may be of a whole
      file and so has no line, with its own exit codes.
- [ ] What the prose gate does not read: a comment's length (503 passages
      over the rule's, which stay until a change rewrites them, so a gate
      would have to read only what a commit writes), and the page's
      comments under `frontend/`.
- [ ] The instruction-files gate reads a path only between two backticks
      on one line of prose (`scripts/check_instruction_files.py`): a path
      inside a fenced block, or one a Markdown link points at, is not held
      to being there.
- [ ] A file of instructions the reader may not open ends the
      instruction-files gate in an exception, `PermissionError`, where one
      that is a directory, a link to nothing or not UTF-8 is a fault said
      by name (`_read`, `scripts/check_instruction_files.py`).
- [ ] A script stopped while Python is still loading it ends by the signal,
      143 to a shell, where its docstring promises 130 from its own first
      line on: measured of a look, SIGTERM 0.03 s and 0.08 s after its
      start, against 130 from 0.11 s. It has made nothing by then. Hearing
      the signal sooner means a statement before the imports, which ruff
      refuses (E402), or imports inside a function (PLC0415).
- [ ] On Windows, a checkout without `core.symlinks` writes `CLAUDE.md` as
      a one-line file where it is a link to `AGENTS.md`, and the
      instruction-files gate (`scripts/check_instruction_files.py`) fails
      there.
- [ ] Before a release, decide whether `CLAUDE.md` and `.claude/` are left
      out of the sdist, which leaves out `/frontend` alone: whether PyPI
      takes an sdist that holds a symlink is not checked.
- [ ] `perf(server)`: GET /api/diff and GET /api/story build and write
      their whole body on every request, on the event loop: 7.3 and 5.0 ms
      for the change `scripts/long_change.py` makes (41 files), 45.7 and
      43.5 ms for ten of it (410 files), about 17 ms a MB. Writing each
      body once as it changes pays only for changes far larger.
- [ ] `perf(cli)`: every agent command loads `services/image_service`, and
      structlog with it, through `presentation/schemas/base.py`: about 71 ms
      of an import of some 245 ms, `schemas/agent.py` about 149 ms in all
      (`python -X importtime`, one run).
- [ ] `refactor(hosting)`: `hold_open` (`hosting/serving.py`) makes a
      `GitRepository` for every kind of review and hands it to
      `host_review`, where only a review of a change reads it
      (`content_source`): a review of files or of a conversation is made a
      git reader it never calls. Making one only for a change would choose
      the source by kind in two callers, `serving.py` and the tests'
      `hosted` (`tests/helpers.py`), unless the choice moves with it.
- [ ] `refactor(ui)`: the page still says "the wire" for what the API
      takes: `lib/api/thread-wire.ts` and its `threadOnTheWire`,
      `Threads.onTheWire`, and comments elsewhere under `frontend/src`,
      left when the server's layer became `presentation/schemas/`.
- [ ] `fix(server)`: a read of git takes its failure for an answer:
      `_commit_named` reads `rev-parse --verify` exiting 128, outside a
      repository, as naming no commit, which the reader then sees as an
      unknown version (`repositories/git_repository.py`). Exit 1 is the
      answer; anything else should raise, as `checked_out` does since
      8800edb.

## Logic the page holds that the server could: after everything else

From an audit of the page on 2026-10-22, checked in the code where marked.
The owner put it after the rest of the work.

- [ ] `refactor(review)`: a message taken back in the panel is told to no
      other page (`Review.take_back`, `services/review/review.py`, pushes
      nothing; checked), and the page marks it by its own clock
      (`conversation.svelte.ts` `cancel`): a second tab shows the agent at
      work on it. A push with the server's moment. Small.
- [ ] `refactor(review)`: the page stamps the moment of what the agent says
      in the panel, of a thread it raises and of its answer in a thread with
      its own clock (`Date.now()` in `conversation.svelte.ts` and
      `threads.svelte.ts`; checked); `ChatPush`, `PointPush` and `ReplyPush`
      carry no `at`, though the server has one from its `Clock`. Small.
- [ ] `refactor(review)`: how many threads followed their lines after a
      retake, and how many lost them, is counted on the page
      (`review/following.ts`, by `sameSpot`); the server holds both anchors
      and answers only the new ones (`POST /api/anchors/follow`). A mark per
      anchor in `FollowResponse`; `sameSpot` leaves `AnchorView`. Medium.
- [ ] `refactor(story)`: how the wait for a story stands is put together on
      the page from the server's facts (`review/story-wait.ts`,
      `review-story.svelte.ts` `isCurrent`, `storyViewOpens` in
      `review.svelte.ts`). The server says it in `StoryAsking` and again
      when the agent comes or goes. Medium; with the story's chapter 7.
- [ ] The owner's call: which questions in a thread wait for an answer, which
      question an answer answers, and which were taken back live only in the
      page (`review/thread-reading.svelte.ts`); another tab offers to ask
      again. A change of the domain's model. Large.
- [ ] The owner's call, the audit's advice to keep: where a thread hangs as
      it is drawn (`anchors/placement.ts`, `reading-view.ts`,
      `story-reading.ts`); on the server, a new comment would hang only once
      the server answered.
- [ ] The owner's call, low value: which side of a narrowed diff takes
      comments (`anchors/numbering.ts`), though `ShownBase.narrowed` and each
      file's `commentable` are the server's.

## Testing

- [ ] 30 tests and helpers under `frontend/tests/` guard a value with
      `if (!x) throw new Error(…)` (`comment-box.test.ts` `editOf`,
      `finish-review.test.ts`, …), a branch `tests.md` refuses; reached
      directly, as `const [field] = review.threads.writing.fields` does, a
      missing value fails the test all the same.
- [ ] The schema's fuzzing (`-m schema`, `tests/integration/test_api_schema.py`)
      failed once in 28 runs on 2026-10-24, after its health check on
      filtering was let off, its cause not kept: the failures before it were
      that health check, Schemathesis throwing away the ids it drew ending
      in a newline. Schemathesis draws its requests anew each run; keep the
      failure the next time it comes (`--tb=short -rf`). It failed once for
      `POST /api/anchors/follow` at `3090d46` too, its cause not kept either.
- [ ] `page_reading_the_story` (`tests/integration/test_story.py`) puts a
      `Review` together by hand, not through `host_review`, against
      server.md's one place for it: the pages it stands for read the story
      as each event is told, and the broadcast `host_review` makes queues
      what it tells.
- [ ] A review leaves in its event loop what nothing ends. The answerer's
      lease is a timer of ten minutes (`Answerer.heard`,
      `src/claude_review/services/review/answerer.py`) that outlives the
      review. A server that cannot listen leaves uvicorn's lifespan task
      pending: `test_a_server_that_cannot_listen_ends_the_review_and_says_it_never_came_up`
      (`tests/integration/test_review_server.py`) ends with it. One process
      serves one review, and such a test has a loop of its own that takes
      both away. The browser tests share one loop: 37 of the 101 left a
      lease in it when counted, which `nothing_left_running`
      (`tests/e2e/conftest.py`) cannot see, for it sees tasks. A lease left
      there fires only if browser tests are still running ten minutes on.
- [ ] A look serves one change (`scripts/look.py`), so a diff of no file
      cannot be looked at with it, and the review's command line serves no
      such diff either: the page reaches one only when a change is undone
      under a review being served and the diff is taken again. The help
      over one was looked at by hand, so.
- [ ] Drop `tmp_path` from unit tests — services should accept data in memory
      so unit tests don't touch the filesystem
- [ ] The Python tests hold 138 branches in 28 files — an `if`, a
      conditional expression, an `or`, a filter in a comprehension — where
      the owner's rule for tests is that a test and its helpers hold none:
      one case to a property, inputs made by construction. The two files
      that hold the most are `tests/unit/test_unified_diff.py` (28) and
      `tests/helpers.py` (25). The page's tests hold branches too, and are
      not counted here.
- [ ] A page test that asks what `document.activeElement` says, by its
      text, passes with the keyboard on the page itself, which says
      everything; and a spy on an element's `scrollIntoView` is the one
      every element shares. Four such assertions, and the spies of the two
      tests of `]` and `[`, were put right; one spy is left, in
      `frontend/tests/push-handling.test.ts`, and the rest of the page's
      tests were not searched for the first.
- [ ] eslint's rule for a utility that makes a box scroll down reads the
      named values alone: one written in place, `overflow-y-[auto]` or
      `[overflow-y:auto]`, is let through. The page writes neither.
- [ ] `RequestPart.QUERY` and `RequestPart.PATH`
      (`src/claude_review/presentation/schemas/refusal.py`) are named by a
      test alone, `tests/unit/test_refused_fields.py`: the package matches
      them by value.
- [ ] Older tests make a variant of a model with `model_copy(update=…)`,
      its fields named in text: seven in `tests/unit/test_cli_rendering.py`,
      two in `tests/integration/test_session_socket.py`.
- [ ] Five test modules write `STORY_ROUTE` themselves, and
      `tests/integration/test_story.py` the routes a story is asked for and
      stopped at, where `tests/helpers.py` names all three; and the change
      a story is told of, with the steps that tell it, is written in two
      (`tests/integration/test_story.py`, `test_agent_commands.py`).
- We need to add the acknowledged status - when the agent received the event and sent back the event that acknowledged. This can be done via mods
- We need to add a way for the agent to reply to the whole thread and let the server to post the proper ordering
- We need to add a way to retract the message if needed or to modify it
- We need to add a rule that all messages from the agent should be concise and well markdown formatted
- For some reason all agents see --no-open, it should not be the default
- CHanging the base must not mean restarting
- keeping the loop running is the boilerplate - from one of the agents
- send status update to the thread
- mention in the skill that git review is the default, some agent tried to open the transcript
- it would be good to try to open in the browser of choice (somebody might want to open in cursor)
- don't make the agent restart the window if the window was closed manually (maybe detect the close event? or do the modal if really close?)
- the thread of the code that was already resolved should be present somewhere. it would be good to see the overall threads (like summary)
- QOL: keep the scroll position when switching between the story and the files, so going back lands where the reader was
- switch the app's language
- native share of the story

## Known limits

- A part of a story is read through once scrolling carries its end into
  view or out above the top, and no time is counted: a jump across a whole
  chapter (`n`, `p`, a file the agent shows, a part picked in the
  contents) ticks it.
- What the reader has read of a story is forgotten when the page hears the
  story was told again. A story told again in a gap the review could not
  hand over is read as the page catches up, and its ticks stay: they stand
  for the parts of the new story known by the same names.

- A file or thread the page takes the reader to is scrolled to at once,
  and once more three frames later, when the files beside it stand at their
  real size: counted, since nothing says when all of them are built, and
  seen in Chromium only. A section holds the room its rows, hunk headers
  and bars take, not a thread's card (about 155 pixels), a comment being
  written, or lines and headers that wrap; Chromium's scroll anchoring makes
  up for what grows above only where the file lands at or above the pixel,
  so the second scroll does. If that scroll moves the area up, a file above
  can come into view and grow after it, and nothing follows it.
- A single generated file of ~12,000 lines takes about 2.6s to become
  readable, because a file is built as one unit. Splitting a hunk into
  separately contained blocks was measured and made it worse. Worth
  revisiting only if such files turn up in real reviews.

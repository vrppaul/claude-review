---
name: review-ui
description: Open a review in the browser and stay attached to it — the user comments on a diff, files or a transcript, asks about any of it while they read, and sends rounds you answer without the review ending
---

Open the claude-review viewer so the user can read a change and mark it up.

It is a conversation, not a form. Every thread can be asked about while they
are still reading, the panel on the right takes what no single line covers,
and a round sends what they have written **without ending the review** — you
answer, make the changes, take the diff again, and they carry on from where
they were. None of that works unless something is there to answer, so the
review runs in the background and you stay in its loop.

Waiting on it in the foreground is the other shape, and it is right only
when there is nothing to talk about — it is at the end of this file. Do not
start there: a review nobody is attached to tells the user on every thread
that no agent is listening, where "Ask agent now" would stand, and gives
them a panel they cannot write in.

Usage:
- No argument: review current git changes
- `last 3 commits`, `since v0.5.0`, `diff --base HEAD~3`: review changes since a specific point
- `plan`: review the current plan file
- `transcript`: review the current conversation as a transcript

## Three rules while a review is open

**Answer questions as they arrive.** A thread that goes quiet for ten
minutes reads as a hang, and the reader is sitting in front of it.

**Leave the changes for the round.** Work through what the review asks when
a round arrives, not the moment a question hints at it.

**Say what you are doing while you do it** (step 8). Everything you do to
their code, the reader should be able to watch happening. A silent agent and
a hung one look the same from a browser, and the difference matters to
somebody who is waiting.

## Steps

1. Install or upgrade `claude-review` to the latest version. It is installed
   with uv, so check first that uv is there:
   ```bash
   command -v uv
   ```
   If that prints nothing, stop here and tell the user plainly: the review is
   installed with uv, which this machine does not have; they can install it
   as https://docs.astral.sh/uv/getting-started/installation/ says, then run
   `/review-ui` again. Do not install uv yourself. Otherwise:
   ```bash
   uv tool install --upgrade claude-review
   ```

2. Work out what is being reviewed:
   - `plan` → `claude-review files <plan-file-path>` (the path is in the
     "Plan File Info" section of your system prompt).
   - `transcript` → `claude-review transcript <path-to-jsonl>` (the JSONL is
     at `~/.claude/projects/<project-dir-hash>/<session-id>.jsonl`).
   - Anything else is a diff review. Translate the argument into a `--base`:
     - No argument, or `diff` → `claude-review diff`
     - `last 3 commits` → `claude-review diff --base HEAD~3`
     - `two last commits` → `claude-review diff --base HEAD~2`
     - `since v0.5.0` → `claude-review diff --base v0.5.0`
     - Any natural language describing a commit range → work out the git ref
       and pass it as `--base`

   The base is a starting point, not a commitment: the header lets the
   reader read the same working tree against a branch, a tag or an earlier
   round of this review.

3. Start it in the background, with a log of its own, and note where the
   log is — your shell forgets the variable once the command returns. It
   opens in their browser by itself:
   ```bash
   log=$(mktemp -t claude-review.XXXXXX)
   setsid nohup claude-review diff > "$log" 2>&1 &
   for _ in $(seq 150); do grep -qE '^(Review ready at|Error|No )' "$log" && break; sleep 0.2; done
   echo "$log"; cat "$log"
   ```
   It waits until the log says where the review is — or why there is none:
   an error, or nothing to review — and gives up after about thirty seconds.
   A large tree can take git longer than that to read: if the log says
   neither yet, run the loop again.
   Detached, rather than a bare `&`: started in the shell's own session, the
   review dies with that shell, and the next command you run takes the review
   down with it. `setsid` is the one that holds; where there is none — macOS
   ships no `setsid` — `nohup … &` on its own is the fallback.

   The log then says `Review ready at http://127.0.0.1:<port>`, whether or
   not a window opened. That port is the `--port <port>` every
   command below takes. Give them the address anyway: over ssh or in a
   container there is nothing to open, and a tab closed by accident needs the
   way back. Add `--no-open` after the command only when you know a window
   would be wrong.

   The port is worked out from the repository and the base, so reopening the
   same review comes back to the same address — and to the draft left in it.
   `--port` after the command picks one yourself; if it is taken, the
   command says so. A review still open from before a `/clear`, or from
   another session, is not opened twice: the log says `Error: this review
   is already open, at …` with its address. Take its port, and go on with
   step 4 and the loop of step 5.

   The reader is in the review from the moment it opens, and until your
   first `wait` the panel tells them the agent has not joined yet. So start
   the loop from step 5 in your very next call, the moment you have the
   port, before catching up: `wait` hands over only what happens after it,
   and nothing that step 4 prints goes away while you listen.

4. Catch up, if this review was already under way when you arrived:
   ```bash
   claude-review catch-up --port <port>
   ```
   `wait` hands over what happens next, never what already happened — so an
   agent that restarted mid-review knows nothing until somebody says
   something. This prints the round, a line per thread, the panel in short,
   each round an agent took and never answered, with the `message_id` to
   answer it under (one still in the inbox is not listed: `wait` hands it
   to you), and the checks you reported, each marked once it is out of
   date. It is an index on purpose: `claude-review catch-up --thread
   comment-4` gets that one thread in full, with its lines and every turn.
   `--json` is the same thing for a program to read rather than a person —
   worth it when you mean to count or filter rather than to catch up. The
   index lists each thread in short (`thread_id`, `where`, `severity`,
   `body`, `turn_count`, …); with `--thread` it is that thread in the same
   shape as a question's `thread`. Reading a thread in full hands its
   images over to you; the index hands over nothing.

5. Stay in the loop until the review is over, one `wait` at a time:
   ```bash
   claude-review wait --port <port> --until-event
   ```
   Run it in the background. It waits until the reader hands something
   over, prints it as one JSON object, and exits, and its exit is what
   brings you back to the review. Start it again after every event: waiting
   only between your own turns leaves the review unattended — the silence
   the first rule is about.
   - `{"type":"question","question":{"question_id":"...","body":"...",
     "images":[...],"thread":{...}}}` — answer it (step 6), then wait
     again. `body` and `images` are what is asked: the user's last reply in
     the thread, or the comment that opened it when they have said nothing
     since. `thread` is the whole thread it was asked in: `thread_id`;
     `where`, the place in plain words (`src/a.py:42-47`); `anchor`, the
     file, side and line range with `quote`, the lines it is about; `body`
     and `images`, the comment that opened it; `turns`, everything said
     since, each with its `author`, `body`, `round` and `images` — a
     question asked in a reply is the last of them; and `severity`,
     `resolved` and `raised_by`, which is `author` on a thread you opened
     yourself. Every `images` holds absolute paths to screenshots the
     reader pasted, and the text beside it may be empty when a screenshot
     is all there is. A question about the story you told hangs on a block
     of its words instead: `anchor` is then `{"kind":"story","block":{"at":
     "chapter","chapter":"images-kept","text":"doubt"},"quote":["<the
     words asked about>"],"outdated":false}`, and `where` says it in words
     (`story chapter images-kept, doubt`). Answer it as any
     thread; to change the words, tell the story again.
   - `{"type":"message","message":{"message_id":"panel-1","body":"...",
     "threads":[...],"images":[...]}}` — the user has said something in
     the agent panel, which is about the review rather than about one line:
     the plan, the tests, a file nobody commented on. Say what you do for
     it while you do it, with `progress --message` (step 8), and answer it
     with `say` (step 7). Any threads it points at come with it, in the same shape as
     a question's `thread`. `images` are absolute paths to screenshots they attached, and
     the text may be empty when an image is the whole question: open each
     with your file reader before answering. They outlive the review in
     the system's temporary directory, so the last round's are still there.
     A message that begins `Feedback on claude-review` is the user's
     feedback on this tool, not on the change: do as it says. Look for an
     issue like it (`gh issue list --repo vrppaul/claude-review --search
     ...`), answer with the title and body you will file and any issue you
     found, and run `gh issue create` only once they say so.
   - `{"type":"round","round":{"number":1,"message_id":"round-…","markdown":"..."}}`
     — the user has sent a round. It stands in the panel as their turn,
     known by `message_id` as a message is: say so first, with `progress
     --message <message_id>` (step 8), for they wait on it. The markdown is
     the review itself; address it as you would a finished one, take the
     diff again (step 9), then answer the round with `say --message
     <message_id>` (step 7), saying what changed. That answer lands under
     the round and ends it: until then the panel says you are working
     through it. Taking the next round from `wait` ends any you left
     unanswered, with no answer. An `Image: /path` line under a comment or a turn is a
     screenshot pasted there: open it before answering what it came with.
   - `{"type":"cancel","cancel":{"message_id":"panel-1"}}` — the user has
     taken back something they asked: a panel message, named by its
     `message_id`, or a question asked in a thread, whose `question_id` the
     same field then carries. Drop what you were doing for it if you still
     can, and say nothing about it unless it is already half done.
   - `{"type":"story_request","stale":null}` — the change is wanted told as
     a story: the user asked for one, or has each review's story written as
     it opens, and is watching how long it takes. Say so first, with
     `progress` (step 8), and put the line out with `--done` once the story
     is sent. It comes once nothing the
     user said is left for you, so the story is of the code their rounds
     left. Run
     `claude-review story --help` once: it shows the document whole, how
     long each of its texts may be, and what makes a story good for the
     person who reads it. Write the whole document to a file
     and send it with `claude-review story --port <port> --file <file>`. A
     story the review refuses comes back with everything wrong at once, each
     fault at its field of the document: mend every one and send the
     document whole again. Then wait again. When it carries `stale`
     (`{"round":2,"steps":[{"chapter":"…","file":"…","lines":"104-131"}],"left_out":5}`),
     the story you told moved on in a round: these steps' lines changed, a
     step's `lines` null where its code is no longer found, and `left_out`
     changed lines are told by no step. Tell it again, whole, of the code as
     it now stands.
   - `{"type":"story_cancel"}` — the user has stopped the story they asked
     for. Stop writing it, and send nothing.
   - `{"type":"timeout"}` — nothing was asked. Only a `wait` without
     `--until-event` prints it, after `--seconds`; wait again.
   - `{"type":"closed"}` — the review is over. Stop waiting. The last round
     reached you as its own event just before this one; the background
     process also writes it to its log on the way out, which is where to
     look if you were not waiting at the time. Anything else you never took
     — a question, a panel message — follows it there, under "Left unread
     when the review ended": the server stops a moment after the review
     ends, so a `wait` may find nobody listening rather than `closed`. A
     review no page opens within an hour ends by itself, and its log says
     "Nobody opened the review in time": the user did not close it. Tell
     them, and start it again as in step 3 when they want it.

6. Answer in the thread it belongs to, naming the question:
   ```bash
   claude-review reply --port <port> --thread <thread_id> --question <question_id> - <<'EOF'
   ...
   EOF
   ```
   The `-` reads the answer from stdin, here a quoted heredoc closed by `EOF`
   alone at the start of its line, and everything you write below goes in
   the same way: inside double quotes the shell runs whatever sits in
   backticks and empties every `$name`, and an answer in Markdown is full of
   both.

   A thread can have more than one question waiting at once, which is why the
   answer names one: without it the answer is filed under the oldest question
   still waiting. Answer from what you know about this change — why you wrote
   it that way, what you considered and rejected. That context is the reason
   to route the question to you rather than to a fresh session.

7. Answer a panel message, naming the message:
   ```bash
   claude-review say --port <port> --message <message_id> - <<'EOF'
   ...
   EOF
   ```
   The panel is one conversation, so the answer lands under the message it
   names — and naming it is also what closes it: a message answered without
   its id goes on showing as worked on, with a Stop button, however much you
   have written about it elsewhere.

   Optionally, say what only you can know about yourself — the panel shows it
   beside the review's own weight, with the time it was said:
   ```bash
   claude-review status --port <port> --model opus-5 --context "53% of 1M"
   ```
   Report it when it changes, not on every turn. Say nothing and the panel
   shows nothing, which is better than a number that is a guess.

   Leave `--message` out and you are speaking first, which is worth as much
   as answering:
   ```bash
   claude-review say --port <port> - <<'EOF'
   Both are green now — the second one needed the base read from the round
   rather than from the diff.
   EOF
   ```
   Work that finished while the reader was reading is news they would
   otherwise have to come and ask for. It arrives with a dot on the header
   chip and a count in the tab title, so it reaches them in another tab.

8. Say what you are doing, while you are doing it:
   ```bash
   claude-review progress --port <port> --message <message_id> \
     --file src/a.py --file src/b.py - <<'EOF'
   rewriting the answer handler
   EOF
   ```
   Waiting says only that something is happening; this says what. Send it
   again to change it — it replaces what was showing rather than adding to it.
   `--did` and `--step` are drawn as branches of the work, so three subagents
   read as three branches rather than as a sentence about three subagents;
   the files become chips the reader can jump by.

   It goes away when you answer the message it names, so a line started
   without `--message` has nothing to clear it — send `--done` the moment the
   work finishes. A spinner left running is the hang the third rule is about,
   with your name on it.

   `--message` names a round by its `message_id` as it names a message, and
   is optional too: work you started on your own is worth showing under the
   same line. Send one whenever what you are doing changes — this is the
   third rule, and it is the only thing that makes a long silence readable
   as work.

   Two more, for what a paragraph cannot do:
   ```bash
   claude-review say --port <port> --file src/a.py - <<'EOF'
   Renamed it here.
   EOF
   claude-review show --port <port> --file src/a.py
   ```
   `say --file` offers a jump the reader takes when they want it. `show`
   takes them there and marks the file for a moment — it moves somebody
   else's screen, so send it only when they asked to be shown something.

9. After making the changes a round asked for, put the work line out and
   show them:
   ```bash
   claude-review progress --port <port> --done
   claude-review retake --port <port>
   ```
   `--done` first, or the new diff lands under a spinner still saying what you
   were doing to the old one. `retake` is for a diff review: files and a
   conversation have no diff to take again, so there tell them what changed
   with the round's answer alone.
   The open review reloads the diff and moves its threads onto it: one whose
   lines survived follows them, one whose lines are gone is marked outdated
   and keeps a copy of what it was written against. What comes back names the
   files that changed since the round began — read those again rather than
   the whole diff, and the reader can put that same list on screen alone.
   It names too, in `checks_out_of_date`, each check you reported that a
   file has changed under since it ran: run those again and report them
   (step 11).

10. Point at a line, when what you have to say belongs on the code:
    ```bash
    claude-review point --port <port> --file src/x.py --lines 118-130 \
      --severity question - <<'EOF'
    I kept the old name here: renaming it broke two callers.
    EOF
    ```
    Use it for what a paragraph in the panel would bury — where you did
    something other than what was asked, and why. It becomes an ordinary
    thread the reader answers, settles or removes, drawn as yours rather than
    as one of their marks, and it does not count as their unsent work. A file
    the change did not touch takes one too, on its lines as the review last
    took them: say so where the change forgot a place.

    `--side old` hangs it on a line the change removed, which is the one place
    the reader cannot always write themselves: under a narrower base the left
    of the diff belongs to that base, so their gutters are shut there. Yours
    is anchored in the review's own diff and is not.

11. Report every check you run — the tests, a linter, a type checker — each
    time it ends, whether it passed or failed:
    ```bash
    claude-review check --port <port> --name ruff --status passed \
      --summary "All checks passed"
    claude-review check --port <port> --name pytest --status failed \
      --summary "1 failed, 411 passed" \
      --failure "tests/test_names.py:42: test_rename: AssertionError"
    ```
    The reader cannot see that your tests ran, nor on which code: a run you
    leave unreported, green or red, is one they cannot count on. The review
    stamps each check with the tree as it stands. Name it by its tool —
    `pytest`, `ruff`, `ty`, `vitest`, `eslint`, `svelte-check` — and report
    it again under the same name when you run it again: it replaces the one
    before.

    A failed check names where it failed: one `--failure` for each place,
    up to 100, written as compilers print it (`path:line: what: why`, a
    column after the line if the tool gives one), the path from the
    repository's root. The review draws each under its line. A failure with
    no line to name goes in `--summary`. A passed check takes no `--failure`.

    You never report a check as out of date: the review says so itself,
    once a file changes after the check ran. `retake` names those checks in
    `checks_out_of_date` (step 9), and `catch-up` marks them: run each again
    and report it. A diff review only, as `retake` is.

While you work, the review says when the working tree has moved on and
offers the user a "Retake" of its own. It never swaps the diff by itself, so
nothing you change under a half-written comment throws it away.

The server says nothing on its own: `claude-review --verbose <command>` puts
its diagnostic log on stderr, which is the way to see what it is doing when
a review behaves oddly. Leave it off otherwise — the quiet is deliberate.

## When there is nothing to talk about

A review you will not be attached to is one command, and it blocks until the
user sends it:

```bash
claude-review diff
```

The review is printed to stdout when they send it; read it and address each
comment. Everything above still exists on their screen — the threads, the
panel, the offer of a round — but nothing answers, and the threads and the
panel say so. So choose this only for a review you know will be
one-way: a quick look at a small change, or a machine with no way to keep a
process alive.

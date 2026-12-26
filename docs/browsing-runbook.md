# Runbook: a browsing test batch in the Codespace

This is the loop for studying Bestie's browsing: run a few items, look at the report, push the run logs for review.

## 1. Set the Z.ai key (once)

FreeInference stays the default provider. Until its approval comes through, use the Z.ai backup.

1. In the repo on GitHub, go to **Settings** → **Secrets and variables** → **Codespaces** → **New repository secret**.
2. Add `ZAI_API_KEY` with your Z.ai key.
3. Add `SHOPPER_PROVIDER` with the value `zai`.

Z.ai bills per token, so check that your account has a balance. At Z.ai's list price for glm-5.3-flash ($0.15 per million input tokens, $0.50 per million output tokens), a browsing run of 8 steps should cost about one or two cents. Each run's real cost is in its summary line.

## 2. Start the Codespace

Create a new Codespace on `main`: **Code** → **Codespaces** → **Create codespace on main**. Setup installs the requirements and Chromium.

If you reuse an older Codespace, run its setup script once, and restart the Codespace if you added the secrets while it was open:

```bash
git pull
bash .devcontainer/post-create.sh
```

The script installs the requirements and Chromium. It first removes the base image's Yarn package source, whose signing key no longer verifies and otherwise stops the Chromium install with `NO_PUBKEY 62D54FD4003F6525`.

Check the setup. Every test should pass, including the ones that drive Chromium:

```bash
pytest -q
```

## 3. Run a batch

```bash
python shop.py
```

It should print `shop> Using Z.ai with glm-5.3-flash.` Type three to five public products, one per message. A mix works best: a plain product name, a vaguer one, and one public product page URL.

While the agents work you'll see progress lines like `mom> … pondering`, `bestie> … browsing for acme x1` and `bestie> … step 3/8: opening example.com`.

After Bestie answers, the chat prints a line like this:

```text
shop> browse run 20261227T180102Z-research-this-shopping-item-a1b2c3: 5 steps, 4 tool calls, 31,200 in / 2,100 out tokens, $0.0057, 48s, answered. Saved runs/2026-12-27/....json
```

The last word is why the run stopped:

- `answered`: Bestie's links come from the pages it read ("Pages I read").
- `step_cap`: it used all 8 model calls, and Bestie fell back to the fixed search ("Top 3 web results").
- `quota`: Z.ai refused the call (HTTP 429), and the chat shows a notice.
- `error`: something else broke. The run file says what, and Bestie fell back to the fixed search.

Only use public products. The run logs are pushed to this public repo, and they hold the pages the browser read.

## 3b. Run the fixed-page bench (no chat)

The bench tests the browsing agent on its own, away from Mom and Bestie. Each of its nine tasks starts from a public page (Kaggle competition pages and one scikit-learn docs page) and asks one question with a known answer. Five start on a competition's overview page and can only be answered from its Data tab, so they test clicking through tabs. The last two must return a fixed-field competition brief with every field filled:

```bash
python -m shopper.browse.bench --list   # see the tasks
python -m shopper.browse.bench          # run all nine
python -m shopper.browse.bench --task kaggle-titanic-metric
```

It prints progress lines, then one line per task, `PASS` or `FAIL` with the reasons, and the totals. A task passes when the run ends with an answer, the answer has the expected words, and it cites a page the browser actually opened on the task's site, all within the step cap. For the multi-tab tasks, the browser must also have reached the Data tab. Bench runs write the same run logs, with the grade inside, so the report and the push below work the same way.

To read any competition into a brief, outside the bench:

```bash
python -m shopper.browse.kaggle https://www.kaggle.com/competitions/titanic
```

## 3c. Does browsing help Bestie? (browsing on vs off)

```bash
python -m shopper.compare --list   # 3 products, each as its spec page and as a name
python -m shopper.compare          # Bestie runs each item twice: browsing on, then the fixed search only
```

Each run is graded on facts from the product's own spec page (Raspberry Pi 5, Steam Deck OLED, Mac Studio): how many reached what Bestie wrote from, and how many made it into the reply. The eBay lookup is skipped in both modes. The table prints at the end, and the results are saved to `runs/<date>/compare-<time>.json` beside the browsing run logs, so the push below includes them.

## 4. Look at the report

```bash
python -m shopper.browse.traj runs/$(date -u +%F)
```

You get one row per run (steps, tool calls, tokens, the largest page snapshot, tool errors, sources kept, cost, time), plus any errors underneath. Give it two folders to compare two batches item by item.

## 5. Push the runs for review

```bash
python -m shopper.browse.push_runs
```

This pushes today's run files (by UTC date) to a `runs/<date>` branch, for example `runs/2026-12-27`, and prints the branch name. It checks every file for key-like text first and pushes nothing if one fails. It doesn't touch your current branch or files, so you can keep chatting and push again; later pushes add to the same branch.

Then tell Claude the branch name in the chat.

## Settings

| Setting | Default | What it does |
|---|---|---|
| `SHOPPER_BROWSE` | `1` | `0` turns browsing off |
| `SHOPPER_BROWSE_STEPS` | `8` | Most model calls per run |
| `SHOPPER_RUNS_DIR` | `runs` | Where run logs are written |
| `SHOPPER_REASONING_EFFORT` | | For example `low`, to make GLM think less on each step |

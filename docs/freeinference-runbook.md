# Runbook: linking the Shopper to FreeInference (and the Z.ai backup)

These are the steps only you can do: making accounts and keys, and putting the keys where the Shopper can read them. The code already knows FreeInference's address and model.

## What you'll end up with

- `FREEINFERENCE_API_KEY` set as a Codespaces secret (or in a local `.env`).
- `python shop.py` printing `shop> Using FreeInference with glm-5.3-flash.` and both agents answering.
- Optionally, `ZAI_API_KEY` saved too, so you can switch to Z.ai when FreeInference's daily quota runs out.

## 1. Read FreeInference's terms first

Open https://freeinference.org/terms before you register. The points that matter for the Shopper:

- Prompts and responses may be logged for research, and cleaned-up logs may be published.
- Don't send personal, confidential or signed-in data, secrets or credentials.
- Don't share your key, put it in client-side code, or open extra accounts to get more quota.

The Shopper sends the item you type, text from public product pages, and DuckDuckGo and eBay search results. Keep it to public products.

## 2. Make your FreeInference key

1. Register at https://freeinference.org.
2. Open the dashboard and create an API key. Name it `github-codespace`. It starts with `hyi-`.
3. Copy it once into the place in step 3. Don't paste it into a chat, an issue or a commit.

## 3. Put the key where the Shopper reads it

### In GitHub Codespaces (the README's way)

1. In the repo on GitHub, go to **Settings** → **Secrets and variables** → **Codespaces** → **New repository secret**.
2. Name: `FREEINFERENCE_API_KEY`. Value: your `hyi-` key. Click **Add secret**.
3. If a Codespace is already open, rebuild or restart it so it picks up the new secret. A secret added while a Codespace runs isn't visible in it until then.

### On your own machine

```bash
cp .env.example .env
# edit .env and set FREEINFERENCE_API_KEY=hyi-...
pip install -r requirements-dev.txt
```

`.env` is in `.gitignore`. Check with `git status` that it never shows up as a file to commit.

## 4. Run it and check it works

```bash
pytest -q          # offline tests, no key needed
python shop.py
```

What you should see:

1. `shop> Using FreeInference with glm-5.3-flash.`
2. One agent opens with `what's popping?`.
3. Type a public product, for example `Sony WH-1000XM6`. Bestie replies with a compliment and three web links, and Mom replies.

GLM thinks before every answer, so each message takes longer than a plain chat model. If it feels slow, try `SHOPPER_REASONING_EFFORT=low` in `.env`.

After your first few messages, open the FreeInference dashboard and look at how much quota they used. Each message costs three model calls, plus up to 8 for Bestie's browsing. That tells you how many test runs a day you have, because FreeInference doesn't publish the number.

## 5. If something goes wrong

| What you see | What it means | What to do |
|---|---|---|
| `Setup error: FREEINFERENCE_API_KEY is not set` | The Shopper can't see the key | Check the secret's name, then restart the Codespace, or check `.env` |
| `FreeInference returned HTTP 401` | The key is wrong or was revoked | Make a new key in the dashboard and replace the secret |
| `FreeInference returned HTTP 404` | The model ID was retired | Check https://doc.freeinference.org/models and set `SHOPPER_MODEL` |
| `FreeInference returned HTTP 503` | No provider is available right now | Wait and try again |
| `shop> Notice: FreeInference's daily quota is used up` | Quota spent (HTTP 429) | Wait until 00:00 UTC, or switch to Z.ai (step 6) |

The Shopper never switches providers on its own. The notice is there so you can decide.

## 6. Optional: set up the Z.ai backup

Z.ai serves the same `glm-5.3-flash` model through an OpenAI-compatible API at `https://api.z.ai/api/paas/v4`, so the harness and prompts don't change.

1. Make an account at https://z.ai and create an API key in its API console. Check its pricing page first: unlike FreeInference, Z.ai may charge per token, and you may need to add a balance.
2. Save the key as a Codespaces secret named `ZAI_API_KEY`, or in `.env`.
3. To switch, set `SHOPPER_PROVIDER=zai` (as a secret, or in `.env`) and restart `python shop.py`. It should print `shop> Using Z.ai with glm-5.3-flash.`
4. To go back, set `SHOPPER_PROVIDER=freeinference` or remove it.

This uses Z.ai's general API address. If your key comes from Z.ai's GLM Coding Plan, that plan uses a different address; set it in `SHOPPER_BASE_URL`.

## Settings reference

| Setting | Default | Notes |
|---|---|---|
| `SHOPPER_PROVIDER` | `freeinference` | `freeinference` or `zai` |
| `FREEINFERENCE_API_KEY` | | Starts with `hyi-` |
| `ZAI_API_KEY` | | Only for the backup |
| `SHOPPER_MODEL` | `glm-5.3-flash` | Shared model for every agent |
| `SHOPPER_MODEL_MOM`, `SHOPPER_MODEL_BESTIE` | | Per-agent overrides |
| `SHOPPER_REASONING_EFFORT` | | e.g. `low`; only sent when set |
| `SHOPPER_BASE_URL` | | Overrides the provider's address |
| `SHOPPER_BROWSE`, `SHOPPER_BROWSE_STEPS`, `SHOPPER_RUNS_DIR` | `1`, `8`, `runs` | Browsing; see [browsing-runbook.md](browsing-runbook.md) |

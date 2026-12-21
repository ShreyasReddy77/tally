# Setup: the steps only you can do

Accounts, keys and the GitHub repo are yours to create. All free; none asks for a card. If a page asks for a
card or offers a paid plan, stop and tell Claude. Keys go in `C:\Tally\.env`:

```powershell
cd C:\Tally
Copy-Item .env.example .env
notepad .env
```

Never paste a key into a chat, a commit or a screenshot.

## 1. Matt Pocock skills

In Claude Code, inside `C:\Tally`, run `/setup-matt-pocock-skills`. It adds the "Agent skills" section to
`CLAUDE.md` and the `docs/agents/` files.

## 2. Google AI Studio: a NEW project with no billing

Never reuse Insider's key (paid tier) or Gatekeeper's project.

1. Go to https://aistudio.google.com and sign in.
2. Create a new project named `tally`. Do not link a billing account.
3. **Get API key** for that project; paste it after `GEMINI_API_KEY=`.
4. Open the project's **Rate limit** page and screenshot the free limits for Gemini 3.8 Flash and 3.5
   Flash-Lite (the pilot records them in `MODELS.md`).

## 3. Munito (DeepSeek V4.1 Flash, free tier)

1. Go to https://munito.ai, sign up and verify a phone number (activates the free tier). Do not buy credits.
2. Create an API key (starts `munitoai_`); paste it after `MUNITO_API_KEY=`.

## 4. GitHub repo

```powershell
cd C:\Tally
gh repo create tally --public --source . --push
```

Then add the two keys as repository secrets, for the eval workflow (D67):

```powershell
gh secret set GEMINI_API_KEY
gh secret set MUNITO_API_KEY
```

Neon, Vercel and Langfuse are set up by the tickets that need them.

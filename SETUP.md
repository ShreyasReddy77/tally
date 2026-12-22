# Setup: the steps only you can do

Accounts, keys and the GitHub repo are yours to create. All free except the
prepaid model credit in step 2. If a page asks for a card, stop and tell Claude. Keys go in `C:\Tally\.env`:

```powershell
cd C:\Tally
Copy-Item .env.example .env
notepad .env
```

Never paste a key into a chat, a commit or a screenshot.

## 1. Matt Pocock skills

In Claude Code, inside `C:\Tally`, run `/setup-matt-pocock-skills`. It adds the "Agent skills" section to
`CLAUDE.md` and the `docs/agents/` files.

## 2. aicredits.in (all three models, prepaid)

1. Go to https://aicredits.in, sign up and top up by UPI (minimum Rs 50, 18% GST comes out of it, no refunds).
   Don't save a card or turn on any automatic top-up.
2. Create an API key named `tally`; paste it after `AICREDITS_API_KEY=`.

## 3. GitHub repo

```powershell
cd C:\Tally
gh repo create tally --public --source . --push
```

Then add the key as a repository secret, for the eval workflow (D67):

```powershell
gh secret set AICREDITS_API_KEY
```

## 4. Langfuse (a trace of each model call)

1. Create a project at https://cloud.langfuse.com on the free Hobby plan, then an API key pair in its settings.
2. Fill in the three `LANGFUSE_` lines in `.env`, then add them as repository secrets:

```powershell
gh secret set LANGFUSE_PUBLIC_KEY
gh secret set LANGFUSE_SECRET_KEY
gh secret set LANGFUSE_BASE_URL
```

Neon and Vercel are set up by the tickets that need them.

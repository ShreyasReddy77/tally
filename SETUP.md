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
3. Create a second key named `tally-live` with a budget of Rs 100. It pays for the uploads on the live site and goes only into
   Vercel (step 5), not into `.env`.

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

## 5. Neon and Vercel (the live site, #5)

Neon keeps the sample receipts, both results, and the visitors' uploads and reviews. Vercel runs the site. Do this after the sample receipt page is on `main`. Both are free;
if either one asks for a card, stop and tell Claude.

**Neon, the database**

1. Go to https://neon.com and sign up with GitHub.
2. Create a project named `tally`. Region: **AWS Asia Pacific (Singapore)**. It cannot be changed later.
3. Press **Connect** and turn **Connection pooling** on. The address shown now has `-pooler` in it.
4. Copy the whole address, starting at `postgresql://`, into `.env` after `DATABASE_URL=`. It holds the password, so treat it like a key.
5. Tell Claude it is there. Claude fills the database and tells you when to go on.

**Vercel, the site**

1. Go to https://vercel.com and sign up with GitHub on the free **Hobby** plan.
2. Press **Add New**, then **Project**. When GitHub asks which repositories Vercel may see, choose only `tally`, then import it.
3. Framework: choose **Services**. The rest is read from `vercel.json`, so change nothing else.
4. Add two environment variables, each marked as a **Secret**, for **Production** only. Changed one later? It counts only
   after **Redeploy**.
   - `DATABASE_URL`: the same Neon address **without the quote marks it has in `.env`**.
   - `AICREDITS_API_KEY`: the `tally-live` key from step 2. Without it the samples work, but every upload fails.
5. Press **Deploy** and wait for it to finish.
6. Send Claude the site's address (it ends in `.vercel.app`). Never send the database address.

## 6. If a new version breaks the live site

**The lasting way**, practised on 25 Dec 2026: undo the commit and push. The live site was back 33 seconds after the push.

```powershell
git revert --no-edit HEAD
git push
```

**The instant way**, in Vercel, not practised: open the project `tally`, press **Instant Rollback** on the production tile, then **Confirm Rollback**. The free plan goes back one version only.
After it, new pushes **do not go live** until you press **Manage** on the same tile, choose the newer version and
press **Confirm**.

Neither changes the database: a new version only ever adds tables, so the version before still works with it.

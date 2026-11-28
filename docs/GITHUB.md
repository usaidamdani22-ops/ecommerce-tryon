# Put the project on GitHub (for your sir)

```bash
cd ecommerce-tryon
git init
git add .
git status            # check: no .env, no .venv, no outputs/ folder in the list
git commit -m "MyStore: store + voice assistant Sam + AI virtual try-on"
git branch -M main
git remote add origin https://github.com/<your-username>/ecommerce-tryon.git
git push -u origin main
```
Create the empty repository first on github.com (New repository, no README). Then send your sir the repository link.

Before sharing, confirm these are **not** in the repo: `.env`, `virtual-try-on/.venv`, `virtual-try-on/outputs` (customer photos), `data_cache`, videos (`.mp4`). The `.gitignore` already excludes them.
Add the demo video links to the table in `README.md` (YouTube unlisted or Google Drive).

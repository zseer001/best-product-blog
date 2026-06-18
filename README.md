# Best Product Blog

An English Hugo SEO blog using the PaperMod theme. The project is ready for GitHub, GitHub Pages, Netlify, taxonomy pages, RSS, sitemap, robots.txt, Open Graph, Twitter Cards, Article Schema, Breadcrumb Schema, and automated article generation.

Chinese user guide: [USER_GUIDE.zh-CN.md](USER_GUIDE.zh-CN.md)

## Visual Dashboard

Double-click `OPEN_DASHBOARD.vbs` to open the local dashboard.

Dashboard address:

```text
http://127.0.0.1:8787
```

Use it to edit keywords, save the OpenAI key, generate articles, preview the site, build, and publish.

The dashboard supports OpenAI-compatible relay services through configurable:

- API Base URL
- Responses API or Chat Completions
- Bearer, `x-api-key`, or `api-key` authentication

## Easiest Workflow

```powershell
.\blog.cmd keywords
.\blog.cmd update
.\blog.cmd start
.\blog.cmd publish
```

Use `.\blog.cmd help` to see all simple commands.

## Local Environment

Required tools:

- Hugo Extended
- Git
- VS Code
- Python 3.12+
- GitHub account
- Netlify account

Verify locally:

```powershell
git --version
hugo version
python --version
code --version
```

If `hugo` is not found immediately after installation on Windows, restart PowerShell so the updated PATH is loaded.

## Project Structure

```text
blog-project
├── .github
│   └── workflows
│       ├── daily-articles.yml
│       └── hugo-pages.yml
├── archetypes
│   └── default.md
├── content
│   ├── _index.md
│   ├── about.md
│   ├── contact.md
│   ├── best-picks
│   ├── buying-guides
│   ├── posts
│   └── product-reviews
├── layouts
│   └── partials
│       └── templates
│           └── schema_json.html
├── scripts
│   ├── generate_articles.py
│   └── keyword_fetcher.py
├── static
│   └── favicon.svg
├── themes
│   └── PaperMod
├── .env.example
├── .gitignore
├── .gitmodules
├── hugo.toml
├── keywords.csv
├── netlify.toml
└── README.md
```

## Run Locally

```powershell
cd C:\Users\小懒儿\Desktop\blog-project
hugo server
```

Open:

```text
http://localhost:1313
```

## Content Sections

- Home: `/`
- Blog: `/posts/`
- Buying Guides: `/buying-guides/`
- Product Reviews: `/product-reviews/`
- Best Picks: `/best-picks/`
- About: `/about/`
- Contact: `/contact/`
- Categories: `/categories/`
- Tags: `/tags/`

Post URLs use:

```text
/posts/post-name/
```

## SEO Features

Configured in `hugo.toml` and PaperMod:

- `sitemap.xml`
- `robots.txt`
- RSS feed
- Open Graph tags
- Twitter Card tags
- Canonical URLs
- Categories and tags
- Article Schema
- Breadcrumb Schema
- Google Search Console verification placeholder
- Google Analytics placeholder

Replace this value in `hugo.toml` before launch:

```toml
[params.analytics.google]
SiteVerificationTag = "GOOGLE_SEARCH_CONSOLE_VERIFICATION_PLACEHOLDER"
```

For Google Analytics, add your real measurement ID:

```toml
googleAnalytics = "G-XXXXXXXXXX"
```

## Generate Articles From Keywords

The keyword file is `keywords.csv`:

```csv
keyword
best jewelry organizer
best makeup organizer
best shoe rack
best closet organizer
```

Generate local template articles:

```powershell
python scripts/generate_articles.py
```

Generated files are saved to:

```text
content/posts/
```

## Use OpenAI API

Copy `.env.example` to `.env` and set:

```text
OPENAI_API_KEY=your_api_key
OPENAI_MODEL=gpt-5.5
```

PowerShell example:

```powershell
$env:OPENAI_API_KEY="your_api_key"
$env:OPENAI_MODEL="gpt-5.5"
python scripts/generate_articles.py --overwrite
```

When `OPENAI_API_KEY` is present, the script calls the OpenAI Responses API and generates SEO metadata plus a Markdown article.

## GitHub

After creating an empty GitHub repository, connect it:

```powershell
git remote add origin https://github.com/YOUR_USERNAME/best-product-blog.git
git add .
git commit -m "Initial Hugo SEO blog"
git push -u origin main
```

The workflow `.github/workflows/hugo-pages.yml` builds and deploys to GitHub Pages. In GitHub repository settings, set Pages source to GitHub Actions.

## Netlify

`netlify.toml` is ready:

- Build command: `hugo --gc --minify`
- Publish directory: `public`

In Netlify:

1. Import the GitHub repository.
2. Keep the detected build command and publish directory.
3. Deploy.

## Daily Article Automation

`.github/workflows/daily-articles.yml` runs every day at 08:00 Beijing time.

It:

1. Reads `keywords.csv`
2. Generates articles with `scripts/generate_articles.py`
3. Commits new Markdown files
4. Pushes them to the repository

Add `OPENAI_API_KEY` as a GitHub Actions secret before enabling the daily workflow.

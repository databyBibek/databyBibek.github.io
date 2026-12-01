# Local visual review on Intel macOS

Run these commands in Terminal from the repository root. The public interface uses Ruby 3.4 and Bundler 4.1.1. The private sample Studio uses Python 3.12. These instructions assume Homebrew is installed.

```sh
git fetch origin development/consolidated-private-pilot
git switch development/consolidated-private-pilot
git pull --ff-only origin development/consolidated-private-pilot
brew install ruby@3.4 python@3.12
export PATH="$(brew --prefix ruby@3.4)/bin:$PATH"
gem install --user-install bundler -v 4.1.1
export PATH="$(ruby -rrubygems -e 'print Gem.user_dir')/bin:$PATH"
bundle _4.1.1_ config set --local path vendor/bundle
BUNDLE_FROZEN=true bundle _4.1.1_ install
JEKYLL_ENV=production BUNDLE_FROZEN=true bundle _4.1.1_ exec jekyll serve --host 127.0.0.1 --port 4000 --destination /tmp/dbb-public-visual-review
```

Open **http://127.0.0.1:4000/**. Try the Octal Network button, the Knowledge Library search, a dimension page, and About & Portfolio. The public build uses the actual published article records and taxonomy. Sample material is confined to the private demonstration.

In a second Terminal at the repository root, run:

```sh
"$(brew --prefix python@3.12)/bin/python3.12" -m venv /tmp/dbb-visual-venv
/tmp/dbb-visual-venv/bin/python -m pip install --require-hashes -r scripts/requirements-phase-c.txt
PYTHONPATH=scripts /tmp/dbb-visual-venv/bin/python -m editorial_dashboard.visual_demo --port 8767
```

Open **http://127.0.0.1:8767/** and paste the temporary owner secret printed in Terminal. Open **Source Library**, **Review Queue**, **Media Library**, and **Private Content Catalog** to browse the labeled fixtures. In **Draft Articles**, choose **Visual editing** or **Preview**. The temporary workspace is removed when the process exits, and the draft editor continues to save Markdown. Use Control-C in each Terminal to stop its server.

The sample workspace starts from a new temporary SQLite database on every run. The Studio connects to no Google account, model, publishing destination or hosting service. The public Jekyll server excludes scripts and all sample data.

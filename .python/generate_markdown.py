# -*- coding: utf-8 -*-
"""Generate localized Markdown; --check validates sources and artifacts without writing."""
import argparse
import json
import sys
import re
from pathlib import Path


LANGUAGE_CODES = [
    "zh-Hans",
    "zh-Hant-HK",
    "zh-Hant-TW",
    "en",
    "fr",
    "es",
    "ja",
    "ko",
    "ru",
    "ar",
]
LANGUAGE_CODE_DEFAULT = "zh-Hans"
README_COMPAT_ROOT_LANGUAGES = set()

REPO_URL = "https://github.com/SuperMonster003/AutoJs6-Gradle-Platform-Versions"
README_LINK_PREFIX = f"{REPO_URL}/blob/master/.readme"
CHANGELOG_LINK_PREFIX = f"{REPO_URL}/blob/master/.changelog"


def project_root() -> Path:
    return Path(__file__).resolve().parents[1]


ROOT = project_root()
README_DIR = ROOT / ".readme"
CHANGELOG_DIR = ROOT / ".changelog"
GENERATED = {}


def load_json(path: Path):
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def render_template(text: str, values: dict) -> str:
    def repl(match):
        key = match.group(1).strip()
        if key not in values:
            raise KeyError(f"Missing template value: {key}")
        return str(values[key])

    return re.sub(r"\{\{\s*([A-Za-z0-9_$.-]+)\s*\}\}", repl, text)


def render_dynamic(value, values: dict):
    if isinstance(value, dict):
        return {k: render_dynamic(v, values) for k, v in value.items()}
    if isinstance(value, list):
        return [render_dynamic(v, values) for v in value]
    if isinstance(value, str):
        return render_template(value, values)
    return value


def bullet_list(items):
    return "\n".join(f"- {item}" for item in items)


def markdown_link(label, url):
    return f"[{label}]({url})"


def load_languages():
    common = load_json(README_DIR / "common.json")
    languages = {}
    changelogs = {}
    for code in LANGUAGE_CODES:
        raw_lang = load_json(README_DIR / f"lang_{code}.json")
        merged_lang = {**common, **raw_lang}
        languages[code] = render_dynamic(merged_lang, merged_lang)

        raw_changelog = load_json(CHANGELOG_DIR / f"lang_{code}.json")
        changelog_values = {k: v for k, v in raw_changelog.items() if k != "$data"}
        changelog_values = render_dynamic(changelog_values, changelog_values)
        changelog_data = render_dynamic(raw_changelog["$data"], changelog_values)
        changelogs[code] = {
            "values": changelog_values,
            "data": changelog_data,
        }
    return languages, changelogs


def format_changelog_items(changelog, limit=None):
    values = changelog["values"]
    data = changelog["data"]
    chunks = []
    for index, (version_name, item) in enumerate(data.items()):
        if limit is not None and index >= limit:
            break
        lines = [
            f"# {version_name}",
            "",
            f"###### {item['released_date']}",
            "",
        ]
        for category in ["hint", "feature", "fix", "improvement", "dependency"]:
            for text in item.get(category, []):
                label = values[f"changelog_label_{category}"]
                lines.append(f"* `{label}` {text}")
        chunks.append("\n".join(lines).rstrip())
    return "\n\n".join(chunks).rstrip() + "\n"


def build_language_list(target_code, languages, path_prefix):
    lines = []
    for code in LANGUAGE_CODES:
        content = languages[code]
        label = f"{content['$name']} [{code}]"
        if code == target_code:
            lines.append(f"- {label} # {content['text_current_lowercase']}")
        else:
            lines.append(f"- {markdown_link(label, f'{path_prefix}-{code}.md')}")
    return "\n".join(lines)


def build_readme_values(code, languages, changelogs):
    content = dict(languages[code])
    content["placeholder_ul_languages_all_supported"] = build_language_list(
        code, languages, f"{README_LINK_PREFIX}/README"
    )
    content["placeholder_features"] = bullet_list(content["features"])
    content["placeholder_decision_steps"] = bullet_list(content["decision_steps"])
    content["placeholder_latest_release_history"] = format_changelog_items(changelogs[code], limit=3).rstrip()
    content["placeholder_read_more_in_changelog_md"] = markdown_link(
        f"CHANGELOG-{code}.md",
        f"{CHANGELOG_LINK_PREFIX}/CHANGELOG-{code}.md",
    )
    return content


def build_changelog_values(code, languages, changelogs):
    values = dict(languages[code])
    values["placeholder_ul_languages_all_supported"] = build_language_list(
        code, languages, f"{CHANGELOG_LINK_PREFIX}/CHANGELOG"
    )
    values["placeholder_release_history"] = format_changelog_items(changelogs[code]).rstrip()
    return values


def write_text(path: Path, text: str):
    GENERATED[path] = text


def generate_readmes(languages, changelogs):
    template = (README_DIR / "template_readme.md").read_text(encoding="utf-8")
    for code in LANGUAGE_CODES:
        output = render_template(template, build_readme_values(code, languages, changelogs))
        write_text(README_DIR / f"README-{code}.md", output)
        if code == LANGUAGE_CODE_DEFAULT:
            write_text(ROOT / "README.md", output)
        if code in README_COMPAT_ROOT_LANGUAGES:
            write_text(ROOT / f"README-{code}.md", output)


def generate_changelogs(languages, changelogs):
    template = (CHANGELOG_DIR / "template_changelog.md").read_text(encoding="utf-8")
    for code in LANGUAGE_CODES:
        output = render_template(template, build_changelog_values(code, languages, changelogs))
        write_text(CHANGELOG_DIR / f"CHANGELOG-{code}.md", output)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Generate localized documentation or check it without writes")
    parser.add_argument('--check', action='store_true', help='compare sources and generated files without writing')
    args = parser.parse_args(argv)
    from check_translations import main as check_translations
    if check_translations():
        return 1
    if LANGUAGE_CODE_DEFAULT not in LANGUAGE_CODES:
        raise ValueError(f"Default language code {LANGUAGE_CODE_DEFAULT!r} is not in LANGUAGE_CODES")
    GENERATED.clear()
    languages, changelogs = load_languages()
    generate_changelogs(languages, changelogs)
    generate_readmes(languages, changelogs)
    actual = {path for pattern in ('README.md', 'README-*.md', 'CHANGELOG*.md', '.readme/README-*.md', '.changelog/CHANGELOG-*.md') for path in ROOT.glob(pattern)}
    orphans = sorted(actual - set(GENERATED))
    if orphans:
        print('MARKDOWN_ERROR unexpected files: ' + ', '.join(str(path.relative_to(ROOT)) for path in orphans), file=sys.stderr)
        return 1
    if args.check:
        drift = [str(path.relative_to(ROOT)) for path, expected in GENERATED.items()
                 if not path.is_file() or path.read_text(encoding='utf-8') != expected]
        if drift:
            print('MARKDOWN_ERROR stale or missing: ' + ', '.join(drift), file=sys.stderr)
            return 1
    else:
        for path, content in GENERATED.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding='utf-8', newline='\n')
    print(f"MARKDOWN_OK languages={len(LANGUAGE_CODES)} artifacts={len(GENERATED)} mode={'check' if args.check else 'write'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

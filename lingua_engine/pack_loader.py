"""Language-agnostic pack loader for lingua-engine."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
PACKS_DIR = ROOT_DIR / "packs"
COURSES_DIR = PACKS_DIR / "courses"


@dataclass
class LanguagePack:
    code: str
    manifest: dict[str, Any]
    lexicon: list[dict[str, Any]]
    morphology: dict[str, Any]
    syntax: dict[str, Any]
    laws: list[dict[str, Any]]
    ui: dict[str, dict[str, str]]

    def law_by_id(self, law_id: str) -> dict[str, Any] | None:
        for law in self.laws:
            if law.get("lawId") == law_id:
                return law
        return None


class PackRegistry:
    """Loads all language packs and courses dynamically from packs/."""

    def __init__(self, packs_dir: Path = PACKS_DIR) -> None:
        self.packs_dir = packs_dir
        self.languages: dict[str, LanguagePack] = {}
        self.courses: dict[str, dict[str, Any]] = {}
        self.reload()

    def reload(self) -> None:
        self.languages.clear()
        self.courses.clear()

        if not self.packs_dir.exists():
            return

        for child in sorted(self.packs_dir.iterdir()):
            if not child.is_dir() or child.name == "courses":
                continue
            manifest_path = child / "manifest.json"
            if not manifest_path.exists():
                continue
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            code = manifest["id"]
            lexicon = json.loads((child / "lexicon.json").read_text(encoding="utf-8")) if (child / "lexicon.json").exists() else []
            morphology = json.loads((child / "morphology.json").read_text(encoding="utf-8")) if (child / "morphology.json").exists() else {}
            syntax = json.loads((child / "syntax.json").read_text(encoding="utf-8")) if (child / "syntax.json").exists() else {}
            laws = json.loads((child / "laws.json").read_text(encoding="utf-8")) if (child / "laws.json").exists() else []
            ui = json.loads((child / "ui.json").read_text(encoding="utf-8")) if (child / "ui.json").exists() else {}
            self.languages[code] = LanguagePack(
                code=code,
                manifest=manifest,
                lexicon=lexicon,
                morphology=morphology,
                syntax=syntax,
                laws=laws,
                ui=ui,
            )

        courses_dir = self.packs_dir / "courses"
        if courses_dir.exists():
            for course_file in sorted(courses_dir.glob("*.json")):
                course = json.loads(course_file.read_text(encoding="utf-8"))
                self.courses[course["id"]] = course

    def get_language(self, code: str) -> LanguagePack | None:
        return self.languages.get(code)

    def list_languages(self) -> list[dict[str, Any]]:
        return [pack.manifest for pack in self.languages.values()]

    def list_courses(self) -> list[dict[str, Any]]:
        return [
            {
                "id": c["id"],
                "learner_lang": c["learner_lang"],
                "target_lang": c["target_lang"],
                "title": c["title"],
                "subtitle": c.get("subtitle", ""),
                "duration_min": c.get("duration_min", 60),
                "module_count": len(c.get("modules", [])),
            }
            for c in self.courses.values()
        ]

    def get_course(self, course_id: str) -> dict[str, Any] | None:
        return self.courses.get(course_id)

    def get_ui_strings(self, ui_lang: str) -> dict[str, str]:
        # Fallback chain: exact ui_lang -> base lang -> en -> first available
        for pack in self.languages.values():
            if ui_lang in pack.ui:
                return pack.ui[ui_lang]
        base = ui_lang.split("-")[0]
        if base in self.languages and base in self.languages[base].ui:
            return self.languages[base].ui[base]
        if "en" in self.languages and "en" in self.languages["en"].ui:
            return self.languages["en"].ui["en"]
        return {}

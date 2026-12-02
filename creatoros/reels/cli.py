"""`creatoros reel ...` command group."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from creatoros.errors import ValidationError
from creatoros.production import resolve_production_scope
from creatoros.reels import transcribe as transcription
from creatoros.reels.analyze import analyze_reference, create_reel_type, update_reel_type
from creatoros.reels.jobs import create_job, submit_plan
from creatoros.reels.recipe import DEFAULT_RECIPE, merge_recipe
from creatoros.reels.render import render_job
from creatoros.storage import StorageEngine, read_json, safe_resolve


def add_reel_parser(sub: Any, common: argparse.ArgumentParser) -> None:
    reel = sub.add_parser("reel", parents=[common], help="Turn scripts and footage into edited vertical reels")
    reel_sub = reel.add_subparsers(dest="action", required=True)

    analyze = reel_sub.add_parser("analyze", parents=[common], help="Measure a reference reel's style")
    analyze.add_argument("video")
    analyze.add_argument("--brand", default=None)

    rtype = reel_sub.add_parser("type", parents=[common], help="Manage reel types (reusable styles)")
    type_sub = rtype.add_subparsers(dest="type_action", required=True)
    create = type_sub.add_parser("create", parents=[common])
    create.add_argument("--name", required=True)
    create.add_argument("--from-reference", help="Workspace video to copy the style from")
    create.add_argument("--recipe-file", help="Workspace JSON file with recipe overrides")
    create.add_argument("--description", default="")
    create.add_argument("--brand", default=None)
    listing = type_sub.add_parser("list", parents=[common])
    listing.add_argument("--brand", default=None)
    show = type_sub.add_parser("show", parents=[common])
    show.add_argument("reel_type_id")
    update = type_sub.add_parser("update", parents=[common])
    update.add_argument("reel_type_id")
    update.add_argument("--recipe-file", required=True, help="Workspace JSON file with recipe overrides")
    update.add_argument("--expected-revision", type=int)

    job = reel_sub.add_parser("job", parents=[common], help="Create, plan and render reel jobs")
    job_sub = job.add_subparsers(dest="job_action", required=True)
    job_create = job_sub.add_parser("create", parents=[common])
    job_create.add_argument("--content", required=True)
    job_create.add_argument("--type", required=True, dest="reel_type")
    job_create.add_argument("--clip", action="append", required=True, help="Workspace clip path, repeatable, in order")
    job_create.add_argument("--music")
    job_create.add_argument("--region-media", help="Image or video for the generated region of a split layout")
    job_create.add_argument("--instruction", default="")
    job_create.add_argument("--brand", default=None)
    job_show = job_sub.add_parser("show", parents=[common])
    job_show.add_argument("job_id")
    job_list = job_sub.add_parser("list", parents=[common])
    job_list.add_argument("--brand", default=None)
    job_list.add_argument("--status", default=None)
    job_submit = job_sub.add_parser("submit-plan", parents=[common])
    job_submit.add_argument("job_id")
    job_submit.add_argument("--plan", required=True)
    job_render = job_sub.add_parser("render", parents=[common])
    job_render.add_argument("job_id")
    job_render.add_argument("--baseline", action="store_true", help="Submit the baseline plan first (no agent edit)")


def _overrides(storage: StorageEngine, reference: str | None) -> dict[str, Any]:
    if not reference:
        return {}
    data = read_json(safe_resolve(storage.root, reference))
    if not isinstance(data, dict):
        raise ValidationError("A recipe file must contain a JSON object of recipe fields.")
    return data


def _brand(storage: StorageEngine, brand: str | None) -> str:
    return resolve_production_scope(storage, brand_id=brand).require_brand()


def run_reel(storage: StorageEngine, args: argparse.Namespace) -> Any:
    if args.action == "analyze":
        return analyze_reference(storage, _brand(storage, args.brand), safe_resolve(storage.root, args.video),
                                 transcriber=transcription.transcribe)

    if args.action == "type":
        if args.type_action == "create":
            brand = _brand(storage, args.brand)
            recipe, measured, references = DEFAULT_RECIPE, None, []
            if args.from_reference:
                analysis = analyze_reference(storage, brand, safe_resolve(storage.root, args.from_reference),
                                             transcriber=transcription.transcribe)
                recipe, measured = analysis["suggested_recipe"], analysis["measured"]
                references = [Path(args.from_reference).as_posix()]
            recipe = merge_recipe(recipe, _overrides(storage, args.recipe_file))
            return create_reel_type(storage, brand, name=args.name, recipe=recipe, reference_paths=references,
                                    measured=measured, description=args.description)
        if args.type_action == "list":
            return storage.list("reel_type", brand_id=_brand(storage, args.brand))
        if args.type_action == "show":
            return storage.read("reel_type", args.reel_type_id)
        return update_reel_type(storage, args.reel_type_id, recipe_overrides=_overrides(storage, args.recipe_file),
                                expected_revision=args.expected_revision)

    if args.job_action == "create":
        scope = resolve_production_scope(storage, brand_id=args.brand)
        return create_job(storage, scope, content_id=args.content, reel_type_id=args.reel_type, clips=args.clip,
                          music_path=args.music, region_media_path=args.region_media, instruction=args.instruction,
                          transcriber=transcription.transcribe)
    if args.job_action == "show":
        job = storage.read("reel_job", args.job_id)
        return {**job, "brief_path": f"{job['job_dir']}/brief.md"}
    if args.job_action == "list":
        return storage.list("reel_job", brand_id=_brand(storage, args.brand), status=args.status)
    if args.job_action == "submit-plan":
        return submit_plan(storage, args.job_id, args.plan)
    if args.baseline:
        job = storage.read("reel_job", args.job_id)
        submit_plan(storage, args.job_id, f"{job['job_dir']}/baseline_plan.json")
    return render_job(storage, args.job_id)
